"""Guard script field selectors against the empty-flow-mapping form.

Home Assistant 2026.12 loaded ``selector: {boolean: {}}`` as an empty selector,
failed schema validation ("Only one type can be specified"), and disabled
script.apply_outdoor_holiday_scene, which broke the outdoor holiday light loop.
Bare ``boolean:`` (null config) loads fine, so require that form everywhere.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELECTOR_TYPE_EMPTY_FLOW = re.compile(r"^(\s*)selector:\s*\n\1  [a-z_]+:\s*\{\}\s*$", re.MULTILINE)


def test_no_selector_type_uses_empty_flow_mapping() -> None:
    offenders = []
    for path in sorted((ROOT / "packages").rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        for match in SELECTOR_TYPE_EMPTY_FLOW.finditer(text):
            line = text.count("\n", 0, match.start()) + 2
            offenders.append(f"{path.relative_to(ROOT)}:{line}")
    assert not offenders, f"Use a bare selector type (e.g. `boolean:`), not `{{}}`: {offenders}"


def test_outdoor_holiday_scene_rotate_selector_is_bare_boolean() -> None:
    text = (ROOT / "packages" / "holidays.yaml").read_text(encoding="utf-8")
    block = text.split("  apply_outdoor_holiday_scene:", 1)[1].split("    sequence:", 1)[0]
    assert re.search(r"selector:\n\s+boolean:\n", block)
