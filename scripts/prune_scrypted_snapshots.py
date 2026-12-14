"""Bound retention for Scrypted notification images exposed under ``/local``."""

from __future__ import annotations

import stat
import time
from datetime import timedelta
from pathlib import Path

SNAPSHOT_DIRECTORY = Path("/config/www/scrypted/tmp")
RETENTION = timedelta(hours=6)


def prune_snapshots(
    directory: Path = SNAPSHOT_DIRECTORY,
    *,
    now: float | None = None,
) -> int:
    """Delete expired JPEG files directly inside the Scrypted snapshot directory."""

    try:
        entries = directory.iterdir()
    except FileNotFoundError:
        return 0

    cutoff = (time.time() if now is None else now) - RETENTION.total_seconds()
    deleted = 0

    try:
        for entry in entries:
            try:
                metadata = entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue

            if not stat.S_ISREG(metadata.st_mode):
                continue
            if entry.suffix.lower() != ".jpg" or metadata.st_mtime >= cutoff:
                continue

            try:
                entry.unlink()
            except FileNotFoundError:
                continue
            deleted += 1
    except FileNotFoundError:
        # Scrypted removes and recreates this directory when its HA plugin loads.
        return deleted

    return deleted


def main() -> None:
    """Prune expired snapshots without disclosing their generated filenames."""

    deleted = prune_snapshots()
    print(f"Deleted {deleted} expired Scrypted snapshot(s).")


if __name__ == "__main__":
    main()
