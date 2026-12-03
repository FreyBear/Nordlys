"""Art-Net output.

Uses stupidArtnet (MIT). The default target is ``127.0.0.1``. Patch universes
are 1-based; Art-Net's first universe is 0, so universe 1 is sent as 0.
The simplified header covers universes 1..256.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

ARTNET_PORT = 6454


class ArtNetOutput:
    """One UDP socket per universe, sending only when a frame is handed over."""

    def __init__(self, target: str = "127.0.0.1", *, port: int = ARTNET_PORT) -> None:
        self._target = target
        self._port = port
        self._nodes: dict[int, Any] = {}
        self._closed = False

    def send_frame(self, universe: int, data: bytes) -> None:
        if self._closed:
            return
        if universe not in range(1, 257):
            logger.warning("Art-Net universe %s is outside 1..256", universe)
            return
        try:
            node = self._nodes.get(universe)
            if node is None:
                from stupidArtnet import StupidArtnet

                node = StupidArtnet(
                    self._target,
                    universe - 1,
                    512,
                    40,
                    True,
                    False,
                    None,
                    False,
                    self._port,
                )
                self._nodes[universe] = node
            payload = bytearray(data[:512])
            if len(payload) < 512:
                payload.extend(bytes(512 - len(payload)))
            node.set(payload)
            node.show()
        except OSError:
            logger.warning("Art-Net send on universe %s failed", universe, exc_info=True)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for node in self._nodes.values():
            close = getattr(node, "close", None)
            if callable(close):
                close()
        self._nodes.clear()
