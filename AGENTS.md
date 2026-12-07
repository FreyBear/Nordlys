> **Merknad (norsk):** Dette er instruksene til AI-kodeagenter (Antigravity, Cursor, Codex m.fl.) som jobber i repoet. De er på engelsk fordi agenter leser dem best slik. Menneskedokumentasjon er på norsk i `README.md` og `docs/`.

# AGENTS.md

Project: **Smart DMX light show**: one installable desktop app (Windows/macOS/Linux) with a 3D dance-floor light planner, an adaptive DJ music player with its own audio engine and offline look-ahead analysis, and a role-layered light director driven by an event timeline. Status: **Phases 1–5** (Aurora Booth DJ console with Autopilot/Manual decks, detachable volumetric 3D simulator, role-layered spatial director, 16-bit pan/tilt, DMX crash failsafe, and stereo `--play` playback). Phase 6 (sidecar packaging & signed installers) is next after analysis tuning.

## 1. Read first (in this order)
1. `docs/SPEC.md`: requirements (items marked `[?]` are open, do not invent answers).
2. `docs/ARCHITECTURE.md`: components, event schema, cross-platform rules.
3. `docs/DECISIONS.md`: decisions already made and why. Do not reverse them silently.
4. `docs/ROADMAP.md`: work in phase order. Do not start a later phase before the current phase's acceptance criteria are met, unless the owner (Ingve) says so.

## 2. Working rules
- Make **small, focused changes**: one concern per commit/PR.
- **Tests are required** for new behaviour: `pytest` for the engine, Vitest for the UI (ADR-015).
- Do not invent facts, versions, benchmarks or license terms. If unsure, mark `TODO` / `[?]` and ask.
- Latency/performance numbers in SPEC are **goals to be measured**; never present them as measured. Figures that were measured belong in `docs/LATENS.md` and must name the method.
- When you make an architectural choice (library, protocol, schema, storage), **add an ADR to `docs/DECISIONS.md`** in the same change.
- **Keep docs in sync**: if code changes behaviour described in SPEC/ARCHITECTURE, update them in the same change. The event schema lives in `docs/ARCHITECTURE.md` and must match the code.
- Human-facing docs are Norwegian bokmål; code, identifiers, comments, commit messages, and this file are English.

