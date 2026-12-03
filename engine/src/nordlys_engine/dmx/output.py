"""DMX frame sinks.

``NullOutput`` discards frames. ``PreviewOutput`` keeps the latest frame for
the future 3D view and for the WebSocket preview feed. Network senders live
in their own modules and are not constructed here, so importing this module
does not open a socket.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

DMX_CHANNELS = 512
# SPEC goal. Not a measured frame rate.
TARGET_FRAME_HZ = 40


class DmxOutput(Protocol):
    """One universe per call. ``data`` is up to 512 channel bytes."""

    def send_frame(self, universe: int, data: bytes) -> None:
        """Send one frame. Implementations must not raise on a dead socket."""

    def close(self) -> None:
        """Release sockets. Safe to call more than once."""


class NullOutput:
    """Throws frames away. Tests and the default engine path use this."""

    def send_frame(self, universe: int, data: bytes) -> None:
        del universe, data

    def close(self) -> None:
        return


@dataclass(frozen=True)
class PreviewFrame:
    """One safe frame, after the safety gate."""

    universe: int
    data: bytes
    t_ms: int
    scene: str


PreviewListener = Callable[[PreviewFrame], None]


class PreviewOutput:
    """In-memory output the simulator can subscribe to.

    The WebSocket server forwards :class:`PreviewFrame` as ``preview/0.1``.
    Listeners are called on the thread that sends the frame and must not block.
    """

    def __init__(self) -> None:
        self.latest: dict[int, bytes] = {}
        self.t_ms = 0
        self.scene = ""
        self._listeners: list[PreviewListener] = []

    def set_context(self, t_ms: int, scene: str) -> None:
        self.t_ms = t_ms
        self.scene = scene

    def subscribe(self, listener: PreviewListener) -> Callable[[], None]:
        self._listeners.append(listener)

        def unsubscribe() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return unsubscribe

    def send_frame(self, universe: int, data: bytes) -> None:
        payload = bytes(data[:DMX_CHANNELS])
        self.latest[universe] = payload
        frame = PreviewFrame(universe, payload, self.t_ms, self.scene)
        for listener in list(self._listeners):
            listener(frame)

    def close(self) -> None:
        self._listeners.clear()


class FanoutOutput:
    """Send the same frame to several outputs. A failure in one does not stop the others."""

    def __init__(self, outputs: tuple[DmxOutput, ...] | list[DmxOutput]) -> None:
        self._outputs = tuple(outputs)

    def send_frame(self, universe: int, data: bytes) -> None:
        for output in self._outputs:
            output.send_frame(universe, data)

    def close(self) -> None:
        for output in self._outputs:
            output.close()
