"""Frigate trial: swap script, Frigate-side alerts, and the public config template."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from jinja2.nativetypes import NativeEnvironment
import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packages" / "frigate.yaml"
CONFIG = ROOT / "deploy" / "frigate" / "config.example.yml"
DOC = ROOT / "docs" / "frigate_trial.md"

SCRYPTED_APP = "09e60fb6_scrypted"
FRIGATE_APP = "ccab4aaf_frigate-fa"


class _Loader(yaml.SafeLoader):
    """Safe loader that tolerates Home Assistant's `!secret` tag."""


_Loader.add_constructor("!secret", lambda loader, node: f"!secret {node.value}")


def _load(path: Path) -> dict[str, Any]:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)


def _package() -> dict[str, Any]:
    return _load(PACKAGE)


def _automation(automation_id: str) -> dict[str, Any]:
    return next(a for a in _package()["automation"] if a["id"] == automation_id)


def _env() -> NativeEnvironment:
    # No extra filters: Home Assistant has no `split` filter either, so a
    # template that needs one must fail here too (use the `.split()` method).
    return NativeEnvironment()


def _render(template: Any, context: dict[str, Any]) -> Any:
    if not isinstance(template, str):
        return template
    return _env().from_string(template).render(**context)


def _context(automation: dict[str, Any], payload: dict[str, Any], names: str) -> dict[str, Any]:
    """Evaluate the automation's variables the way Home Assistant does, in order."""
    context: dict[str, Any] = {
        "trigger": {"payload_json": payload},
        "states": lambda entity_id: names if entity_id == "input_text.frigate_suppress_alert_names" else "",
    }
    for key, template in automation.get("variables", {}).items():
        context[key] = _render(template, context)
    return context


def _conditions_pass(automation: dict[str, Any], context: dict[str, Any]) -> bool:
    return all(
        _render(c["value_template"], context) is True
        for c in automation["conditions"]
    )


def _review(
    *,
    kind: str = "new",
    camera: str = "front_door",
    severity: str = "alert",
    objects: list[str] | None = None,
    before_objects: list[str] | None = None,
    sub_labels: list[str] | None = None,
) -> dict[str, Any]:
    def side(objs: list[str]) -> dict[str, Any]:
        return {
            "id": "1700000000.1-abc",
            "camera": camera,
            "severity": severity,
            "data": {
                "detections": ["1700000000.1-abc"],
                "objects": objs,
                "sub_labels": sub_labels or [],
                "zones": [],
            },
        }

    objs = objects if objects is not None else ["person"]
    return {"type": kind, "before": side(before_objects if before_objects is not None else objs), "after": side(objs)}


# --- camera_stack_switch ----------------------------------------------------


def test_switch_script_stops_before_it_starts_and_waits_for_the_coral() -> None:
    script = _package()["script"]["camera_stack_switch"]
    steps = script["sequence"]
    kinds = [
        "stop" if any(a.get("action") == "hassio.app_stop" for a in _walk(step)) else
        "delay" if "delay" in step else
        "start" if any(a.get("action") == "hassio.app_start" for a in _walk(step)) else "?"
        for step in steps
    ]
    assert kinds == ["stop", "stop", "delay", "start"]
    assert script["mode"] == "single"
    assert script["variables"]["scrypted_app"] == SCRYPTED_APP
    assert script["variables"]["frigate_app"] == FRIGATE_APP
    assert script["variables"]["coral_release_seconds"] >= 10


def test_switch_script_only_stops_the_side_that_is_not_the_target() -> None:
    steps = _package()["script"]["camera_stack_switch"]["sequence"]
    stop_scrypted, stop_frigate = steps[0], steps[1]
    assert "stack != 'scrypted'" in stop_scrypted["if"][0]["value_template"]
    assert stop_scrypted["then"][0]["data"]["app"] == "{{ scrypted_app }}"
    assert "stack != 'frigate'" in stop_frigate["if"][0]["value_template"]
    assert stop_frigate["then"][0]["data"]["app"] == "{{ frigate_app }}"
    # A missing/stopped app must not abort the swap.
    assert stop_scrypted["then"][0]["continue_on_error"] is True
    assert stop_frigate["then"][0]["continue_on_error"] is True


def test_switch_script_offers_none_and_starts_exactly_the_requested_stack() -> None:
    script = _package()["script"]["camera_stack_switch"]
    assert script["fields"]["stack"]["selector"]["select"]["options"] == ["scrypted", "frigate", "none"]
    choices = script["sequence"][3]["choose"]
    started = {
        re.search(r"stack == '(\w+)'", c["conditions"][0]["value_template"]).group(1): c["sequence"][0]["data"]["app"]
        for c in choices
    }
    assert started == {"scrypted": "{{ scrypted_app }}", "frigate": "{{ frigate_app }}"}


