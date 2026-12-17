use serde_json::{json, Value};
use std::{env, fs, path::PathBuf, process::{Command, ExitCode}};

const SCHEMA: &str = include_str!("../../schemas/skit.schema.json");
const HELP: &str = "stickman 2.0\n  stickman validate <skit.json>\n  stickman plan <skit.json>\n  stickman render <skit.json> [--python PATH] [--voice MODE] [--out PATH]\n      [--still SECONDS] [--fast] [--music PATH] [--package]\n\nvalidate/plan emit JSON and exit 2 on invalid input. Plan durations are estimates\nfor caption-only mode; measured TTS duration is checked by the Python renderer.";

fn number(v: &Value, key: &str, default: f64) -> f64 {
    v[key].as_f64().unwrap_or(default)
}

fn bounds(profile: &str) -> (f64, f64) {
    match profile {
        "standard" => (15.0, 30.0),
        "story" => (30.0, 60.0),
        "extended" => (60.0, 180.0),
        _ => (10.0, 15.0),
    }
}

fn audit(skit: &Value) -> Result<Value, String> {
    let schema: Value = serde_json::from_str(SCHEMA).map_err(|e| e.to_string())?;
    let validator = jsonschema::validator_for(&schema).map_err(|e| e.to_string())?;
    let mut errors: Vec<String> = validator.iter_errors(skit)
        .map(|e| format!("{}: {}", e.instance_path(), e)).collect();
    let mut warnings: Vec<String> = Vec::new();
    if !errors.is_empty() {
        return Ok(json!({"valid": false, "errors": errors, "warnings": warnings}));
    }
    let cast = skit["cast"].as_object().expect("schema validated cast");
    let lines = skit["lines"].as_array().expect("schema validated lines");
    let version = skit["schema_version"].as_u64().unwrap_or(1);
    let profile = skit["duration_profile"].as_str().unwrap_or("micro");
    let (min, max) = bounds(profile);
    let mut total = number(skit, "lead", 0.25) + number(skit, "tail", 1.1);
    let mut word_count = 0usize;
    for (i, line) in lines.iter().enumerate() {
        let who = line["who"].as_str().unwrap_or("");
        let prefix = format!("/lines/{i}");
        if !cast.contains_key(who) { errors.push(format!("{prefix}/who: unknown character '{who}'")); }
        if let Some(focus) = line["focus"].as_str() {
            if !cast.contains_key(focus) { errors.push(format!("{prefix}/focus: unknown character '{focus}'")); }
        }
        if let Some(reactions) = line["react"].as_object() {
            for name in reactions.keys() {
                if !cast.contains_key(name) || name == who { errors.push(format!("{prefix}/react: invalid listener '{name}'")); }
            }
        }
        let say = line["say"].as_str().unwrap_or("");
        let clean = say.replace('*', "");
        let words = clean.split_whitespace().count();
        if words == 0 { errors.push(format!("{prefix}/say: no spoken words")); }
        let stars = say.matches('*').count();
        if stars % 2 != 0 { errors.push(format!("{prefix}/say: unbalanced highlight markers")); }
        if stars != 2 { warnings.push(format!("{prefix}/say: prefer one highlighted phrase")); }
        if words > 8 { warnings.push(format!("{prefix}/say: {words} words; consider splitting the line")); }
        if clean.split_whitespace().any(|word| word.chars().count() > 45) {
            warnings.push(format!("{prefix}/say: unusually long word may require a very small caption; revise or split it"));
        }
        word_count += words;
        total += 0.3 + 0.3 * words as f64;
        if i + 1 < lines.len() { total += number(line, "pause", 0.2); }
    }
    let handle = skit["handle"].as_str().unwrap_or("");
    if !handle.is_empty() && skit["endcard"].as_bool().unwrap_or(version == 1) { total += 1.4; }
    if handle == "@yourhandle" { warnings.push("Replace or remove the placeholder watermark before publishing".into()); }
    if version == 1 { warnings.push("Legacy skit: YouTube metadata and strict duration enforcement are optional".into()); }
    if total < min || total > max { warnings.push(format!("Caption-only estimate {total:.2}s is outside {profile} ({min:.0}-{max:.0}s); measured duration is authoritative")); }
    if skit["youtube"]["audience"] == "review" || skit["youtube"]["synthetic_content"] == "review" {
        warnings.push("Audience/AI disclosure needs human review".into());
    }
    Ok(json!({"valid":errors.is_empty(), "schema_version":version, "profile":profile,
        "target_seconds":{"min":min,"max":max}, "caption_only_estimate_seconds":(total*100.0).round()/100.0,
        "spoken_words":word_count, "lines":lines.len(), "characters":cast.len(), "errors":errors,"warnings":warnings}))
}

