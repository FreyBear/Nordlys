"""Start the engine process.

With no arguments the process logs its version and exits, which is what the
Phase 0 smoke test runs. ``--serve`` binds the localhost WebSocket.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path

from nordlys_engine import __version__
from nordlys_engine.api.server import LOCALHOST, start_server
from nordlys_engine.audio.backend import open_backend
from nordlys_engine.audio.player import Player
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.library.synthetic import build_synthetic_analysis, stereo_clicks
from nordlys_engine.timeline.events import DEFAULT_HORIZON_BARS
from nordlys_engine.timeline.osc import OscOutput

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> None:
    """Log the version, and serve when ``--serve`` is set."""
    parser = argparse.ArgumentParser(prog="nordlys-engine")
    parser.add_argument("--serve", action="store_true", help="listen for WebSocket clients")
    parser.add_argument("--demo", action="store_true", help="load the synthetic analysis grid")
    parser.add_argument("--host", default=LOCALHOST)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--osc-host", default=LOCALHOST)
    parser.add_argument("--osc-port", type=int, default=9000)
    parser.add_argument("--no-osc", action="store_true")
    parser.add_argument("--backend", default="auto", choices=("auto", "null", "miniaudio"))
    parser.add_argument("--library", type=Path)
    parser.add_argument("--track-id")
    parser.add_argument("--horizon-bars", type=int, default=DEFAULT_HORIZON_BARS)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logger.info("starting nordlys-engine %s", __version__)
    if args.demo and not args.serve:
        parser.error("--demo requires --serve")
    if not args.serve:
        return
    if args.host != LOCALHOST:
        parser.error("the engine API listens on 127.0.0.1 only")
    if args.horizon_bars < 1:
        parser.error("--horizon-bars must be positive")
    try:
        asyncio.run(_serve(args))
    except KeyboardInterrupt:
        logger.info("stopped")


async def _serve(args: argparse.Namespace) -> None:
    library: Path | str = args.library if args.library is not None else ":memory:"
    store = LibraryStore(library)
    player = Player(store, open_backend(args.backend), horizon_bars=args.horizon_bars)
    try:
        if args.demo:
            analysis = build_synthetic_analysis()
            store.save_analysis(analysis)
            player.load(analysis, stereo_clicks(analysis))
        elif args.track_id is not None:
            player.load_track(args.track_id)
        osc = None if args.no_osc else OscOutput(args.osc_host, args.osc_port)
        server = await start_server(player, host=args.host, port=args.port, osc=osc)
        logger.info(
            "websocket ws://%s:%s backend=%s",
            server.host,
            server.port,
            player.backend_name,
        )
        try:
            await asyncio.Future()
        finally:
            await server.close()
    finally:
        player.close()
        store.close()


if __name__ == "__main__":
    main()
