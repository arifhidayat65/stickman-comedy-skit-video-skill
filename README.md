# Stickman Comedy Production Engine 2.0

YouTube-first Rust/Python hybrid. This release adds a Rust contract CLI and upgrades the existing Python renderer without replacing its graphics pipeline.

## Setup

Install a Rust toolchain (Cargo) and Python 3.9+; FFmpeg must be accessible on PATH or through `imageio-ffmpeg`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cargo build --release
cargo test
```

Cargo generates `Cargo.lock` on the first successful dependency resolution. Keep it under version control once generated; do not invent a lock file. Python requirements currently use version ranges, not a platform-specific lock.

## Workflow

```powershell
cargo run -- validate examples/office-printer-v2.json
cargo run -- plan examples/office-printer-v2.json
cargo run -- render examples/office-printer-v2.json --python .\.venv\Scripts\python.exe --voice none --still 1.0 --out out/check.png
cargo run --release -- render examples/office-printer-v2.json --python .\.venv\Scripts\python.exe --voice none --out out/office-printer.mp4
```

On macOS/Linux use `.venv/bin/python` instead of `.venv\Scripts\python.exe`. `SKIT_PYTHON` may also identify the Python executable; `SKIT_ROOT` may identify the project root if a compiled binary is moved. CLI exit code 2 denotes invalid input or command setup, and 1 denotes failure of the Python renderer.

Legacy JSON examples remain valid. They retain the old end-card default (now with YouTube-specific CTA). V2 defaults to no end card and automatically produces draft sidecars. Use `--package` to export sidecars for legacy skits.

Direct Python workflow remains supported:

```powershell
python engine/render.py examples/office-printer-v2.json --voice none --out out/office-printer.mp4
python -m unittest discover -s tests -v
```

Outputs beside the MP4: `.subtitle.srt`, `.metadata.json`, `.asset-licenses.json`, `.cover-frame.png`, `.quality-report.json`. Use `--fast` only for preview and manually inspect the complete final video before publishing. A successful validation or render is not approval for publication or monetization.

See [production contract](contracts/production-v2.md), [schema](schemas/skit.schema.json), [script guidance](reference/script-formula.md) and [format reference](reference/skit-format.md).

## Verification status and roadmap

The Rust CLI and shared schema are the first migration stage. Rust rendering, GPU acceleration, real word alignment, analytics ingestion, automatic originality checks, and cloud scheduling are not implemented. Establish comparable CPU/memory/render benchmarks before migrating the renderer. No YouTube API credentials are required or stored.
