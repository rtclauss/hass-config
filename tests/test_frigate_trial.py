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


def _person_event(
    *,
    kind: str = "new",
    camera: str = "front_door",
    label: str = "person",
    sub_label: Any = None,
    event_id: str = "1700000000.1-abc",
) -> dict[str, Any]:
    after = {"id": event_id, "camera": camera, "label": label, "sub_label": sub_label}
    return {"type": kind, "before": dict(after), "after": after}


# --- camera_stack_switch ----------------------------------------------------


def _switch() -> dict[str, Any]:
    return _package()["script"]["camera_stack_switch"]


def _walk(step: dict[str, Any]):
    yield step
    for key in ("then", "else", "sequence"):
        for child in step.get(key, []) or []:
            yield from _walk(child)
    for option in step.get("choose", []) or []:
        for child in option.get("sequence", []) or []:
            yield from _walk(child)


def _run_switch(stack: str, scrypted: str, frigate: str, stop_confirms: bool = True) -> list[str]:
    """Walk the swap script the way Home Assistant would, for one starting state.

    Returns the actions taken; a `stop` with error ends the run as "ERROR".
    """
    script = _switch()
    states = {script["variables"]["scrypted_running"]: scrypted, script["variables"]["frigate_running"]: frigate}
    apps = {script["variables"]["scrypted_app"]: script["variables"]["scrypted_running"],
            script["variables"]["frigate_app"]: script["variables"]["frigate_running"]}
    ctx: dict[str, Any] = dict(script["variables"], stack=stack, is_state=lambda e, v: states.get(e) == v)
    log: list[str] = []

    class Stop(Exception):
        pass

    def run(steps: list[dict[str, Any]]) -> None:
        for step in steps:
            if "if" in step:
                if all(_render(c["value_template"], ctx) is True for c in step["if"]):
                    run(step["then"])
            elif "choose" in step:
                for option in step["choose"]:
                    if all(_render(c["value_template"], ctx) is True for c in option["conditions"]):
                        run(option["sequence"])
                        break
            elif "stop" in step:
                log.append("ERROR")
                raise Stop
            elif "wait_template" in step:
                ctx["wait"] = {"completed": _render(step["wait_template"], ctx) is True}
            elif "delay" in step:
                log.append("delay")
            elif step.get("action") in ("hassio.app_stop", "hassio.app_start"):
                app = _render(step["data"]["app"], ctx)
                verb = step["action"].split("_")[-1]
                log.append(f"{verb} {app}")
                if verb == "start" or stop_confirms:
                    states[apps[app]] = "on" if verb == "start" else "off"

    try:
        run(script["sequence"])
    except Stop:
        pass
    return log


def test_swap_to_frigate_stops_scrypted_waits_then_starts_frigate() -> None:
    assert _run_switch("frigate", scrypted="on", frigate="off") == [
        "stop 09e60fb6_scrypted",
        "delay",
        "start ccab4aaf_frigate-fa",
    ]
    assert _run_switch("scrypted", scrypted="off", frigate="on") == [
        "stop ccab4aaf_frigate-fa",
        "delay",
        "start 09e60fb6_scrypted",
    ]


def test_swap_fails_closed_when_a_stop_is_not_confirmed() -> None:
    # The stop is sent but the running sensor never reports off: nothing starts.
    assert _run_switch("frigate", scrypted="on", frigate="off", stop_confirms=False) == [
        "stop 09e60fb6_scrypted",
        "ERROR",
    ]
    # An unavailable sensor is never treated as stopped.
    assert _run_switch("frigate", scrypted="unavailable", frigate="off", stop_confirms=False)[-1] == "ERROR"


def test_swap_skips_apps_already_in_the_wanted_state() -> None:
    assert _run_switch("frigate", scrypted="off", frigate="on") == []
    assert _run_switch("none", scrypted="on", frigate="on") == [
        "stop 09e60fb6_scrypted",
        "stop ccab4aaf_frigate-fa",
    ]


