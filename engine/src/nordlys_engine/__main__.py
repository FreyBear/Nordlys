"""Start the engine sidecar.

With no arguments the process logs its version and exits. Offline analysis
is ``nordlys-analyze``. ``--serve`` binds the localhost WebSocket.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import tempfile
from pathlib import Path

from nordlys_engine import __version__
from nordlys_engine.analysis.audio_io import AUDIO_EXTENSIONS
from nordlys_engine.analysis.constants import ANALYSIS_VERSION
from nordlys_engine.analysis.demo_audio import write_demo_wav
from nordlys_engine.analysis.pipeline import analyze_path
from nordlys_engine.api.server import LOCALHOST, start_server
from nordlys_engine.api.session_log import SessionLogger, default_log_path
from nordlys_engine.audio.backend import open_backend
from nordlys_engine.audio.player import Player
from nordlys_engine.control.remote import start_remote
from nordlys_engine.director.show import Show
from nordlys_engine.dmx.artnet_output import ArtNetOutput
from nordlys_engine.dmx.failsafe import plan_to_json, plans_from_patch
from nordlys_engine.dmx.keeper import KeeperClient, ensure_keeper
from nordlys_engine.dmx.output import NullOutput, PreviewOutput
from nordlys_engine.dmx.sacn_output import SacnOutput
from nordlys_engine.dmx.safety import ShowSafety
from nordlys_engine.fixtures.mvr_io import import_mvr
from nordlys_engine.fixtures.patch import PatchStore
from nordlys_engine.fixtures.session import open_planner
from nordlys_engine.library.store import LibraryStore
from nordlys_engine.platform.paths import user_data_dir
from nordlys_engine.timeline.events import DEFAULT_HORIZON_BARS
from nordlys_engine.timeline.osc import OscOutput

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> None:
    """Log the version, and serve when ``--serve`` is set."""
    parser = argparse.ArgumentParser(prog="nordlys-engine")
    parser.add_argument("--serve", action="store_true", help="listen for WebSocket clients")
    parser.add_argument("--demo", action="store_true", help="load the synthetic analysis grid")
    parser.add_argument(
        "--play",
        type=Path,
        help="analyse (if needed) and load an audio file or folder for live playback",
    )
    parser.add_argument("--host", default=LOCALHOST)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--osc-host", default=LOCALHOST)
    parser.add_argument("--osc-port", type=int, default=9000)
    parser.add_argument("--no-osc", action="store_true")
    parser.add_argument("--backend", default="auto", choices=("auto", "null", "miniaudio"))
    parser.add_argument("--output", default="null", choices=("null", "preview", "sacn", "artnet"))
    parser.add_argument(
        "--no-keeper",
        action="store_true",
        help="send network DMX from this process (no crash failsafe)",
    )
    parser.add_argument("--sacn-destination", default="127.0.0.1")
    parser.add_argument("--sacn-multicast", action="store_true")
    parser.add_argument("--artnet-host", default="127.0.0.1")
    parser.add_argument("--patch", type=Path)
    parser.add_argument("--rig", type=Path, help="load a rig from an MVR file")
    parser.add_argument("--strobe-hz", type=float, default=10.0)
    parser.add_argument("--remote-pin", default="")
    parser.add_argument("--remote-host", default="127.0.0.1")
    parser.add_argument("--remote-port", type=int, default=8770)
    parser.add_argument("--library", type=Path)
    parser.add_argument("--track-id")
    parser.add_argument("--horizon-bars", type=int, default=DEFAULT_HORIZON_BARS)
    parser.add_argument("--log-file", type=Path, help="write Markdown test session log to path")
    parser.add_argument("--no-log", action="store_true", help="disable session log file")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logger.info("starting nordlys-engine %s", __version__)
    if args.demo and not args.serve:
        parser.error("--demo requires --serve")
    if args.play is not None and not args.serve:
        parser.error("--play requires --serve")
    if args.demo and args.play is not None:
        parser.error("--demo and --play cannot be used together")
    if args.play is not None and not args.play.exists():
        parser.error(f"--play path does not exist: {args.play}")
    if not args.serve:
        return
    if args.host != LOCALHOST:
        parser.error("the engine API listens on 127.0.0.1 only")
    if args.horizon_bars < 1:
        parser.error("--horizon-bars must be positive")
    if args.rig is not None and args.patch is not None:
        parser.error("--rig and --patch cannot be used together")
    try:
        asyncio.run(_serve(args))
    except KeyboardInterrupt:
        logger.info("stopped")


async def _serve(args: argparse.Namespace) -> None:
    if args.library is not None:
        library = args.library
    elif args.play is not None:
        library = user_data_dir() / "library.sqlite"
    else:
        library = Path(tempfile.mkdtemp()) / "library.sqlite"
    store = LibraryStore(library)
    player = Player(store, open_backend(args.backend), horizon_bars=args.horizon_bars)
    patch_store: PatchStore | None = None
    output = _open_output(args)
    show: Show | None = None
    session_log: SessionLogger | None = None
    if not args.no_log:
        log_path = args.log_file or default_log_path(user_data_dir() / "logs")
        session_log = SessionLogger(log_path)
    try:
        use_demo_rig = (
            args.patch is None
            and args.rig is None
            and (args.demo or args.play is not None or args.output == "preview")
        )
        planner = open_planner(use_demo_rig)
        if args.rig is not None:
            planner.rig = import_mvr(args.rig, planner.library)
            patched = planner.patched()
        elif args.patch is not None:
            patch_store = PatchStore(args.patch)
            patched = patch_store.load_into(planner.library)
        elif use_demo_rig:
            patched = planner.patched()
        else:
            patched = ()
        show = Show(
            planner.library, patched, output, safety=ShowSafety(max_strobe_hz=args.strobe_hz)
        )
        if isinstance(output, KeeperClient) and patched:
            output.send_config(plan_to_json(plans_from_patch(patched, planner.library)))
        show.attach(player.bus)
        if session_log is not None:
            session_log.write_header(
                version=__version__,
                backend=player.backend_name,
                output=args.output,
                strobe_hz=args.strobe_hz,
                fixtures=patched,
            )
        if args.demo:
            wav_path = library.parent / "demo.wav"
            write_demo_wav(wav_path)
            outcome = analyze_path(
                wav_path,
                store,
                feature_backend="numpy",
                beat_backend="autocorr",
            )
            if session_log is not None:
                session_log.log_track(outcome.document, "demo.wav")
            player.load_track(str(outcome.document["content_sha256"]))
            logger.info(
                "demo track %s version %s",
                outcome.document["content_sha256"],
                ANALYSIS_VERSION,
            )
        elif args.play is not None:
            first_sha = _load_play_target(args.play, store, session_log)
            player.load_track(first_sha)
        elif args.track_id is not None:
            player.load_track(args.track_id)
        if session_log is not None:
            session_log.start_timeline()
            logger.info("session log: %s", session_log.path)
        osc = None if args.no_osc else OscOutput(args.osc_host, args.osc_port)
        server = await start_server(
            player,
            host=args.host,
            port=args.port,
            osc=osc,
            show=show,
            rig=planner,
            session_log=session_log,
        )
        remote = None
        if args.remote_pin:
            remote = await start_remote(
                show,
                host=args.remote_host,
                port=args.remote_port,
                pin=args.remote_pin,
            )
            logger.info("remote http://%s:%s", remote.host, remote.port)
        logger.info(
            "websocket ws://%s:%s backend=%s output=%s",
            server.host,
            server.port,
            player.backend_name,
            args.output,
        )
        try:
            await asyncio.Future()
        finally:
            await server.close()
            if remote is not None:
                await remote.close()
    finally:
        if show is not None:
            show.close()
        else:
            output.close()
        player.close()
        store.close()
        if patch_store is not None:
            patch_store.close()
        if session_log is not None:
            session_log.close()


def _load_play_target(
    target: Path, store: LibraryStore, session_log: SessionLogger | None = None
) -> str:
    """Analyse one audio file or folder into ``store`` and return the first track's SHA-256."""
    if target.is_dir():
        files = sorted(
            path
            for path in target.rglob("*")
            if path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS
        )
    else:
        files = [target]
    if not files:
        raise RuntimeError(f"no supported audio files found in {target}")
    first_sha: str | None = None
    for path in files:
        outcome = analyze_path(path, store)
        sha = str(outcome.document["content_sha256"])
        bpm = outcome.document.get("bpm")
        key = outcome.document.get("key")
        camelot = key.get("camelot") if isinstance(key, dict) else "-"
        status = "cached" if outcome.skipped else "analysed"
        logger.info("%s %s (BPM=%s, key=%s, sha=%s)", status, path.name, bpm, camelot, sha[:10])
        if session_log is not None:
            session_log.log_track(outcome.document, path.name)
        if first_sha is None:
            first_sha = sha
    assert first_sha is not None
    return first_sha


def _open_output(
    args: argparse.Namespace,
) -> NullOutput | PreviewOutput | SacnOutput | ArtNetOutput | KeeperClient:
    """Network DMX stays off unless the operator asks for it.

    sACN and Art-Net go through the keeper process unless ``--no-keeper``
    is set. The keeper keeps the last look, then the work light, if this
    process stops sending.
    """
    if args.output == "null":
        return NullOutput()
    if args.output == "preview":
        return PreviewOutput()
    if args.output == "sacn":
        if args.no_keeper:
            return SacnOutput(args.sacn_destination, multicast=args.sacn_multicast)
        return ensure_keeper(
            output="sacn",
            destination=args.sacn_destination,
            multicast=args.sacn_multicast,
        )
    if args.output == "artnet":
        if args.no_keeper:
            return ArtNetOutput(args.artnet_host)
        return ensure_keeper(output="artnet", destination=args.artnet_host)
    raise ValueError(f"unknown output {args.output}")


if __name__ == "__main__":
    main()
