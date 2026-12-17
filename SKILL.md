---
name: stickman-comedy-skit-video
description: Makes original vertical stickman comedy videos for YouTube Shorts with a Rust preflight CLI and Python animation renderer. It writes a joke or story, draws characters and scenes, adds short caption chunks, camera cuts and sound effects, and optionally generates voice-over. It renders a 1080x1920 MP4 and a draft publication package. Use it for original stickman or cartoon comedy, faceless comedy channels and recurring-character series.
---

# Stickman Comedy Skit Video

This skill turns one funny idea into a vertical video (1080x1920, 30 fps; micro 10–15 s, standard 15–30 s, story 30–60 s, extended 60–180 s). Rust validates and plans; Python renders. Start with `contracts/production-v2.md` and `schemas/skit.schema.json`. Everything is made with code:
- **Characters and scenes:** stickmen with expressive faces, outfits and poses, and the jail, office, home, park and plain scenes, all drawn with Pillow.
- **Captions:** bold short chunks with highlighted words and estimated intra-line timing; SRT uses measured line boundaries. Exact word alignment is not implemented yet.
- **Camera:** wide, medium and close cuts, a slow push-in, shakes and flashes.
- **Sound effects:** synthesized from math; document source and confirm ownership before commercial publication.
- **Voice:** optional provider or user-supplied audio; confirm commercial-use permission for the selected source.

Files in this skill:
- `engine/render.py`: the renderer (skit JSON → MP4 or a PNG still).
- `engine/draw.py`, `engine/voice.py`, `engine/sfx.py`: drawing, voice and sound code.
- `engine/contract.py`, `rust/src/main.rs`: shared-schema validation, duration checks, and Rust render launcher.
- `reference/script-formula.md`: how to write a 10-15 s skit that lands. **Read it before writing a script.**
- `reference/skit-format.md`: every JSON field (faces, poses, shots, marks, sfx, voices).
- `examples/*.json`: three legacy skits and one V2 draft example.
- `fonts/Inter-Black.otf`: the caption font (SIL Open Font License, see `fonts/OFL.txt`).

## Step 1: Ask first (one short message)

Ask these together, with numbered options, and wait for the answers:

1. **Idea:** "What's the joke or topic? Or should I give you 3 ideas?" Also ask about the setting: jail, office, home, park or plain.
2. **Voice-over.** Explain it in one line each, so the user understands the trade-off:
   - **A) Free:** Microsoft Edge neural voices. No key, no cost, good quality. Needs internet.
   - **B) ElevenLabs:** the most natural, emotional voices. Needs an ElevenLabs API key. ElevenLabs has a free plan with a monthly character limit, and a 12 s skit uses about 120-150 characters.
   - **C) OpenRouter:** ElevenLabs voices billed through an OpenRouter key.
   - **D) My own recordings:** the user records each line on their phone.
   - **E) No voice:** captions and sound effects only.
3. **Channel brief:** Target language, audience, duration profile, recurring character/series and optional @handle. Default to no separate end card for V2.

If they pick B or C, tell them to set the key as an environment variable (`ELEVENLABS_API_KEY` or `OPENROUTER_API_KEY`) in their terminal. Never write the key into a file. If they paste it in chat, use it only for that command and remind them to keep it private.

## Step 2: Set up (once)

```bash
python --version           # needs 3.9+
python -m pip install -r requirements.txt
ffmpeg -version            # or use imageio-ffmpeg fallback
cargo build --release      # Rust toolchain required for preflight CLI
```

Where it runs:
- **Local terminal:** verify Rust, Python, installed dependencies and FFmpeg before promising a render.
- **Offline/sandbox:** use voice none or files; if tools/dependencies are unavailable, report the blocker. Direct Python rendering is supported when Cargo is missing.

## Step 3: Write the script

Follow `reference/script-formula.md`:
- micro comedy: typically 2-3 characters and 4-6 lines; choose longer profiles only for a story that needs them;
- prefer 8 words or fewer per line;
- the first line is the hook (conflict in the first 2 seconds);
- the last line is the twist punchline.

Show the script as a small table (who | line | face | shot) and ask "OK, or change something?". Make edits until they approve.

