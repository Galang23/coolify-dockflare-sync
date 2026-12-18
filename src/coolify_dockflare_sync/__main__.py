"""Entrypoint for coolify-dockflare-sync."""

from __future__ import annotations

import logging
import signal
import sys
import threading

from coolify_dockflare_sync.config import ConfigError, load_config
from coolify_dockflare_sync.coolify import CoolifyClient, CoolifyError
from coolify_dockflare_sync.dockflare import DockFlareClient, DockFlareError
from coolify_dockflare_sync.sync import run_sync_once

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("coolify_dockflare_sync")


def main() -> int:
    try:
        config = load_config()
    except ConfigError as exc:
        logger.error("Configuration error: %s", exc)
        return 1

    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("Received signal %s, shutting down...", signum)
        stop_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    logger.info(
        "Starting coolify-dockflare-sync (poll=%ss, sync_delete=%s, dry_run=%s)",
        config.poll_interval,
        config.sync_delete,
        config.dry_run,
    )

    with (
        CoolifyClient(config.coolify_url, config.coolify_token) as coolify,
        DockFlareClient(config.dockflare_url, config.dockflare_api_key) as dockflare,
    ):
        while not stop_event.is_set():
            try:
                result = run_sync_once(config, coolify, dockflare)
                logger.info(
                    "Sync complete: created=%d updated=%d deleted=%d skipped=%d",
                    len(result.created),
                    len(result.updated),
                    len(result.deleted),
                    len(result.skipped),
                )
            except (CoolifyError, DockFlareError, OSError) as exc:
                logger.error("Sync pass failed: %s", exc)
            stop_event.wait(config.poll_interval)

    return 0


if __name__ == "__main__":
    sys.exit(main())
