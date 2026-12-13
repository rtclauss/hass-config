from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import pytest
import yaml

from scripts import prune_scrypted_snapshots as retention
from scripts.prune_scrypted_snapshots import (
    RETENTION,
    SNAPSHOT_DIRECTORY,
    prune_snapshots,
)

ROOT = Path(__file__).resolve().parents[1]
PACKAGE_PATH = ROOT / "packages" / "scrypted_retention.yaml"


def _set_mtime(path: Path, timestamp: float) -> None:
    os.utime(path, (timestamp, timestamp), follow_symlinks=False)


def test_prune_snapshots_deletes_only_expired_jpegs_in_target_directory(tmp_path: Path) -> None:
    now = 2_000_000_000.0
    cutoff = now - RETENTION.total_seconds()

    expired_jpg = tmp_path / "expired.jpg"
    expired_uppercase_jpg = tmp_path / "expired-uppercase.JPG"
    boundary_jpg = tmp_path / "boundary.jpg"
    recent_jpg = tmp_path / "recent.jpg"
    expired_png = tmp_path / "expired.png"
    nested_directory = tmp_path / "nested.jpg"

    for path in (expired_jpg, expired_uppercase_jpg, boundary_jpg, recent_jpg, expired_png):
        path.write_bytes(b"synthetic image")
    nested_directory.mkdir()

    _set_mtime(expired_jpg, cutoff - 1)
    _set_mtime(expired_uppercase_jpg, cutoff - 1)
    _set_mtime(boundary_jpg, cutoff)
    _set_mtime(recent_jpg, cutoff + 1)
    _set_mtime(expired_png, cutoff - 1)
    _set_mtime(nested_directory, cutoff - 1)

    assert prune_snapshots(tmp_path, now=now) == 2
    assert not expired_jpg.exists()
    assert not expired_uppercase_jpg.exists()
    assert boundary_jpg.exists()
    assert recent_jpg.exists()
    assert expired_png.exists()
    assert nested_directory.is_dir()


def test_prune_snapshots_ignores_missing_directory(tmp_path: Path) -> None:
    assert prune_snapshots(tmp_path / "missing", now=2_000_000_000.0) == 0


def test_prune_snapshots_tolerates_file_disappearing_before_stat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expired_jpg = tmp_path / "expired.jpg"
    expired_jpg.write_bytes(b"synthetic image")
    original_stat = Path.stat

    def disappearing_stat(path: Path, *args: object, **kwargs: object) -> os.stat_result:
        if path == expired_jpg:
            raise FileNotFoundError
        return original_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", disappearing_stat)

    assert prune_snapshots(tmp_path, now=2_000_000_000.0) == 0


def test_prune_snapshots_tolerates_file_disappearing_before_unlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 2_000_000_000.0
    expired_jpg = tmp_path / "expired.jpg"
    expired_jpg.write_bytes(b"synthetic image")
    _set_mtime(expired_jpg, now - RETENTION.total_seconds() - 1)
    original_unlink = Path.unlink

    def disappearing_unlink(path: Path, *args: object, **kwargs: object) -> None:
        if path == expired_jpg:
            raise FileNotFoundError
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", disappearing_unlink)

    assert prune_snapshots(tmp_path, now=now) == 0
    assert expired_jpg.exists()


def test_prune_snapshots_tolerates_scrypted_replacing_directory_during_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 2_000_000_000.0
    expired_jpg = tmp_path / "expired.jpg"
    expired_jpg.write_bytes(b"synthetic image")
    _set_mtime(expired_jpg, now - RETENTION.total_seconds() - 1)
    original_iterdir = Path.iterdir

    def disappearing_iterdir(path: Path):
        if path != tmp_path:
            return original_iterdir(path)

        def entries():
            yield expired_jpg
            raise FileNotFoundError

        return entries()

    monkeypatch.setattr(Path, "iterdir", disappearing_iterdir)

    assert prune_snapshots(tmp_path, now=now) == 1
    assert not expired_jpg.exists()


def test_prune_snapshots_does_not_follow_symlinks_outside_directory(tmp_path: Path) -> None:
    now = 2_000_000_000.0
    directory = tmp_path / "snapshots"
    outside_jpg = tmp_path / "outside.jpg"
    linked_jpg = directory / "linked.jpg"

    directory.mkdir()
    outside_jpg.write_bytes(b"synthetic image")
    linked_jpg.symlink_to(outside_jpg)
    _set_mtime(outside_jpg, now - RETENTION.total_seconds() - 1)

    assert prune_snapshots(directory, now=now) == 0
    assert linked_jpg.is_symlink()
    assert outside_jpg.exists()


def test_main_reports_only_deleted_count(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(retention, "prune_snapshots", lambda: 3)

    retention.main()

    assert capsys.readouterr().out == "Deleted 3 expired Scrypted snapshot(s).\n"


def test_package_runs_fixed_six_hour_cleanup_hourly() -> None:
    package = yaml.safe_load(PACKAGE_PATH.read_text(encoding="utf-8"))
    automation = package["automation"][0]

    assert SNAPSHOT_DIRECTORY == Path("/config/www/scrypted/tmp")
    assert RETENTION == timedelta(hours=6)
    assert package["shell_command"]["prune_scrypted_notification_snapshots"] == (
        "python3 /config/scripts/prune_scrypted_snapshots.py"
    )
    assert automation["triggers"] == [
        {
            "trigger": "time_pattern",
            "minutes": 17,
            "note": "Run hourly away from the top-of-hour automation burst.",
        }
    ]
    assert automation["actions"][0]["action"] == (
        "shell_command.prune_scrypted_notification_snapshots"
    )
    assert automation["mode"] == "single"
    assert automation["trace"] == {"stored_traces": 10}
