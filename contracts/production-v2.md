# YouTube-first production contract — v2.0

This contract defines the initial Rust/Python hybrid. It is a draft production gate, not a promise of views, monetization or policy compliance.

## Ownership and compatibility

- Rust owns command dispatch, schema preflight, semantic cross-reference checks and caption-only planning. `schemas/skit.schema.json` is the structural source of truth. Schema v1 (missing version or `1`) remains accepted; v2 explicitly declares `schema_version: 2`.
- Python retains drawing, animation, TTS, actual audio timing, mixing, encoding and publication sidecars. It validates the same schema before requesting external voice services.
- Rust-native frame rendering, physics, GPU acceleration and real word-level alignment are **future phases**, not capabilities of this release. Benchmark before replacing working Python code.
- The CLI does not upload to YouTube. Never store API keys or user recordings in source control.

## Creative review (before render)

1. Decide audience, language, setting, episode premise and duration profile. Reuse original recurring characters consistently; establish distinctive color, voice, personality and relationships. Avoid copying another creator's characters or jokes.
2. Show the hook visually within the first 0–2 seconds. Conflict, escalation and payoff should be clear even without sound. Choose shot changes for storytelling, not mechanically. Allow silent gags and alternative structures; do not force every episode into one template.
3. Keep individual spoken lines concise (prefer ≤8 words); highlight one phrase. Avoid explaining the joke. A reaction, visual payoff or seamless loop is allowed when it improves the ending. V2 defaults to no end card; use a truthful CTA only when justified.
4. Compare the premise, execution and punchline with past episodes. Human originality review remains required; no automatic similarity detection is implemented yet.
5. Select resolution 1080×1920 and final frame rate 30 FPS. Draft mode is 15 FPS and must not be represented as final QA. Use caption-only preview when voice service is unavailable, not as proof of spoken timing.

## Duration preset (seconds)

| `duration_profile` | Min | Max |
|---|---:|---:|
| `micro` | 10 | 15 |
| `standard` | 15 | 30 |
| `story` | 30 | 60 |
| `extended` | 60 | 180 |

`plan` estimates caption-only timing before rendering. Actual line length comes from decoded audio. V2 full render stops if its frame timeline is outside the selected preset; legacy or still previews warn. Any final encoded duration must be checked separately with FFprobe. No unsupported extended narrative capabilities are implied by the longer presets.

## Publication package and gates

- `*.subtitle.srt`: actual **line-boundary** timeline, not word alignment. Burned-in caption timing is estimated by text proportion. Check manually or align to a transcript in a future version.
- `*.cover-frame.png`: candidate video frame, not a custom Shorts thumbnail upload.
- `*.metadata.json`: author-approved title, description, hashtags, language, audience and disclosure decisions (draft by default; `review` means unresolved).
- `*.asset-licenses.json`: provenance and commercial-use review. Procedural art, external voices and supplied music must have appropriate ownership or permission. The supplied font's license is documented in `fonts/OFL.txt`.
- `*.quality-report.json`: render-time measurements, encoder status and pending human gates. It does not claim FFprobe validation, visual inspection, verified rights or platform approval.

Before publishing, view the whole video on a phone with sound; check actual crop, UI overlays, caption accuracy, accessibility, peak/loudness, duration, and encoded streams. Check for inappropriate or repetitive material, rights, the intended audience and applicable disclosure. Select a usable cover frame in the platform UI. No automatic public posting.

## After publishing

Record engaged views, stayed-to-watch, average view duration, average percentage viewed, and audience-retention changes. Compare similar duration cohorts; change one creative variable at a time. These are feedback metrics, not guaranteed success thresholds. Analytics ingestion is planned for a later phase.
