"""Start the engine process.

Phase 0 logs the version and exits. It does not open a socket or load models.
"""

import logging

from nordlys_engine import __version__

logger = logging.getLogger(__name__)


def main() -> None:
    """Log the package version and return."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logger.info("starting nordlys-engine %s", __version__)


if __name__ == "__main__":
    main()
