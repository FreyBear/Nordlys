"""The keeper holds the last look, then fades to a dim work light."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from nordlys_engine.dmx.failsafe import (
    FADE_MS,
    HOLD_MS,
    WORK_LEVEL,
    FailsafeKeeper,
    UniversePlan,
    plan_to_json,
    plans_from_patch,
)
from nordlys_engine.dmx.keeper import KeeperClient
from nordlys_engine.dmx.output import DMX_CHANNELS
from nordlys_engine.fixtures.builtin import demo_patch, library_with_builtins


def test_silence_holds_then_fades_without_black_or_strobe() -> None:
    keeper = FailsafeKeeper(hold_ms=400, fade_ms=400, alive_ms=50)
    keeper.set_plan({1: _plan()})
    bright = _live_frame()
    keeper.note_frame(1, bright, 0.0)

    live = keeper.frames_at(0.01)[0]
    assert live.phase == "live"
    assert live.data[4] == 200
    assert live.data[0] == 255

    held = keeper.frames_at(0.1)[0]
    assert held.phase == "hold"
    assert held.data[4] == 250
    assert held.data[0] == 255
    assert held.data[5] == 100
    assert any(held.data)

    fading = keeper.frames_at(0.6)[0]
    assert fading.phase == "fade"
    assert fading.data[0] not in {0, 255}
    assert 46 <= fading.data[0] < 255
    assert fading.data[4] == 250
    assert fading.data[5] == 100

    work = keeper.frames_at(2.0)[0]
    assert work.phase == "work"
    assert work.data[0] == round(WORK_LEVEL * 255)
    assert work.data[4] == 250
    assert work.data[5] == 100
    assert work.data != bytes(DMX_CHANNELS)
    assert HOLD_MS == 2500
    assert FADE_MS == 4000


def test_patch_work_light_is_dim_and_opens_the_shutter() -> None:
    plans = plans_from_patch(demo_patch(), library_with_builtins())
    plan = plans[1]
    assert plan.work[0] == round(WORK_LEVEL * 255)
    assert plan.strobe
    assert all(value == 255 for value in plan.strobe_safe)
    assert plan.freeze


def test_keeper_process_fades_after_the_sender_stops(tmp_path: Path) -> None:
    record = tmp_path / "frames.jsonl"
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "nordlys_engine.dmx.keeper",
            "--output",
            "null",
            "--record",
            str(record),
            "--hold-ms",
            "180",
            "--fade-ms",
            "180",
            "--alive-ms",
            "40",
            "--hz",
            "40",
            "--state",
            str(tmp_path / "keeper.json"),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    try:
        assert process.stdout is not None
        line = process.stdout.readline()
        assert line.startswith("LISTENING ")
        port = int(line.split()[1])
        client = KeeperClient(port)
        client.send_config(plan_to_json({1: _plan()}))
        client.send_frame(1, _live_frame())
        time.sleep(0.5)
        client.close()
    finally:
        process.terminate()
        process.wait(timeout=5)
    rows = [json.loads(line) for line in record.read_text(encoding="utf-8").splitlines() if line]
    phases = {row["phase"] for row in rows}
    assert "hold" in phases
    assert "work" in phases
    work = next(row for row in reversed(rows) if row["phase"] == "work")
    frame = bytes.fromhex(str(work["data"]))
    assert frame[0] == round(WORK_LEVEL * 255)
    assert frame[4] == 250
    assert frame[5] == 100
    assert frame != bytes(DMX_CHANNELS)


def _plan() -> UniversePlan:
    work = bytearray(DMX_CHANNELS)
    work[0] = round(WORK_LEVEL * 255)
    work[1] = 255
    work[2] = 176
    work[3] = 69
    return UniversePlan(strobe=(4,), strobe_safe=(250,), freeze=(5,), work=bytes(work))


def _live_frame() -> bytes:
    frame = bytearray(DMX_CHANNELS)
    frame[0] = 255
    frame[4] = 200
    frame[5] = 100
    return bytes(frame)
