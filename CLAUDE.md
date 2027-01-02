# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A third-party full-robot replica of Pollen Robotics' Microduck (25 cm bipedal duck). The mainline swaps the official Dynamixel XL330 servos for **15 Feetech HD-1910** servos on a **Radxa ZERO 3W** board. The repo mixes three kinds of content:

- **Documentation / build records** (the bulk of commits): Simplified-Chinese Markdown at the root and in `docs/`, with partial English mirrors (`*.en.md`). Logs like `踩坑记录.md`, `调试记录.md`, `构建日志.md`, `PROGRESS.md`, and upstream tracking in `docs/官方更新跟踪.md` + `docs/upstream-status.json`.
- **Software that ships on the robot** (`software/`, `radxa-cubie-a7z/`): mostly Python 3.13, stdlib-first, tested with `unittest`.
- **Tools / hardware** (`tools/`, `hardware/`, `scripts/`): servo/IMU bench tools (Python, Rust), EasyEDA projects, STM32 IMU-board firmware.

Printable models and CAD are **not** here — they live in the separate `microduck-replica-cad` repo (`/cad/*.stl`, `/print/**/*.stl` are gitignored; `cad/` and `print/` here only hold pointer READMEs). When it is cloned locally it sits next to this repo at `../microduck-replica-cad`. That repo contains no code, only Chinese-named directories:
- `打印/`: the Feetech Bambu Studio 3MF project (currently the 2026-11-19 version) plus plate previews.
- `BOM/`: the assembly BOM xlsx and its Markdown rendering.
- `安装说明书/`: the assembly PDF.
- `组件图/`: component renders.

The SolidWorks sources (XL330 v1.1, Feetech v2.2 `-FT` parts) and changed-part STEP files are **only Release attachments**, not in git. The BOM exists in both repos: the CAD repo is where it is maintained, and the copy in `BOM/` here has to be refreshed by hand. `scripts/export_assembly_stl.py`, `render_assembly.py` and `analyze_holes.py` work on the *upstream* `microduck_rl` meshes (via `scripts/fetch_upstream.sh`), not on the CAD repo. The robot main programs (`robotd`/`padd`/`mediad`, Rust) are **not** here either; they are a fork of `pollen-robotics/microduck` (official 0.15.1 + Feetech bus, I²C IMU, gyro fusion, UDP gamepad) and only arrive as prebuilt binaries in the image payload.

## Runtime architecture (how the on-robot pieces fit)

- **robotd** (fork, Rust) owns the servo bus and runs ONNX policies. It exposes JSON-RPC on `/run/robotd.sock`; **configd** handles network/config.
- **Microduck Studio** (`software/studio/`) is the on-robot web console on port 8000 (Starlette/uvicorn vendored in `deps/`, frontend Preact + htm + three.js, all local, no CDN). It talks to robotd/configd over RPC; every displayed state must come from robotd read-backs (e.g. e-stop is only "confirmed" after a torque-off read-back that postdates the command — see `studio/estop.py`). For direct servo work, Studio borrows the bus from robotd and must hand it back; Studio exiting never de-torques servos (`servo-session.json` marker in the state dir).
- **Updater** (`software/updater/`) is a separate root service that installs signed component packages (minisign, `release.pub`) into `/opt/microduck/software/releases/` with `current` symlink and rollback. Studio and duck-echo are delivered through it.
- **Image** (`software/image/`) builds the flashable SD card: base image + read-only-captured payload from a tuned duck (`capture-payload.sh`) + `overlay/` (firstboot, netcheck hotspot fallback, root helper) + factory calibration in `calib/`. Factory images boot robotd in `--commissioning` mode; Studio's onboarding "write to main program" step removes that drop-in.
- `software/image/refresh1104/` + `.github/workflows/refresh-1104.yml`: CI rebuilds the fixed `microduck-replica-image-20261104` release whenever a stable `microduck-software-v*` release is published (also every 6 h). The workflow only runs on `fanhao375/microduck-replica` master.
- Other boards: `radxa-cubie-a7z/` (Cubie A7Z port: image, provisioning, thermal policy, read-only Studio/runtime patches) and `software/orangepi-zero3w/` (Orange Pi Zero 3W / A733 port). These are previews.
- `software/training/` is the RL training project (mjlab/MuJoCo + PPO, `uv`). It has **its own `CLAUDE.md`/`AGENTS.md` with hard invariants (61-D obs layout, joint ordering, BAM actuators, ONNX export path) — read it before touching training code.** `software/training-studio/` is a separate desktop web workbench for experiments; it does not run on the robot.

