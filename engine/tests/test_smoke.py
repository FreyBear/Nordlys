"""Smoke tests for the Phase 0 engine skeleton."""

from __future__ import annotations

import subprocess
import sys
from importlib.metadata import entry_points
from pathlib import Path

from platformdirs import PlatformDirs

import nordlys_engine.analysis
import nordlys_engine.api
import nordlys_engine.audio
import nordlys_engine.control
import nordlys_engine.director
import nordlys_engine.dmx
import nordlys_engine.fixtures
import nordlys_engine.library
import nordlys_engine.selector
import nordlys_engine.timeline
import nordlys_engine.transitions
from nordlys_engine import __version__
from nordlys_engine.platform.paths import (
    directories,
    user_cache_dir,
    user_config_dir,
    user_data_dir,
)


def test_version_is_a_dotted_string() -> None:
    assert isinstance(__version__, str)
    assert __version__
    assert all(part.isdigit() for part in __version__.split("."))


def test_console_script_is_registered() -> None:
    scripts = {
        item.name: item.value
        for item in entry_points(group="console_scripts")
        if item.name in {"nordlys-engine", "nordlys-analyze"}
    }
    assert scripts["nordlys-engine"] == "nordlys_engine.__main__:main"
    assert scripts["nordlys-analyze"] == "nordlys_engine.analysis.cli:main"


def test_entrypoint_logs_version() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "nordlys_engine"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0
    assert __version__ in completed.stderr


def test_platform_dirs_follow_platformdirs() -> None:
    expected: PlatformDirs = directories()
    paths = (user_data_dir(), user_config_dir(), user_cache_dir())
    assert paths == (
        Path(expected.user_data_dir),
        Path(expected.user_config_dir),
        Path(expected.user_cache_dir),
    )
    # Windows and macOS use the same directory for data and config.
    assert user_cache_dir() != user_data_dir()
    for path in paths:
        assert path.is_absolute()
        assert "Nordlys" in path.parts


def test_placeholder_modules_import_without_heavy_dependencies() -> None:
    modules = (
        nordlys_engine.analysis,
        nordlys_engine.api,
        nordlys_engine.audio,
        nordlys_engine.control,
        nordlys_engine.director,
        nordlys_engine.dmx,
        nordlys_engine.fixtures,
        nordlys_engine.library,
        nordlys_engine.selector,
        nordlys_engine.timeline,
        nordlys_engine.transitions,
    )
    assert all(module.__doc__ for module in modules)
    for name in ("torch", "demucs", "beat_this"):
        assert name not in sys.modules
