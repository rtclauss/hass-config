"""The bed-presence pads read crossed: east triggers use the left channel."""

from __future__ import annotations

from pathlib import Path

import yaml

ZIGBEE_ZWAVE_PATH = Path(__file__).resolve().parents[1] / "packages" / "zigbee_zwave.yaml"
LEFT = "binary_sensor.bed_presence_2d0670_bed_occupied_left"
RIGHT = "binary_sensor.bed_presence_2d0670_bed_occupied_right"


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_multi_constructor("!", lambda loader, suffix, node: None)


def _side_of_bed_triggers() -> list[dict]:
    package = yaml.load(ZIGBEE_ZWAVE_PATH.read_text(encoding="utf-8"), Loader=_Loader)
    automation = next(a for a in package["automation"] if a.get("id") == "side_of_bed_toggles")
    return [t for t in automation["trigger"] if t.get("trigger") == "state"]


def test_west_triggers_use_right_channel_and_east_use_left() -> None:
    pad_triggers = [t for t in _side_of_bed_triggers() if t["entity_id"] in (LEFT, RIGHT)]
    assert len(pad_triggers) == 8
    for trigger in pad_triggers:
        side = trigger["id"].split("_", 1)[0]
        expected = RIGHT if side == "west" else LEFT
        assert trigger["entity_id"] == expected, trigger["id"]
