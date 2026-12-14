from __future__ import annotations

import re
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
LIGHT_TEMPLATE = ROOT / "private_templates" / "light.yaml.tmpl"
LIVE_SHOWER_SWITCH = "light.owner_suite_bathroom_shower_switch"
UNAVAILABLE_SHOWER_LIGHT = "light.owner_suite_bathroom_shower"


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


@pytest.mark.parametrize(
    "automation_id",
    (
        "owner_suite_bath_light_auto_off_in_bed",
        "owner_suite_bath_light_auto_toggle",
    ),
)
def test_owner_suite_bathroom_shutdown_targets_the_live_switch(automation_id: str) -> None:
    block = _automation_block(automation_id)
    actions = re.findall(
        r"(?m)^([ ]*)- action: light\.turn_off\n"
        r"\1  data:\n"
        r"\1    entity_id:\n"
        r"((?:\1      - light\.[a-z0-9_]+\n)+)",
        block,
    )
    assert actions, f"No light.turn_off entity list in {automation_id!r}"
    targets = {entity for _, entries in actions for entity in re.findall(r"light\.\w+", entries)}
    assert LIVE_SHOWER_SWITCH in targets
    assert UNAVAILABLE_SHOWER_LIGHT not in targets


def test_unavailable_shower_light_is_not_referenced_in_the_light_package() -> None:
    text = LIGHT_TEMPLATE.read_text(encoding="utf-8")
    assert re.search(rf"\b{re.escape(UNAVAILABLE_SHOWER_LIGHT)}\b", text) is None