def _walk(step: dict[str, Any]):
    yield step
    for key in ("then", "else", "sequence"):
        for child in step.get(key, []) or []:
            yield from _walk(child)
    for option in step.get("choose", []) or []:
        for child in option.get("sequence", []) or []:
            yield from _walk(child)


# --- front door person alert ------------------------------------------------


def test_person_alert_fires_for_a_new_front_door_person() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    assert _conditions_pass(auto, _context(auto, _review(), names=""))


def test_person_alert_ignores_other_cameras_severities_and_non_people() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    for payload in (
        _review(camera="dining_room"),
        _review(severity="detection"),
        _review(objects=["car"]),
    ):
        assert not _conditions_pass(auto, _context(auto, payload, names=""))


def test_person_alert_fires_once_when_a_person_joins_an_existing_review() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    joined = _review(kind="update", objects=["car", "person"], before_objects=["car"])
    assert _conditions_pass(auto, _context(auto, joined, names=""))
    repeated = _review(kind="update", objects=["car", "person"], before_objects=["car", "person"])
    assert not _conditions_pass(auto, _context(auto, repeated, names=""))


def test_person_alert_is_skipped_when_a_listed_name_is_already_attached() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    known = _review(sub_labels=["Example"])
    assert not _conditions_pass(auto, _context(auto, known, names="example, other"))
    # Not on the list: still alerts, and a blank list never suppresses.
    assert _conditions_pass(auto, _context(auto, known, names="other"))
    assert _conditions_pass(auto, _context(auto, known, names=""))


def _wait_loop(auto: dict[str, Any]) -> dict[str, Any]:
    return auto["actions"][0]["then"][1]["repeat"]


def test_person_alert_waits_only_when_names_are_configured() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    wait_step, notify_step = auto["actions"]
    assert wait_step["if"][0]["value_template"] == "{{ names | length > 0 }}"
    assert auto["variables"]["known_seen"] is False
    assert "deadline" in wait_step["then"][0]["variables"]

    loop = _wait_loop(auto)
    wait = loop["sequence"][0]
    assert wait["continue_on_timeout"] is True
    assert wait["wait_for_trigger"][0]["topic"] == "frigate/reviews"
    assert "known_seen or as_timestamp(now()) >= deadline" in loop["until"][0]["value_template"]

    # Notify unless a listed name was seen; with no names the wait never runs.
    gate = notify_step["if"][0]["value_template"]
    assert _render(gate, {"known_seen": False}) is True
    assert _render(gate, {"known_seen": True}) is False


def test_wait_trigger_does_not_rely_on_script_variables() -> None:
    # Home Assistant renders an MQTT trigger's value_template with the message
    # payload only, so a filter there cannot see review_id or names.
    trigger = _wait_loop(_automation("frigate_front_door_person_alert_unless_known"))["sequence"][0][
        "wait_for_trigger"
    ][0]
    assert "value_template" not in trigger
    assert "payload" not in trigger


def test_wait_loop_flags_only_the_same_review_with_a_listed_name() -> None:
    template = _wait_loop(_automation("frigate_front_door_person_alert_unless_known"))["sequence"][1][
        "variables"
    ]["known_seen"]

    def seen(trigger: Any) -> Any:
        return _render(template, {"wait": {"trigger": trigger}, "review_id": "r1", "names": ["example"]})

    def message(after_id: str, sub_labels: list[str]) -> dict[str, Any]:
        return {"payload_json": {"after": {"id": after_id, "data": {"sub_labels": sub_labels}}}}

    assert seen(message("r1", ["Example"])) is True
    assert seen(message("r1", [])) is False
    assert seen(message("r2", ["Example"])) is False
    assert seen(None) is False  # the wait timed out


def test_unset_helper_states_mean_no_names() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    for raw in ("unknown", "unavailable", "", " , "):
        assert _context(auto, _review(), names=raw)["names"] == []
    assert _context(auto, _review(), names="Example, Other ")["names"] == ["example", "other"]


def test_helper_for_names_is_a_blank_runtime_value() -> None:
    helper = _package()["input_text"]["frigate_suppress_alert_names"]
    assert "initial" not in helper
    assert helper["max"] <= 255


# --- raccoon and pet alerts -------------------------------------------------


