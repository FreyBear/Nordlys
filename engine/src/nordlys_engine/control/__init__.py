"""DJ controls.

The same commands arrive from the Svelte UI, the web remote and MIDI.
Momentary black, punch, blitz and build-up are released when the client
disconnects or stops refreshing.
"""

from nordlys_engine.control.commands import COMMANDS, ControlCommand
from nordlys_engine.control.surface import ControlSurface

__all__ = [
    "COMMANDS",
    "ControlCommand",
    "ControlSurface",
]
