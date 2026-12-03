"""Process helpers that differ by operating system.

The DMX keeper must outlive the engine. POSIX uses a new session.
Windows uses a new process group. Callers stay in the engine modules.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Mapping, Sequence


def pid_exists(pid: int) -> bool:
    """True when ``pid`` is a live process. A stale pid file is false."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def spawn_detached(
    args: Sequence[str],
    *,
    stdout: int | None = subprocess.DEVNULL,
    stderr: int | None = subprocess.DEVNULL,
    env: Mapping[str, str] | None = None,
) -> subprocess.Popen[str]:
    """Start a process that keeps running after its parent exits."""
    command = [str(part) for part in args]
    if sys.platform == "win32":
        return subprocess.Popen(
            command,
            stdout=stdout,
            stderr=stderr,
            env=None if env is None else dict(env),
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            text=True,
        )
    return subprocess.Popen(
        command,
        stdout=stdout,
        stderr=stderr,
        env=None if env is None else dict(env),
        start_new_session=True,
        text=True,
    )
