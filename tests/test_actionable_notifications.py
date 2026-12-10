"""Exercise alert decisions rather than treating every summary edit as an alert."""

from pathlib import Path
import re

import jinja2
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def _battery_automation(automation_id):
    config = yaml.safe_load((ROOT / "packages/batteries.yaml").read_text())
    return next(a for a in config["automation"] if a["id"] == automation_id)


def _state(summary, state="1"):
    return {"state": state, "attributes": {"summary": summary}}


@pytest.mark.parametrize("automation_id", ["notify_battery_dying_10", "notify_battery_dead"])
@pytest.mark.parametrize(
    "previous,current,expected",
    [
        (_state("" , "0"), _state("- sensor.a_battery: 9%"), True),
        (_state("- sensor.a_battery: 9%"), _state("- sensor.a_battery: 8%"), False),
        (_state("- sensor.a_battery: 8%"), _state("- sensor.a_battery: 9%"), False),
        (_state("- sensor.a_battery: 9%"), _state("- sensor.b_battery: 9%"), True),
        (_state("- sensor.a_battery: unavailable"), _state("- sensor.b_battery: unavailable"), True),
        (_state("- sensor.a_battery: 9%\n- sensor.b_battery: 8%"), _state("- sensor.a_battery: 9%"), False),
        (_state("- sensor.a_battery: 9%"), _state("", "0"), False),
        (_state("- sensor.a_battery: 9%"), _state("- sensor.b_battery: 8%\n- sensor.a_battery: 9%"), True),
        (_state("- sensor.a_battery: unavailable"), _state("- sensor.a_battery: unavailable"), False),
        (_state("- sensor.a_battery: 9%\n- sensor.b_battery: 8%"), _state("- sensor.b_battery: 8%\n- sensor.a_battery: 9%"), False),
        (None, _state("- sensor.a_battery: 9%"), False),
        (_state("", "unknown"), _state("- sensor.a_battery: 9%"), False),
        (_state("", "unavailable"), _state("- sensor.a_battery: 9%"), False),
        (_state("- sensor.a_battery: 9%"), _state("", "unavailable"), False),
    ],
)
def test_push_only_for_new_devices(previous, current, expected, automation_id):
    automation = _battery_automation(automation_id)
    conditions = automation["action"][0]["choose"][0]  # zero-count recovery
    assert conditions["sequence"][1]["data"]["message"] == "clear_notification"
    push = automation["action"][0]["default"][-1]["choose"][0]
    assert push["conditions"][0] == {"condition": "trigger", "id": "summary_change"}
    env = jinja2.Environment(undefined=jinja2.StrictUndefined)
    env.filters["regex_findall"] = lambda value, pattern: re.findall(pattern, value)
    result = env.from_string(push["conditions"][1]["value_template"]).render(
        trigger={"from_state": previous, "to_state": current}
    ).strip()
    assert result == str(expected)


def test_early_warning_retains_local_notice_and_mobile_clear_only():
    automation = _battery_automation("notify_battery_dying_20")
    actions = automation["action"][0]
    assert actions["default"][-1]["action"] == "persistent_notification.create"
    assert actions["default"][-1]["data"]["notification_id"] == "low-battery-20"
    assert all(a["action"] != "notify.all" for a in actions["default"])
    assert actions["choose"][0]["sequence"][-1]["data"]["message"] == "clear_notification"


def test_routine_reports_stay_local_and_high_water_still_pushes():
    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor("!secret", lambda loader, node: loader.construct_scalar(node))
    config = yaml.load((ROOT / "packages/utilities.yaml").read_text(), Loader=Loader)
    automations = {a["id"]: a for a in config["automation"]}
    for automation_id, notice_id in [
        ("notify_sump_runs", "sump-runtime-summary"),
        ("notify_weekly_energy_cost_summary", "weekly-energy-cost-summary"),
    ]:
        action = automations[automation_id]["action"][0]
        assert action["action"] == "persistent_notification.create"
        assert action["data"]["notification_id"] == notice_id
        assert "notify.all" not in str(automations[automation_id]["action"])
    for automation_id in ["notify_sump_pit_full", "notify_sump_pit_getting_full"]:
        assert automations[automation_id]["action"][0]["action"] == "notify.all"


