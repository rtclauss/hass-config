"""Snapshot retries and isolation across devices and accounts."""

import runpy
from pathlib import Path

report = runpy.run_path(str(Path(__file__).parents[1] / "custom_components/ui_insights/report.py"))


def test_snapshots():
    owners = {}
    now = report["DAY"] * 100
    msg = dict(client="a", label="Phone", revision=1, notes="", rows=[{"at": now}])
    assert report["replace"](owners, "owner", msg, now)
    assert not report["replace"](owners, "owner", msg, now)
    assert report["replace"](owners, "owner", dict(msg, client="b"), now)
    assert report["replace"](owners, "other", msg, now)
    assert report["replace"](owners, "owner", dict(msg, revision=2, rows=[]), now)
    assert not report["replace"](owners, "owner", msg, now)
    assert not owners["owner"]["a"]["rows"]
    assert owners["owner"]["b"]["rows"] and owners["other"]["a"]["rows"]
    report["prune"](owners, now + 30 * report["DAY"])
    assert owners == {"owner": {}, "other": {}}
