"""UI and remote API.

Phase 2 serves timeline JSON on a localhost WebSocket using the
``websockets`` library (ADR-016). The tablet remote can add HTTP later.
"""

from nordlys_engine.api.server import RunningServer, start_server, status_event

__all__ = ["RunningServer", "start_server", "status_event"]