fn run() -> Result<u8, String> {
    let mut args = env::args().skip(1);
    let command = args.next().unwrap_or_default();
    if command.is_empty() || command == "--help" || command == "-h" { println!("{HELP}"); return Ok(0); }
    if command == "--version" { println!("stickman {}", env!("CARGO_PKG_VERSION")); return Ok(0); }
    if !["validate", "plan", "render"].contains(&command.as_str()) { return Err(format!("Unknown command '{command}'\n{HELP}")); }
    let skit_path = args.next().ok_or("Missing skit JSON path")?;
    let mut python = env::var("SKIT_PYTHON").unwrap_or_else(|_| "python".into());
    let mut render_args: Vec<String> = Vec::new();
    while let Some(flag) = args.next() {
        if command != "render" { return Err(format!("Unexpected argument '{flag}'")); }
        match flag.as_str() {
            "--python" => { python = args.next().ok_or("--python requires an executable path")?; }
            "--voice" | "--out" | "--still" | "--music" => {
                let value = args.next().ok_or_else(|| format!("{flag} requires a value"))?;
                render_args.extend([flag, value]);
            }
            "--fast" | "--package" => render_args.push(flag),
            _ => return Err(format!("Unknown render option '{flag}'")),
        }
    }
    let raw = fs::read_to_string(&skit_path).map_err(|e| format!("{skit_path}: {e}"))?;
    let skit: Value = serde_json::from_str(raw.trim_start_matches('\u{feff}')).map_err(|e| format!("Invalid JSON: {e}"))?;
    let report = audit(&skit)?;
    let valid = report["valid"].as_bool().unwrap_or(false);
    let formatted = serde_json::to_string_pretty(&report).map_err(|e| e.to_string())?;
    if command != "render" || !valid { println!("{formatted}"); return Ok(if valid { 0 } else { 2 }); }
    eprintln!("Preflight: {formatted}");
    let root = env::var_os("SKIT_ROOT").map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(env!("CARGO_MANIFEST_DIR")));
    let renderer = root.join("engine").join("render.py");
    if !renderer.is_file() { return Err(format!("Renderer not found: {} (set SKIT_ROOT)", renderer.display())); }
    let status = Command::new(&python).arg(renderer).arg(&skit_path).args(render_args).status()
        .map_err(|e| format!("Could not launch Python '{python}': {e}. Set SKIT_PYTHON or use --python"))?;
    Ok(if status.success() { 0 } else { 1 })
}

fn main() -> ExitCode {
    match run() {
        Ok(code) => ExitCode::from(code),
        Err(error) => { eprintln!("Error: {error}"); ExitCode::from(2) }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn example() -> Value { serde_json::from_str(include_str!("../../examples/raise-day.json")).unwrap() }

    #[test]
    fn legacy_examples_pass() {
        for source in [include_str!("../../examples/raise-day.json"), include_str!("../../examples/tunnel-wifi.json"), include_str!("../../examples/diet-plan.json")] {
            let value: Value = serde_json::from_str(source).unwrap();
            assert_eq!(audit(&value).unwrap()["valid"], true);
        }
    }
    #[test]
    fn rejects_unknown_references_and_invalid_schema() {
        let mut value = example();
        value["lines"][0]["focus"] = json!("missing");
        assert_eq!(audit(&value).unwrap()["valid"], false);
        value["lines"][0]["shot"] = json!("teleport");
        assert_eq!(audit(&value).unwrap()["valid"], false);
    }
    #[test]
    fn estimates_caption_only_duration() {
        let report = audit(&example()).unwrap();
        assert_eq!(report["caption_only_estimate_seconds"], json!(12.75));
    }
    #[test]
    fn v2_demands_metadata() {
        let mut value = example();
        value["schema_version"] = json!(2);
        assert_eq!(audit(&value).unwrap()["valid"], false);
    }
}