def test_swap_never_ignores_supervisor_errors() -> None:
    for step in _walk({"sequence": _switch()["sequence"]}):
        if str(step.get("action", "")).startswith("hassio."):
            assert "continue_on_error" not in step, step
    assert _switch()["variables"]["coral_release_seconds"] >= 10
    assert _switch()["mode"] == "single"
    assert _switch()["fields"]["stack"]["selector"]["select"]["options"] == ["scrypted", "frigate", "none"]


# --- front door person alert ------------------------------------------------


def test_person_alert_uses_events_that_frigate_publishes_with_recording_off() -> None:
    # Frigate 0.18 publishes no review messages for a camera with recording off.
    text = PACKAGE.read_text(encoding="utf-8")
    assert "frigate/reviews" not in text
    trigger = _automation("frigate_front_door_person_alert_unless_known")["triggers"][0]
    assert trigger["topic"] == "frigate/events"
    assert trigger["payload"] == "new"


def test_person_alert_fires_for_a_new_front_door_person() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    assert _conditions_pass(auto, _context(auto, _person_event(), names=""))


def test_person_alert_ignores_other_cameras_and_non_people() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    for payload in (_person_event(camera="dining_room"), _person_event(label="car")):
        assert not _conditions_pass(auto, _context(auto, payload, names=""))


def test_person_alert_is_skipped_when_a_listed_name_is_already_attached() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    for sub_label in (["Example", 0.91], "Example"):
        known = _person_event(sub_label=sub_label)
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
    assert [t["topic"] for t in wait["wait_for_trigger"]] == ["frigate/events", "frigate/tracked_object_update"]
    assert "known_seen or as_timestamp(now()) >= deadline" in loop["until"][0]["value_template"]

    gate = notify_step["if"][0]["value_template"]
    assert _render(gate, {"known_seen": False}) is True
    assert _render(gate, {"known_seen": True}) is False


def test_wait_triggers_do_not_rely_on_script_variables() -> None:
    # Home Assistant renders an MQTT trigger's value_template with the message
    # payload only, so a filter there cannot see event_id or names.
    for trigger in _wait_loop(_automation("frigate_front_door_person_alert_unless_known"))["sequence"][0][
        "wait_for_trigger"
    ]:
        assert "value_template" not in trigger
        assert "payload" not in trigger


def test_wait_loop_flags_only_the_same_object_with_a_listed_name() -> None:
    template = _wait_loop(_automation("frigate_front_door_person_alert_unless_known"))["sequence"][1][
        "variables"
    ]["known_seen"]

    def seen(payload: Any) -> Any:
        trigger = None if payload is None else {"payload_json": payload}
        return _render(
            template,
            {"wait": {"trigger": trigger}, "event_id": "e1", "names": ["example"], "known_seen": False},
        )

    def event(obj_id: str, sub_label: Any) -> dict[str, Any]:
        return {"type": "update", "after": {"id": obj_id, "sub_label": sub_label}}

    assert seen(event("e1", ["Example", 0.9])) is True
    assert seen(event("e1", "Example")) is True
    assert seen({"type": "face", "id": "e1", "name": "Example", "score": 0.9}) is True
    assert seen(event("e1", None)) is False
    assert seen(event("e2", ["Example", 0.9])) is False
    assert seen({"type": "face", "id": "e2", "name": "Example"}) is False
    assert seen({"type": "classification", "id": "e1", "sub_label": "raccoon"}) is False
    assert seen(None) is False  # the wait timed out


def test_unset_helper_states_mean_no_names() -> None:
    auto = _automation("frigate_front_door_person_alert_unless_known")
    for raw in ("unknown", "unavailable", "", " , "):
        assert _context(auto, _person_event(), names=raw)["names"] == []
    assert _context(auto, _person_event(), names="Example, Other ")["names"] == ["example", "other"]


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