def _load_package(name):
    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor("!secret", lambda loader, node: loader.construct_scalar(node))
    # Other HA tags (!include, ...) are irrelevant to notification routing.
    Loader.add_multi_constructor("!", lambda loader, suffix, node: None)
    return yaml.load((ROOT / "packages" / f"{name}.yaml").read_text(), Loader=Loader)


def _walk_actions(value):
    if isinstance(value, dict):
        if isinstance(value.get("action"), str):
            yield value
        for child in value.values():
            yield from _walk_actions(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_actions(child)


_SECURE_CONTROL_ACTIONS = {"NOTIFY_CLOSE_GARAGE", "NOTIFY_LOCK_FRONT_DOOR", "NOTIFY_SHUT_OFF_WATER"}


@pytest.mark.parametrize(
    "package,automation_id",
    [
        ("batteries", "notify_battery_dying_10"),
        ("batteries", "notify_battery_dead"),
        ("alerts", "water_leak_detected"),
        ("alerts", "motion_detected_on_trip"),
        ("alerts", "alarm_triggered_response"),
        ("car", "garage_door_reminder"),
        ("cleaning", "laundry_room_entry_reminder"),
        ("cleaning", "washer_reminder"),
        ("utilities", "notify_sump_pit_getting_full"),
        ("utilities", "notify_sump_pit_full"),
        ("weather", "alert_house_windows_open_pressure_dropping"),
        ("weather", "window_open_departure_rain_warning"),
        ("weather", "window_open_home_rain_warning"),
        ("water_softener", "notify_refill_salt"),
        ("water_softener", "water_softener_forecast_refill_reminder"),
        ("litter_robot", "litter_robot_replace_bag_reminder"),
        ("litter_robot", "litter_robot_add_litter_reminder"),
        ("smartcat", "smartcat_cat_needs_attention"),
        ("smartcat", "smartcat_new_cat_suspected"),
    ],
)
def test_attention_alerts_have_cross_platform_links_and_uri_buttons(package, automation_id):
    config = _load_package(package)
    automation = next(a for a in config["automation"] if a["id"] == automation_id)
    notifications = [
        a for a in _walk_actions(automation)
        if a["action"].startswith(("notify.", "mobile_notify_service"))
        and a.get("data", {}).get("message") != "clear_notification"
    ]
    # Wet alerts have task controls; the dry recovery branch does not need them.
    if automation_id == "water_leak_detected":
        notifications = notifications[:1]
    assert notifications
    for notification in notifications:
        data = notification["data"]["data"]
        assert data["url"] == data["clickAction"]
        assert data["url"].startswith("/")
        assert 1 <= len(data["actions"]) <= 3  # Android's action limit.
        for button in data["actions"]:
            assert button["title"]
            if button["action"] != "URI":
                # Only the shared safe-direction commands (close, lock, shut off).
                assert button["action"] in _SECURE_CONTROL_ACTIONS
                continue
            assert button["uri"].startswith("/?more-info-entity-id=")
            rendered = jinja2.Environment(undefined=jinja2.StrictUndefined).from_string(
                button["uri"]
            ).render(trigger={"from_state": {"entity_id": "binary_sensor.example_leak"}})
            assert re.fullmatch(r"/\?more-info-entity-id=[a-z_]+\.[a-z0-9_]+", rendered)
            assert "switch.basement_sump_pump" not in rendered  # No one-tap pump off.


@pytest.mark.parametrize(
    "pending_loads,entity_id",
    [("washer", "input_select.washer_state"), ("both", "input_select.washer_state"),
     ("dryer", "input_select.dryer_state")],
)
def test_laundry_tap_opens_the_machine_the_message_is_about(pending_loads, entity_id):
    automation = next(
        a for a in _load_package("cleaning")["automation"]
        if a["id"] == "laundry_room_entry_reminder"
    )
    push, = [a for a in _walk_actions(automation) if a["action"] == "notify.all"]
    env = jinja2.Environment(undefined=jinja2.StrictUndefined)
    for key in ["url", "clickAction"]:
        rendered = env.from_string(push["data"]["data"][key]).render(pending_loads=pending_loads)
        assert rendered == f"/?more-info-entity-id={entity_id}"


def test_leak_recovery_silently_replaces_the_same_sensor_alert():
    automation = next(
        a for a in _load_package("alerts")["automation"] if a["id"] == "water_leak_detected"
    )
    wet, dry = [a for a in _walk_actions(automation) if a["action"] == "notify.all"]
    assert wet["data"]["data"]["tag"] == dry["data"]["data"]["tag"]
    assert "trigger.from_state.entity_id" in wet["data"]["data"]["tag"]
    assert dry["data"]["data"]["push"] == {"interruption-level": "passive"}
    assert dry["data"]["data"]["alert_once"] is True
    assert "interruption-level" not in str(wet["data"]["data"])  # Wet still alerts.


@pytest.mark.parametrize(
    "automation_id,trigger",
    [
        ("window_open_departure_rain_warning", {"id": "leave_home"}),
        ("window_open_home_rain_warning", {"id": "rain_soon"}),
    ],
)
@pytest.mark.parametrize("open_windows", ["Office Window, Den Window", ""])
def test_rain_warnings_name_the_open_windows(automation_id, trigger, open_windows):
    automation = next(
        a for a in _load_package("weather")["automation"] if a["id"] == automation_id
    )
    push, = [
        a for a in _walk_actions(automation)
        if a.get("data", {}).get("title") == "Rain warning"
    ]
    env = jinja2.Environment(undefined=jinja2.StrictUndefined)
    message = " ".join(env.from_string(push["data"]["message"]).render(
        trigger=trigger,
        state_attr=lambda entity_id, attribute: open_windows,
        is_state=lambda entity_id, state: (entity_id, state) == ("binary_sensor.any_window_open", "on"),
    ).split())
    if open_windows:
        assert f"these windows {'before you go: ' if 'departure' in automation_id else 'are open: '}{open_windows}" in message
    else:
        assert "Close the windows" in message


def _blind_trigger(state, parent_id=None, user_id=None):
    return {
        "entity_id": "cover.owner_suite_north_blind",
        "from_state": {"state": "closed", "attributes": {"current_position": 0}},
        "to_state": {
            "state": state,
            "name": "North blind",
            "attributes": {"current_position": 80},
            "context": {"id": "ctx", "parent_id": parent_id, "user_id": user_id},
        },
    }


@pytest.mark.parametrize(
    "trigger,expected",
    [
        (_blind_trigger("open"), True),
        (_blind_trigger("opening"), True),
        (_blind_trigger("closed"), False),
        (_blind_trigger("open", parent_id="automation_ctx"), False),
        (_blind_trigger("open", user_id="owner"), False),
    ],
)
def test_blind_diagnostics_log_everything_and_flag_only_unattributed_opens(trigger, expected):
    automation, = _load_package("blind_forensics")["automation"]
    assert automation["trace"]["stored_traces"] == 50
    log, flag = automation["actions"]
    assert log["action"] == "logbook.log"
    assert "trigger.to_state.context.id" in log["data"]["message"]
    condition, = flag["if"]
    rendered = jinja2.Environment().from_string(condition["value_template"]).render(trigger=trigger)
    assert rendered.strip() == str(expected)
    notice, = flag["then"]
    assert notice["action"] == "persistent_notification.create"
    # One overwriting notice, never a growing pile and never a phone push.
    assert notice["data"]["notification_id"] == "blind_forensics_unattributed_open"
    assert "notify." not in str(automation["actions"])


def test_local_persistent_notices_do_not_receive_mobile_only_data():
    for name in ["alerts", "batteries", "blind_forensics", "utilities"]:
        for action in _walk_actions(_load_package(name)):
            if action["action"] == "persistent_notification.create":
                assert set(action["data"]) <= {"title", "message", "notification_id"}


# --- Every phone push opens something relevant (owner request, 2026-11-29) ---

# Non-phone targets: a TV overlay has no tap target or buttons.
_NON_PHONE_SERVICES = {"notify.lg_webos_tv_oled65c4aua_dusqljr"}
# Companion-app commands, not visible notifications.
_COMMAND_MESSAGES = {"clear_notification", "request_location_update", "remove_channel"}
# Decline buttons whose intended effect is "do nothing": the automation simply
# times out or carries on. They need no handler.
_DECLINE_ONLY_ACTIONS = {"IGNORE_GARAGE", "DISABLE_GUEST"}


def _all_packages():
    for path in sorted((ROOT / "packages").glob("*.yaml")):
        config = _load_package(path.stem)
        if isinstance(config, dict):
            yield path.stem, config


def _phone_pushes():
    for package, config in _all_packages():
        for section in ("automation", "script"):
            items = config.get(section) or []
            if isinstance(items, dict):
                items = [dict(body, id=key) for key, body in items.items()]
            for item in items:
                for action in _walk_actions(item):
                    service = action["action"]
                    if not service.startswith(("notify.", "mobile_notify_service")):
                        continue
                    if service in _NON_PHONE_SERVICES:
                        continue
                    data = action.get("data") or {}
                    if str(data.get("message", "")).strip() in _COMMAND_MESSAGES:
                        continue
                    yield f"{package}:{item.get('id') or item.get('alias')}", data


def _handled_notification_actions():
    handled = set()
    for _, config in _all_packages():
        for automation in config.get("automation") or []:
            for node in _walk_dicts(automation):
                if node.get("event_type") == "mobile_app_notification_action":
                    action = (node.get("event_data") or {}).get("action")
                    if action:
                        handled.add(action)
    return handled


def _walk_dicts(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_dicts(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_dicts(child)


class _ExampleEntity(str):
    """Any trigger attribute renders as an entity ID, e.g. trigger.from_state.entity_id."""

    def __new__(cls):
        return super().__new__(cls, "sensor.example")

    def __getattr__(self, name):
        return _ExampleEntity()


def _render_destination(url):
    """Render a destination template with every state unknown and every variable empty.

    Each branch of a conditional destination must still be a Home Assistant path.
    """
    env = jinja2.Environment(undefined=jinja2.ChainableUndefined)
    stubs = {
        "states": lambda *args, **kwargs: "unknown",
        "is_state": lambda *args, **kwargs: False,
        "state_attr": lambda *args, **kwargs: None,
        "device_id": lambda *args, **kwargs: None,
        "has_value": lambda *args, **kwargs: False,
        "trigger": _ExampleEntity(),
    }
    return env.from_string(str(url)).render(**stubs).strip()


def test_every_phone_push_has_a_cross_platform_destination():
    missing = []
    for source, data in _phone_pushes():
        extra = data.get("data")
        if not isinstance(extra, dict):
            missing.append(f"{source}: no data mapping")
            continue
        url, click = extra.get("url"), extra.get("clickAction")
        if not url or url != click:
            missing.append(f"{source}: url={url!r} clickAction={click!r}")
        else:
            rendered = _render_destination(url)
            if not rendered.startswith("/") or "://" in rendered:
                missing.append(f"{source}: destination {rendered!r} is not a Home Assistant page")
    assert not missing, "\n".join(missing)


def test_every_notification_button_opens_status_or_has_a_handler():
    handled = _handled_notification_actions() | _DECLINE_ONLY_ACTIONS
    # AppDaemon apps handle their own buttons (coffee_station: COFFEE_STOP/DISARM).
    problems = []
    for source, data in _phone_pushes():
        extra = data.get("data") if isinstance(data.get("data"), dict) else {}
        buttons = extra.get("actions") or []
        if len(buttons) > 3:
            problems.append(f"{source}: {len(buttons)} buttons (Android shows 3)")
        for button in buttons:
            if button["action"] == "URI":
                if not str(button.get("uri", "")).startswith("/"):
                    problems.append(f"{source}: URI button {button.get('title')!r} leaves Home Assistant")
            elif button["action"] not in handled:
                problems.append(f"{source}: button {button['action']} has no handler")
    assert not problems, "\n".join(problems)


def test_secure_control_buttons_only_move_devices_to_their_safe_state():
    automation, = _load_package("notification_actions")["automation"]
    calls = {a["action"]: a["target"]["entity_id"] for a in _walk_actions(automation)
             if "target" in a}
    assert calls == {
        "cover.close_cover": "cover.garage_door",
        "lock.lock": "lock.front_door_lock",
        "switch.turn_off": "switch.basement_water_shutoff",
    }