## 3. Conventions
**Python (engine)**
- Python 3.12, full type hints, `ruff` (lint) and black-compatible formatting (`ruff format`). Line length 100 `[TODO confirm]`.
- `pathlib` for all paths; `platformdirs` for data/config/cache dirs. Never hardcode `/` or `\`.
- Prefer `asyncio` for I/O; keep DSP/analysis in plain functions that are easy to test.
- No global mutable state; pass dependencies explicitly.

**TypeScript (UI)**
- `strict` mode on. No `any` without a comment explaining why.
- Three.js for 3D. UI framework: **Svelte 5** with Vite (ADR-015).

**Naming:** the engine project lives in `engine/` (src layout). The import package is `nordlys_engine` (distribution name `nordlys-engine`). Modules: library, analysis, audio, transitions, selector, timeline, director, fixtures, dmx, control, api, platform. See ADR-013.

## 4. Cross-platform rules (must hold on Windows, macOS, Linux)
- **No OS-specific code outside `nordlys_engine.platform`** (`engine/src/nordlys_engine/platform/`). Anything OS-dependent (audio backend choice, MIDI backend, USB permissions, autostart) goes behind an interface with per-OS implementations.
- **Never add a dependency that is Windows-only or Linux-only** (or lacks wheels on any of the three) without an adapter and an ADR.
- Network DMX (sACN/Art-Net) first. USB-DMX comes later and only behind an adapter.
- GPU is optional: CUDA (NVIDIA), MPS (Apple), CPU fallback always works.
- Development happens on Linux; CI builds and tests all three OS (`.github/workflows/ci.yml`).
- Docker is **only** for batch analysis and CI/build, never for the app itself.

## 5. Licensing and content
- Only **free, open-source** tools. Avoid non-commercial licenses/models (Essentia models, madmom models, Prosperity-licensed code). Check the license before adding any dependency and record it in `docs/ARCHITECTURE.md` (licensing table).
- The project license is **GPL-3.0-or-later** (ADR-012). Rubber Band is GPL and is compatible with that. Do not change `LICENSE` or add license headers unless the owner asks.
- **Never commit audio files, stems, large models/weights, or analysis databases.** `.gitignore` covers common extensions; keep test audio outside the repo or use tiny synthetic signals generated in tests.
- Do not commit secrets, `.env` files, or personal data.

## 6. DMX safety rules (non-negotiable)
- All output passes through the safety layer between the light director and the DMX frame. Scenes and buttons **cannot bypass it**.
- Respect fixture limits: max intensity, pan/tilt limits and forbidden zones, speed/slew limits.
- **Strobe rate limit** (photosensitive epilepsy): enforce a configurable maximum frequency on **every** path that can strobe, including the blitz button and any fallback blink. The reports mention about 3 Hz as a limit where required; the final value is an **open item** (do not hardcode a different value without an ADR).
- Punch and blitz are **momentary** (active only while held) and must never latch on by error (e.g. on UI disconnect, release the flash).
- Smoke has a maximum duration and cooldown.
- Priority order: safety > black/hold > DJ buttons > light director.
- Tests must cover safety limits (strobe rate, intensity cap, pan/tilt limits).
- Never send DMX to real hardware in automated tests; use `NullOutput`/`PreviewOutput`.

## 7. Commit style
- Conventional-commit style, imperative, English: `feat(analysis): detect build-up sections`, `fix(dmx): clamp strobe rate`, `docs: add ADR-012`.
- Scopes follow engine package names or `ui`, `app`, `ci`, `docs`.
- Reference the roadmap phase in the body when relevant (e.g. `Phase 1`).
- Do not push, force-push or rewrite shared history without the owner's approval.

## 8. How to run things
Python commands assume the virtualenv is active. Default CI installs `./engine[dev]` only. It must not install `torch`, `demucs`, `beat-this`, or `librosa`. Real music needs `pip install -e "./engine[analysis]"` (those packages plus `matplotlib`). WAV still analyses without it, using the autocorrelation beat tracker. See `docs/ANALYSE.md`. Do not install the optional `audio` extra in CI; playback tests use the null backend (ADR-023).

- Set up engine env: `python3.12 -m venv .venv` on Linux/macOS, or `py -3.12 -m venv .venv` on Windows. Activate with `source .venv/bin/activate` (Linux/macOS) or `.venv\Scripts\activate` (Windows cmd). Then, from the repo root: `python -m pip install -e "./engine[dev]"`.
- Analyse a file or folder: `nordlys-analyze <path>`. CPU by default. `--stems` opts into Demucs. `--device auto` may use CUDA or MPS.
- Serve the Phase 2 engine (synthetic WAV analysed by the Phase 1 pipeline, no sound card): `python -m nordlys_engine --serve --demo --backend null`.
- Repeat the latency probe: `cd engine && python -m nordlys_engine.audio.latency_probe`.
- Serve the engine against preview output (synthetic WAV, no sound card, no network DMX): `python -m nordlys_engine --serve --demo --backend null --output preview`. Add `--remote-pin 4242` for the browser remote on `http://127.0.0.1:8770`.
- Play a real local audio file or folder with stereo output (requires `audio` extra `miniaudio`) and 3D preview: `python -m nordlys_engine --serve --play "<path>" --output preview`.
- Run engine tests: `cd engine && pytest`. Tests marked `heavy` skip unless the analysis extra is installed. DMX tests use `NullOutput`, `PreviewOutput`, or UDP to `127.0.0.1` only.
- Lint/format: `cd engine && ruff check .` and `cd engine && ruff format --check .`. Apply with `ruff format .`.
- Typecheck: `cd engine && mypy` (basic mode, not `--strict`).
- Run UI dev: `cd app && npm install && npm run tauri dev`. Needs the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/) (Rust, and WebKitGTK on Linux).
- UI typecheck: `cd app && npm run check` (`svelte-check`, TypeScript strict).
- Frontend tests: `cd app && npm test` (Vitest).
- UI hello build: `cd app && npm run tauri build -- --no-bundle`.
- Batch analysis (Docker): `TODO`.
- Unsigned shell installers (no Python sidecar): `.github/workflows/desktop.yml` uploads `nordlys-windows-unsigned` (NSIS `.exe` and `nordlys.exe`), plus Linux `.deb` and a macOS `.app` (ADR-034). Signed installers with the engine sidecar are still `TODO` (Phase 6).

## 9. Open items (do not decide silently)
Whether the provisional Krumhansl-Kessler key method (ADR-018) should be replaced; default pan/tilt speed and dimmer slew; whether blackout should also latch; hardware (fixtures, DMX interface, GPU); the Phase 1 detection-quality threshold; localhost API token; whether to ship the Open Fixture Library corpus; whether the 8% stretch cap and the transition lengths in ADR-031 should change after a listening test; whether a Nordlys MVR opens cleanly in another full program such as Blender. The strobe ceiling is 10 Hz with a 3 Hz sensitive setting (ADR-025). Crash failsafe is hold 2.5 s then a 4 s fade to an 18% warm work light, owned by a separate keeper process (ADR-029). Time-stretch is pedalboard/Rubber Band in the optional `mix` extra, with an overlap-add fallback (ADR-030). The rig is an MVR file via pymvr, with automatic roles and a volumetric Three.js dance-floor preview of the same DMX bytes (ADR-032, ADR-036). The UI is an Aurora Booth DJ console with Autopilot/Manual modes and detachable 3D preview (Off/Docked/Window `?window=stage`, ADR-036). The director compiles 12 role-layered spatially symmetric scenes with 6 movement figures and 16-bit pan/tilt support (ADR-037). UI language is English by default, with Norwegian bokmål in settings (ADR-033). Audio backend, the WebSocket library, sACN/Art-Net libraries and the patch store are decided (ADR-022, ADR-023, ADR-026, ADR-027). See `docs/SPEC.md` section 12 and `docs/DECISIONS.md`.