def _tracked_update(**overrides: Any) -> dict[str, Any]:
    payload = {
        "type": "classification",
        "id": "1700000000.1-abc",
        "camera": "under_deck",
        "model": "wildlife",
        "sub_label": "Raccoon",
        "score": 0.93,
    }
    payload.update(overrides)
    return payload


def test_raccoon_alert_requires_the_under_deck_camera_and_the_wildlife_model() -> None:
    auto = _automation("frigate_under_deck_raccoon_alert")
    assert auto["triggers"][0]["topic"] == "frigate/tracked_object_update"
    assert auto["triggers"][0]["payload"] == "classification"
    assert _conditions_pass(auto, _context(auto, _tracked_update(), names=""))
    for payload in (
        _tracked_update(camera="front_door"),
        _tracked_update(model="other"),
        _tracked_update(sub_label="opossum"),
    ):
        assert not _conditions_pass(auto, _context(auto, payload, names=""))
    message = auto["actions"][0]["data"]["message"]
    assert message == "Raccoon detected under deck."


def test_pet_alert_matches_the_existing_scrypted_alert_contract() -> None:
    frigate = _automation("frigate_dining_room_animal_detected_notify")
    camera_package = _load(ROOT / "packages" / "camera.yaml")
    scrypted = next(a for a in camera_package["automation"] if a["id"] == "living_room_camera_animal_detected_notify")

    assert frigate["actions"][0]["action"] == scrypted["actions"][0]["action"]
    assert frigate["actions"][0]["data"]["title"] == scrypted["actions"][0]["data"]["title"]
    assert frigate["actions"][0]["data"]["data"]["tag"] == scrypted["actions"][0]["data"]["data"]["tag"]
    assert frigate["actions"][1] == scrypted["actions"][1]  # same cooldown

    def fires(camera: str, label: str) -> bool:
        payload = {"type": "new", "after": {"camera": camera, "label": label, "id": "e1"}}
        return _conditions_pass(frigate, _context(frigate, payload, names=""))

    assert fires("dining_room", "cat") and fires("dining_room", "dog")
    assert not fires("dining_room", "person")
    assert not fires("front_door", "cat")


# --- public template and privacy -------------------------------------------


def test_config_template_is_valid_yaml_with_a_coral_and_face_recognition() -> None:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    assert config["detectors"]["coral"] == {"type": "edgetpu", "device": "usb"}
    assert config["face_recognition"]["enabled"] is True
    assert config["classification"]["custom"]["wildlife"]["object_config"]["classification_type"] == "sub_label"
    assert config["mqtt"]["topic_prefix"] == "frigate"


def test_config_template_cameras_match_the_names_the_package_listens_for() -> None:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    cameras = set(config["cameras"])
    assert {"front_door", "dining_room"} <= cameras
    package_text = PACKAGE.read_text(encoding="utf-8")
    assert "== 'front_door'" in package_text and "== 'dining_room'" in package_text
    # The under-deck camera does not exist yet: it is a commented stub the
    # raccoon alert already targets by name.
    assert "under_deck" not in cameras
    assert "# under_deck:" in CONFIG.read_text(encoding="utf-8")
    assert "== 'under_deck'" in package_text
    for name in cameras:
        assert f"{name}_sub" in config["go2rtc"]["streams"]


def test_only_the_front_door_is_expected_to_notify_about_people() -> None:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    # Indoor cameras detect people but must never produce person alerts.
    assert "== 'front_door'" in PACKAGE.read_text(encoding="utf-8")
    assert "person" in config["cameras"]["dining_room"]["objects"]["track"]


def test_tracked_frigate_files_contain_no_private_data() -> None:
    forbidden = (
        # Any IPv4 address except the loopback go2rtc restream address.
        re.compile(r"\b(?!127\.0\.0\.1\b)(?:\d{1,3}\.){3}\d{1,3}\b"),
        re.compile(r"notify\.mobile_app_"),
        re.compile(r"rtsp://(?!127\.0\.0\.1:8554/)(?!REPLACE_CAMERA_USER:REPLACE_CAMERA_PASSWORD@REPLACE_)"),
    )
    for path in (PACKAGE, CONFIG, DOC):
        text = path.read_text(encoding="utf-8")
        for pattern in forbidden:
            assert not pattern.search(text), (path.name, pattern.pattern)
    config_text = CONFIG.read_text(encoding="utf-8")
    assert re.search(r"password: REPLACE_", config_text)
    for key in ("host", "user"):
        assert re.search(rf"  {key}: REPLACE_", config_text)
