"""#1274: rest_command warnings print the request body, which for the Valetudo
MQTT reloads includes the MQTT password, so they must not reach the log."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


class _Loader(yaml.SafeLoader):
    pass


for tag in ("!secret", "!include", "!include_dir_named", "!include_dir_merge_named", "!include_dir_merge_list", "!include_dir_list", "!env_var"):
    _Loader.add_constructor(tag, lambda loader, node: None)


def test_rest_command_logs_only_errors():
    config = yaml.load((ROOT / "configuration.yaml").read_text(encoding="utf-8"), Loader=_Loader)
    assert config["logger"]["logs"]["homeassistant.components.rest_command"] == "error"


def test_valetudo_reload_script_still_reports_failures_itself():
    text = (ROOT / "packages" / "zigbee_zwave.yaml").read_text(encoding="utf-8")
    script = text[text.index("  reload_valetudo_mqtt_with_retry:") :]
    assert "persistent_notification.create" in script[:6000]
    assert "last HTTP status" in script[:6000]
