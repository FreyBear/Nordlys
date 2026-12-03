"""DMX output.

Frames leave through :class:`~nordlys_engine.dmx.safety.SafetyGate`. Network
senders are opt-in. The default path is :class:`~nordlys_engine.dmx.output.NullOutput`
or :class:`~nordlys_engine.dmx.output.PreviewOutput`.
"""

from nordlys_engine.dmx.output import (
    TARGET_FRAME_HZ,
    FanoutOutput,
    NullOutput,
    PreviewOutput,
)

__all__ = [
    "TARGET_FRAME_HZ",
    "FanoutOutput",
    "NullOutput",
    "PreviewOutput",
]
