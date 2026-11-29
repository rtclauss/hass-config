from __future__ import annotations

from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
MEDIA_PLAYER_PATH = ROOT / "packages" / "media_player.yaml"

# The Smart Cat integration tests need Home Assistant's test harness, which
# also disables sockets and changes the event loop for every test. They run in
# their own CI job (pytest tests/smartcat_ha); skip them in the normal suite.
try:
    import pytest_homeassistant_custom_component  # noqa: F401
except ImportError:
    collect_ignore = ["smartcat_ha"]


SYNTHETIC_RENDER_CACHE_KEY = "private_config/synthetic_renders"
_foreign_renders: list[str] = []


def pytest_sessionstart(session: pytest.Session) -> None:
    """Materialize synthetic ignored YAML before test modules import it.

    Outputs this hook rendered earlier are refreshed when their template
    changes (refs #1270). Other existing outputs, such as real renders from
    .private-runtime-config/values.json, are never replaced.
    """
    sys.path.insert(0, str(ROOT))
    from scripts.render_private_config import refresh_synthetic

    cache = getattr(session.config, "cache", None)
    known = cache.get(SYNTHETIC_RENDER_CACHE_KEY, {}) if cache is not None else {}
    record, foreign = refresh_synthetic(
        ROOT,
        ROOT / "docs/private_config_manifest.json",
        ROOT / "examples/private_values.example.json",
        known if isinstance(known, dict) else {},
    )
    if cache is not None:
        cache.set(SYNTHETIC_RENDER_CACHE_KEY, record)
    _foreign_renders[:] = foreign


def pytest_terminal_summary(terminalreporter) -> None:
    if not _foreign_renders:
        return
    terminalreporter.section("stale or private rendered config", sep="-", yellow=True)
    terminalreporter.write_line(
        "These ignored outputs differ from the synthetic render of their current "
        "template and were left untouched, so tests may read outdated YAML:"
    )
    for path in _foreign_renders:
        terminalreporter.write_line(f"  {path}")
    terminalreporter.write_line(
        "If they are leftover synthetic renders (not real private renders), delete "
        "them and re-run, e.g.: rm " + " ".join(_foreign_renders)
    )


@pytest.fixture
def media_player_config_text() -> str:
    return MEDIA_PLAYER_PATH.read_text(encoding="utf-8")