## Step 4: Build the skit JSON

Save it as `skits/<short-name>.json` in the user's folder. Start from `examples/office-printer-v2.json` for new productions. Set `schema_version: 2`, `duration_profile`, and `youtube` metadata. Use `reference/skit-format.md` and the JSON Schema for the fields. Rules that make it look professional:
- Mark one keyword per line with `*stars*` (it turns pink, teal or yellow in the captions).
- Choose shots for the specific joke; start with a clear hook, use close or medium for meaningful changes, and consider a reaction shot or seamless loop as the payoff. Use shake/flash only when appropriate.
- Give listeners a reaction with `react` (shock, sad, think) and a `mark` (`?`, `!`, `sweat`, `anger`, `sparkle`).
- Use `after_sfx` when it adds to the punchline; vary audio and story treatment between episodes.

## Step 5: Check two stills, then render

`SKILL_DIR` is this skill's folder.

```bash
cargo run --manifest-path SKILL_DIR/Cargo.toml -- validate skits/NAME.json
cargo run --manifest-path SKILL_DIR/Cargo.toml -- plan skits/NAME.json
cargo run --manifest-path SKILL_DIR/Cargo.toml -- render skits/NAME.json --voice VOICE --still 1.0 --out out/check-1.png
cargo run --manifest-path SKILL_DIR/Cargo.toml -- render skits/NAME.json --voice VOICE --still 8.0 --out out/check-2.png
cargo run --manifest-path SKILL_DIR/Cargo.toml -- render skits/NAME.json --voice VOICE --out out/NAME.mp4
```

Notes:
- `VOICE` is one of `free | elevenlabs | openrouter | files | none`.
- Use `--python PATH` or `SKIT_PYTHON` for the correct Python executable. If Cargo is unavailable, call `python SKILL_DIR/engine/render.py` directly; Python validates the same schema.
- Look at the stills (faces, captions inside the frame) before the full render.
- `--fast` makes a 15 fps draft.
- `--music song.mp3` adds royalty-free music quietly underneath.
- Voices are cached in `skits/.voice-cache/`, so re-renders cost nothing.

## Step 6: Verify before you say "done"

```bash
ffprobe -v error -show_entries format=duration:stream=codec_name,width,height,r_frame_rate -of json out/NAME.mp4
ffmpeg -i out/NAME.mp4 -af volumedetect -f null - 2>&1
```

Watch the complete final video with sound; check hook, timing, mobile UI overlays, captions, speech clarity, actual encoded duration and policy/rights. A peak reading alone is not proof of good mixing. Then give the user:
- the file path and V2 publication sidecars (SRT, metadata, cover candidate, licenses and QC report);
- relevant YouTube title, description, hashtags and candidate cover frame;
- remaining manual review and any meaningful limitations. Do not claim that monetization or publication is guaranteed. Obtain approval before any external posting.

## Common errors

| Error | Fix |
|---|---|
| `ffmpeg not found` | Install ffmpeg, or `pip install imageio-ffmpeg` |
| `Free voice needs: pip install edge-tts` | `pip install edge-tts` |
| `CERTIFICATE_VERIFY_FAILED` | Behind a proxy: `export SSL_CERT_FILE=/path/to/ca.pem` |
| `Voice API error 401` | Wrong or expired key: create a new key and set the env variable again |
| `Line speaker 'x' is not in cast` | The `who` name must match a key in `cast` |
| Captions too long | Keep each line at 8 words or fewer; split long lines in two |
| Video falls outside the selected duration profile | Rewrite or adjust pacing and choose an appropriate profile; retry only after checking measured duration |

## Rules

- Only original jokes and characters. No real people, brands, logos or other creators' characters.
- No copyrighted music. Add only music the user owns or that is royalty-free.
- Check current YouTube disclosure requirements for realistic synthetic content; clearly fictional animation is not automatically subject to disclosure. Keep uncertain audience/disclosure fields set to `review` until a human decides.
- Vary the substance of each episode and document licenses; a repeatable engine is not permission to mass-produce minimally different content.
- Keys stay in environment variables. Never put them in skit files.