## Commands

Python code is run with `python3 -I` (isolated mode) throughout; on Windows the docs use `py -3.13 -I`. Target Python is 3.13 (same as the board). Run tests from inside each subproject directory:

```bash
# Studio (stdlib unittest; run_tests.py puts deps/ and dev/ on sys.path)
cd software/studio && python3 -I run_tests.py
# single module (no -I, since -I ignores PYTHONPATH):
PYTHONPATH=deps:.:dev python3 -m unittest tests.test_ai_client -v

# Studio locally without a robot: fake robotd/configd replaying a real capture
cd software/studio
python3 -I dev/fake_robotd.py --fixture tests/fixtures/now-20261018.jsonl \
    --net-mode hotspot --net-state-file ./state-dev/net.json          # listens on 17001/17002
python3 -I run.py --listen 127.0.0.1:18080 --robotd tcp:127.0.0.1:17001 --configd tcp:127.0.0.1:17002 \
    --net-state ./state-dev/net.json --dev-autologin --state-dir ./state-dev --log-dir ./logs-dev
# fake_robotd options: --mode commissioning|motion, --calib factory, --posture limp|policy|commissioning|starting

# Image build scripts
cd software/image && python3 -I -m unittest discover -s tests -v
python3 -I -m unittest discover -s software/image/refresh1104 -p test_publish.py   # what CI runs

# Updater, Orange Pi, A7Z: same unittest discover pattern in their tests/ or test_*.py files
cd radxa-cubie-a7z/thermal && python3 -m unittest -v test_thermal_policy

# duck-echo (local voice)
cd software/duck-echo && python3 -m unittest discover -v

# Training Studio
cd software/training-studio && python -m unittest discover -s tests -v && node --test tests/state.test.mjs

# Training (see software/training/CLAUDE.md)
cd software/training && uv run --with pytest pytest tests/

# Bench tools
cd tools/servo-web && python -m pytest test_*.py && node --test test_imu_attitude.cjs
cd tools/FeeTech_HD1910M_Servo && cargo test      # protocol/memory-table tests, no hardware

# Upstream reference repos (cloned into gitignored upstream/)
bash scripts/fetch_upstream.sh
```

Studio's Node tests (Node ≥ 22, no npm packages) come in three kinds:
- `tests/*.test.mjs` are standalone `node:test` files: `node --test tests/stepper.test.mjs`.
- `tests/*_unit.mjs` are driven by a matching Python test (e.g. `test_duck3d.py`, `test_sensors_ui.py`), so `run_tests.py` covers them.
- `tests/*_e2e.mjs` are driven by `test_*_e2e.py`. These start fake robotd + Studio + headless Edge over CDP. They are skipped automatically when Node or Edge is missing; set `STUDIO_E2E=0` to force-skip them. Each `.mjs` header documents how to run it alone.

## Conventions that matter

- **Line endings are load-bearing.** `.gitattributes` forces LF for `*.sh`, `*.service`, `software/image/overlay/**`, `software/image/calib/**`, `software/studio/deploy/**`, `software/studio/run.py`, and all of `radxa-cubie-a7z/**`; the image build rejects overlays containing CR. Binary formats (stl/step/pdf/xlsx/EDA) must be declared binary there when adding new types.
- Docs are written in Simplified Chinese; when changing a doc that has an `.en.md` twin (README, BUILD-LOG, docs/README, etc.), keep the English version consistent.
- Docs carefully distinguish what was **verified on real hardware** vs. only tested in software/simulation vs. pending. Preserve that distinction; don't upgrade a claim to "verified" without evidence. Dated status notes are kept as history rather than rewritten.
- Upstream-tracking commits (`docs: track …`/`docs: record …`) update `docs/官方更新跟踪.md` together with `docs/upstream-status.json` (dated snapshot of upstream repos/PRs/releases).
- Model files shipped in the image are under a personal non-commercial license (not open source); code is Apache-2.0, training meshes CC BY-NC-SA. See `NOTICE.md` before redistributing anything.
