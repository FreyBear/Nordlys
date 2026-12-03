"""Optional MIDI input ports.

The mapping itself is in :mod:`nordlys_engine.control.midi_map` and does not
need this module. ``python-rtmidi`` is an optional extra because CI has no
controller. The import stays here so the rest of the engine has no OS MIDI code.
"""

from __future__ import annotations


def input_names() -> list[str]:
    """Port names, or an empty list when the optional MIDI extra is not installed."""
    try:
        import rtmidi
    except ImportError:
        return []
    port = rtmidi.MidiIn()
    try:
        ports = port.get_ports()
    finally:
        delete = getattr(port, "delete", None)
        if callable(delete):
            delete()
    if not isinstance(ports, list):
        return []
    return [str(name) for name in ports]
