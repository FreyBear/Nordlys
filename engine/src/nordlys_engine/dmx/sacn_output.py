"""sACN / E1.31 output.

Uses the ``sacn`` library (MIT). The default destination is unicast
``127.0.0.1`` and multicast is off, so constructing an output does not put
DMX on a venue network. Universe numbers are 1-based, matching the patch.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class SacnOutput:
    """One sACN sender. Frames are flushed on the caller thread."""

    def __init__(
        self,
        destination: str = "127.0.0.1",
        *,
        multicast: bool = False,
        bind_address: str | None = None,
        source_name: str = "Nordlys",
    ) -> None:
        import sacn

        self._destination = destination
        self._multicast = multicast
        bind = (
            bind_address
            if bind_address is not None
            else ("0.0.0.0" if multicast or destination != "127.0.0.1" else "127.0.0.1")
        )
        self._sender: Any = sacn.sACNsender(
            bind_address=bind,
            bind_port=0,
            source_name=source_name[:63],
            universeDiscovery=False,
            fps=40,
        )
        self._sender.manual_flush = True
        self._sender.start()
        self._active: set[int] = set()
        self._closed = False

    def send_frame(self, universe: int, data: bytes) -> None:
        if self._closed:
            return
        if universe not in range(1, 64000):
            logger.warning("sACN universe %s is outside 1..63999", universe)
            return
        try:
            if universe not in self._active:
                self._sender.activate_output(universe)
                output = self._sender[universe]
                output.multicast = self._multicast
                if not self._multicast:
                    output.destination = self._destination
                self._active.add(universe)
            self._sender[universe].dmx_data = tuple(data[:512])
            self._sender.flush([universe])
        except OSError:
            logger.warning("sACN send on universe %s failed", universe, exc_info=True)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._sender.stop()
