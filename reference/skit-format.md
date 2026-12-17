# Skit JSON format

One JSON file describes the whole video. The smallest example below is legacy V1; new productions should copy `examples/office-printer-v2.json` and validate against `schemas/skit.schema.json` before rendering.

```json
{
  "scene": "office",
  "cast": {
    "sam":  { "outfit": "casual" },
    "boss": { "outfit": "suit" }
  },
  "lines": [
    { "who": "sam",  "say": "Boss, I need a *raise.*" },
    { "who": "boss", "say": "Give me *three* reasons.", "face": "smug", "shot": "close" }
  ]
}
```

## Top level

| Field | Default | Meaning |
|---|---|---|
| `schema_version` | `1` | Legacy compatibility when omitted. Set `2` for new YouTube productions. |
| `duration_profile` | `micro` | `micro` (10–15 s), `standard` (15–30 s), `story` (30–60 s), `extended` (60–180 s); measured V2 full renders enforce the preset. |
| `youtube` | - | Required for V2: title, description, language, audience (`general`, `made_for_kids`, `review`), synthetic_content (`required`, `not_required`, `review`); optional hashtags, playlist, pinned_comment. |
| `assets` | `[]` | Optional records: name, kind, source, license, status (`verified` or `review`). For a publish decision, verify rights externally. |
| `cover_at` | first line + 0.15s | Candidate cover time in seconds; clamped to the story timeline. |
| `title` | file name | Shown in the log only |
| `scene` | `jail` | `jail` · `office` · `home` · `park` · `plain` |
| `props` | `[]` | `"hole"` (a hole in the jail wall) |
| `sign` | - | Short text on a wall sign, e.g. `"NO WI-FI"` |
| `voice` | `free` | `free` · `elevenlabs` · `openrouter` · `files` · `none` (the `--voice` flag overrides it) |
| `handle` | - | `@name` watermark; optional subscribe end card |
| `endcard` | `false` in V2, `true` in V1 | `false` = no end card even with a handle |
| `end_shot` | - | After the last line, cut to this shot (`wide` shows everyone's reaction) |
| `lead` | `0.25` | Seconds before the first line |
| `tail` | `1.1` | Seconds held after the last line |
| `caption_y` | `0.64` | Caption center (0 = top, 1 = bottom); renderer clamps vertically and reserves a right overlay margin. Verify visually in the Shorts UI. |

## Cast members

Each key in `cast` is a character name that you use in `lines[].who`. Characters are placed left to right in this order.

| Field | Default | Meaning |
|---|---|---|
| `outfit` | `casual` | `prisoner` · `police` · `suit` · `casual` · `doctor` · `chef` |
| `shirt`, `pants` | outfit colours | Any hex colour, e.g. `"#3fa34d"` |
| `head` | `#ffffff` | Head colour (e.g. `"#ffb547"` for an orange-head style) |
| `x` | auto | Position on stage, 0-1080 |
| `facing` | toward the centre | `1` looks right, `-1` looks left |
| `scale` | `1.3` | Character size |
| `face`, `pose` | `normal`, `idle` | Start face and pose |
| `voice` | defaults | Voice settings, see below |

### voice (inside a cast member)

```json
"voice": {
  "free": "en-US-GuyNeural", "rate": "+10%", "pitch": "+15Hz",
  "elevenlabs": "JBFqnCBsd6RMkjVDRZzb",
  "openrouter": "george",
  "cartoon": 1.1,
  "speed": 1.05
}
```

- **free:** an Edge voice name. A good mix: `en-US-GuyNeural`, `en-US-ChristopherNeural`, `en-US-EricNeural`, `en-US-AnaNeural` (kid), `en-US-JennyNeural`, `en-GB-OliverNeural`, `en-GB-HollieNeural`, `en-AU-NatashaNeural`, `en-IN-PrabhatNeural`. To list all of them, run `edge-tts --list-voices`. `rate` and `pitch` only apply to free voices.
- **elevenlabs:** a voice ID from the ElevenLabs Voice Library (copy the ID). The defaults are premade voices. If one is not in your account, pick any voice ID you have. You can set `"model"` (default `eleven_multilingual_v2`).
- **openrouter:** an ElevenLabs voice name on OpenRouter, e.g. `george`, `callum`, `charlie`. The model is `elevenlabs/eleven-v3`.
- **cartoon:** above 1 makes a squeakier cartoon voice (1.05-1.25 works well; 1 = off). It works with every provider.
- **speed:** above 1 is faster speech (keep it at 1.2 or below).

**`files` mode:** put your recordings next to the skit as `voices/line01.mp3`, `voices/line02.wav` ... (one per line, in order; supported extensions: `.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac`, `.aac`). Changing recorded audio now invalidates the cache.

## Lines

| Field | Default | Meaning |
|---|---|---|
| `who` | required | The cast name who speaks |
| `say` | required | The spoken text. Wrap ONE keyword in `*stars*` to colour it in the captions |
| `face` | the speaker's last face | `normal` · `happy` · `angry` · `shock` · `smug` · `sad` · `scared` · `think` |
| `pose` | `idle` | `idle` · `point` · `shrug` · `up` · `hips` · `facepalm` · `think` · `wave` |
| `shot` | `wide` | `wide` (everyone) · `medium` (waist up) · `close` (face) |
| `focus` | speaker | Point the camera at another cast member (e.g. a close-up on the listener) |
| `mark` | - | Above the speaker: `?` · `!` · `sweat` · `anger` · `sparkle` |
| `react` | - | Listeners while this line plays. Either one face for all: `"shock"`. Or per name: `{"max": "sad"}`, or `{"max": {"face": "shock", "pose": "up", "mark": "!"}}` |
| `sfx` | - | At the start of the line: `pop` · `whoosh` · `boom` · `boing` · `ding` · `drum` · `tick` (or a list) |
| `after_sfx` | - | Right after the line ends (use `drum` on the punchline) |
| `shake` | `false` | Camera shake at the start of the line |
| `flash` | `false` | A quick white flash at the start of the line |
| `pause` | `0.2` | Seconds of silence after this line (raise it for comic timing) |

A soft whoosh is added automatically when the shot cuts into a medium or close shot. Faces and poses carry over: a listener keeps their last reaction until it changes.

V2 exports a line-timed SRT and draft YouTube sidecars. The burned-in chunks are estimated within each spoken line, not exact per-word alignment. See `contracts/production-v2.md` for the publication gate.
