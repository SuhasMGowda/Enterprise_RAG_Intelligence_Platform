import logging
import sys

from backend.config import Settings


def configure_logging(settings: Settings) -> None:
    """Configure simple structured logs for local and container execution."""

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
