"""#943: the nightly garage opener restart presses the ratgdo device's own
restart button instead of the retired web-server URL that returned 404."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "private_templates" / "car.yaml.tmpl"


def _block() -> str:
    text = TEMPLATE.read_text(encoding="utf-8")
    start = text.index("  - id: do_restart_garage_door_esp")
    return text[start : text.index("\n  - id:", start + 1)]


def test_restart_presses_the_garage_device_button():
    block = _block()
    assert "action: button.press" in block
    assert "device_id('cover.garage_door')" in block
    assert "continue_on_error: true" in block
    assert "rest_command" not in block


def test_no_hardware_id_or_url_is_committed():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert "restart_garage_opener" not in text
    assert not re.search(r"button\.ratgdo\w*_[0-9a-f]{6}_restart", text)
