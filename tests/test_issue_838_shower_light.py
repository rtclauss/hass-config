from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LIGHT_TEMPLATE = ROOT / "private_templates" / "light.yaml.tmpl"
CANONICAL_SHOWER_LIGHT = "light.owner_suite_bathroom_shower"
STALE_SHOWER_LIGHT = "light.owner_suite_bathroom_shower_switch"


def _automation_block(automation_id: str) -> str:
    text = LIGHT_TEMPLATE.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"^  - id: {re.escape(automation_id)}\n(.*?)(?=^  - (?:id|alias): |\Z)",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(text)
    if match is None:
        raise AssertionError(f"Could not find automation block {automation_id!r}")
    return match.group(0)


def test_owner_suite_bathroom_shutdowns_use_the_live_shower_light() -> None:
    for automation_id in (
        "owner_suite_bath_light_auto_off_in_bed",
        "owner_suite_bath_light_auto_toggle",
    ):
        block = _automation_block(automation_id)
        assert CANONICAL_SHOWER_LIGHT in block
        assert STALE_SHOWER_LIGHT not in block


def test_retired_shower_light_id_is_not_a_light_target() -> None:
    text = LIGHT_TEMPLATE.read_text(encoding="utf-8")
    assert re.search(rf"\b{re.escape(STALE_SHOWER_LIGHT)}\b", text) is None
