from __future__ import annotations

import importlib.util
import json
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest


ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "appdaemon" / "apps" / "rtlsdr_watchdog.py"
APPS_YAML_PATH = ROOT / "appdaemon" / "apps" / "apps.yaml"
APPS_TEMPLATE_PATH = ROOT / "private_templates" / "appdaemon_apps.yaml.tmpl"
GITIGNORE_PATH = ROOT / ".gitignore"
SYNC_SCRIPT_PATH = ROOT / "scripts" / "appdaemon_sync.py"


def _load_module(monkeypatch):
    hassapi = types.ModuleType("hassapi")

    class Hass:
        pass

    hassapi.Hass = Hass
    monkeypatch.setitem(sys.modules, "hassapi", hassapi)

    spec = importlib.util.spec_from_file_location("rtlsdr_watchdog_test_module", APP_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_app(monkeypatch, tmp_path, args=None, now=None):
    module = _load_module(monkeypatch)
    monkeypatch.setattr(module, "STATE_FILE", str(tmp_path / "state.json"))

    app = module.RtlSdrWatchdog.__new__(module.RtlSdrWatchdog)
    app.args = {"notify_service": "notify/example_primary", **(args or {})}
    app.log = Mock()
    app.call_service = Mock()
    app.run_in = Mock(side_effect=lambda *a, **k: object())
    app.run_every = Mock()
    app.listen_event = Mock()
    app.cancel_timer = Mock()
    app.get_state = Mock(return_value=None)

    fixed_now = now or datetime(2026, 9, 24, 12, 0, tzinfo=timezone.utc)
    app._now = Mock(return_value=fixed_now)

    module.RtlSdrWatchdog.initialize(app)
    return module, app


def test_missing_private_notify_service_disables_watchdog(monkeypatch, tmp_path):
    _, app = _make_app(monkeypatch, tmp_path, args={"notify_service": None})

    app.run_every.assert_not_called()
    app.listen_event.assert_not_called()
    assert any(
        call.kwargs.get("level") == "ERROR" and "disabled" in call.args[0]
        for call in app.log.call_args_list
    )


def test_watchdog_notification_destinations_are_private_secrets():
    apps = APPS_TEMPLATE_PATH.read_text()
    block = apps.split("rtlsdr_watchdog:", 1)[1].split("\n\n", 1)[0]
    examples = json.loads((ROOT / "examples/private_values.example.json").read_text())

    for field, key in (
        ("notify_service", "appdaemon_notify_target_slash_01"),
        ("secondary_notify_service", "appdaemon_notify_target_slash_02"),
    ):
        assert f"{field}: @@PRIVATE:{key}@@" in block
        assert key in examples
    assert "mobile_app_" not in block
    assert "mobile_app_" not in APP_PATH.read_text()


def _set_now(app, when):
    app._now = Mock(return_value=when)


REAL_LOG_SAMPLE = """\
[2026-09-24 09:37:55,057] INFO: rtlamr is ready
[2026-09-24 09:38:00,059] WARNING: rtlamr process died (exit code: 1), attempting restart
[2026-09-24 09:38:00,059] WARNING: rtlamr last output before exit:
  time=2026-09-24T09:37:55.057-05:00 level=INFO msg="CenterFreq: 912600155"
  time=2026-09-24T09:38:00.058-05:00 level=ERROR msg=receiver error="read tcp 127.0.0.1:58338->127.0.0.1:1234: i/o timeout"
[2026-09-24 09:38:00,059] INFO: Starting rtlamr: /usr/bin/stdbuf -oL /usr/bin/rtlamr
"""


# -- log matching -------------------------------------------------------------


def test_usb_fault_pattern_matches_case_insensitively(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    usb, generic = app._match_logs("ERROR: USB_CLAIM_INTERFACE ERROR on device 0")
    assert usb
    assert not generic


def test_ansi_codes_stripped_before_matching(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    text = "\x1b[31mNo supported devices found\x1b[0m"
    usb, _ = app._match_logs(text)
    assert usb


def test_generic_pattern_alone_never_counts_as_usb(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    usb, generic = app._match_logs("Traceback (most recent call last):\nErrno 111 Connection refused")
    assert not usb
    assert generic


def test_death_loop_below_threshold_is_no_hit(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"death_loop_min_count": 5})
    text = "\n".join(["rtlamr process died (exit code: 1), attempting restart"] * 4)
    usb, generic = app._match_logs(text)
    assert not usb
    assert not generic


def test_death_loop_at_threshold_is_usb_hit(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"death_loop_min_count": 5})
    text = "\n".join(["rtlamr process died (exit code: 1), attempting restart"] * 5)
    usb, _ = app._match_logs(text)
    assert usb


def test_real_sample_log_below_threshold_produces_no_hit(monkeypatch, tmp_path):
    # One occurrence, as in the real-world sample - should not trigger on its own.
    module, app = _make_app(monkeypatch, tmp_path, args={"death_loop_min_count": 5})
    usb, generic = app._match_logs(REAL_LOG_SAMPLE)
    assert not usb
    assert not generic


def test_clean_log_has_no_hits(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    usb, generic = app._match_logs("[INFO] rtlamr is ready\n[INFO] publishing reading")
    assert not usb
    assert not generic


# -- freshness / staleness -----------------------------------------------------


def test_newest_of_three_timestamps_wins(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    # Mirrors the live shape: last_seen *state* is stale-looking, but
    # last_updated on both entities is recent.
    values = {
        (app.reading_entity, "last_updated"): "2026-09-24T11:55:00+00:00",
        (app.last_seen_entity, "last_updated"): "2026-09-24T11:50:00+00:00",
        (app.last_seen_entity, None): "2026-09-22T20:15:36+00:00",
    }

    def fake_get_state(entity, attribute=None):
        return values.get((entity, attribute))

    app.get_state = Mock(side_effect=fake_get_state)
    last = app._last_reading_at()
    assert last == datetime(2026, 9, 24, 11, 55, tzinfo=timezone.utc)


def test_unparseable_values_are_skipped(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.get_state = Mock(return_value="unavailable")
    assert app._last_reading_at() is None


def test_stale_boundary(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"stale_after_minutes": 60})
    now = datetime(2026, 9, 24, 12, 0, tzinfo=timezone.utc)

    assert app._is_stale(now, now - timedelta(minutes=59)) is False
    assert app._is_stale(now, now - timedelta(minutes=60)) is True


def test_is_stale_none_when_no_reading(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    assert app._is_stale(datetime(2026, 9, 24, 12, 0, tzinfo=timezone.utc), None) is None


# -- log evidence time-correlation (Codex P1: stale evidence from an earlier,
# already-recovered outage must not satisfy a later, unrelated stale period) --


def test_evidence_before_since_cutoff_is_ignored(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    old_incident = (
        "[2026-09-20 08:00:00,000] ERROR: No supported devices found\n"
    )
    since = datetime(2026, 9, 24, 0, 0, tzinfo=timezone.utc)
    usb, generic = app._match_logs(old_incident, since=since)
    assert not usb
    assert not generic


def test_evidence_after_since_cutoff_still_matches(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    text = "[2026-09-24 12:05:00,000] ERROR: No supported devices found\n"
    since = datetime(2026, 9, 24, 12, 0, tzinfo=module.ADDON_LOG_LOCAL_TZ)
    usb, _ = app._match_logs(text, since=since)
    assert usb


def test_untimestamped_continuation_lines_inherit_prior_timestamp(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    text = (
        "[2026-09-24 12:05:00,000] WARNING: rtlamr last output before exit:\n"
        "  No supported devices found\n"
    )
    since = datetime(2026, 9, 24, 12, 0, tzinfo=module.ADDON_LOG_LOCAL_TZ)
    usb, _ = app._match_logs(text, since=since)
    assert usb, "continuation line should inherit the preceding line's timestamp"


def test_logfmt_timestamp_with_offset_is_time_correlated(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    text = 'time=2026-09-24T09:38:00.058-05:00 level=ERROR msg="No supported devices found"\n'
    # -05:00 offset means this line is at 14:38 UTC.
    still_before = datetime(2026, 9, 24, 14, 0, tzinfo=timezone.utc)
    already_after = datetime(2026, 9, 24, 15, 0, tzinfo=timezone.utc)
    usb_before, _ = app._match_logs(text, since=still_before)
    usb_after, _ = app._match_logs(text, since=already_after)
    assert usb_before
    assert not usb_after


def test_check_passes_last_reading_at_as_since_to_match_logs(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"confirm_cycles": 1})
    last_reading = app._now() - timedelta(hours=2)
    app._last_reading_at = Mock(return_value=last_reading)
    app._is_stale = Mock(return_value=True)
    app._fetch_logs = Mock(return_value="No supported devices found")
    app._match_logs = Mock(return_value=([], []))
    app._escalate = Mock()
    app.started_at = app._now() - app.startup_grace - timedelta(minutes=1)
    app.state["last_restart_ts"] = None

    app.check({})

    app._match_logs.assert_called_once_with("No supported devices found", since=last_reading)


# -- decision logic: AND gate + debounce ---------------------------------------


def _prep_for_check(app, *, stale, logs):
    app._is_stale = Mock(return_value=stale)
    app._fetch_logs = Mock(return_value=logs)
    app._escalate = Mock()
    # Clear the startup-grace / settle windows so check() actually evaluates.
    app.started_at = app._now() - app.startup_grace - timedelta(minutes=1)
    app.state["last_restart_ts"] = None


def test_stale_with_no_log_hit_never_escalates(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    _prep_for_check(app, stale=True, logs="[INFO] rtlamr is ready")
    app.check({})
    app._escalate.assert_not_called()
    assert app.unhealthy_cycles == 0


def test_fresh_with_log_hit_never_escalates(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    _prep_for_check(app, stale=False, logs="No supported devices found")
    app.check({})
    app._escalate.assert_not_called()


def test_single_unhealthy_cycle_does_not_escalate(monkeypatch, tmp_path, args=None):
    module, app = _make_app(monkeypatch, tmp_path, args={"confirm_cycles": 2})
    _prep_for_check(app, stale=True, logs="No supported devices found")
    app.check({})
    app._escalate.assert_not_called()
    assert app.unhealthy_cycles == 1


def test_two_consecutive_unhealthy_cycles_escalates(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"confirm_cycles": 2})
    _prep_for_check(app, stale=True, logs="No supported devices found")
    app.check({})
    app.check({})
    app._escalate.assert_called_once()
    args, kwargs = app._escalate.call_args
    assert kwargs["usb_fault"] is True


def test_clean_cycle_between_hits_resets_counter(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"confirm_cycles": 2})
    _prep_for_check(app, stale=True, logs="No supported devices found")
    app.check({})
    assert app.unhealthy_cycles == 1

    _prep_for_check(app, stale=True, logs="[INFO] rtlamr is ready")
    app.check({})
    assert app.unhealthy_cycles == 0

    _prep_for_check(app, stale=True, logs="No supported devices found")
    app.check({})
    assert app.unhealthy_cycles == 1
    app._escalate.assert_not_called()


def test_unreadable_logs_never_escalate(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"confirm_cycles": 1})
    _prep_for_check(app, stale=True, logs=None)
    app.check({})
    app._escalate.assert_not_called()
    assert app.unhealthy_cycles == 0


def test_missing_sensor_never_escalates(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"confirm_cycles": 1})
    _prep_for_check(app, stale=None, logs="No supported devices found")
    app.check({})
    app._escalate.assert_not_called()


def test_startup_grace_window_suppresses_evaluation(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"startup_grace_minutes": 20})
    app._is_stale = Mock(return_value=True)
    app._fetch_logs = Mock(return_value="No supported devices found")
    app._escalate = Mock()
    app.started_at = app._now()  # just initialized

    app.check({})
    app._is_stale.assert_not_called()
    app._escalate.assert_not_called()


def test_settle_window_after_restart_suppresses_evaluation(monkeypatch, tmp_path):
    module, app = _make_app(
        monkeypatch, tmp_path, args={"restart_settle_minutes": 25, "startup_grace_minutes": 0}
    )
    app.started_at = app._now() - timedelta(hours=1)
    app.state["last_restart_ts"] = app._now().isoformat()
    app._is_stale = Mock(return_value=True)

    app.check({})
    app._is_stale.assert_not_called()


# -- escalation ladder ---------------------------------------------------------


def test_restart_stage_notifies_then_schedules(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"max_restart_attempts": 3})
    app._escalate(usb_fault=True, evidence=["No supported devices found"])

    app.call_service.assert_called_once()  # only the notify; restart itself is deferred
    # The attempt is not counted until _do_restart actually dispatches the
    # service call (Codex P1: a lost/failed dispatch must not silently
    # consume one of max_restart_attempts).
    assert app.state["restart_attempts"] == 0
    app.run_in.assert_called_once()
    callback = app.run_in.call_args[0][0]
    assert callback == app._do_restart


def _confirm_still_unhealthy(app):
    """Make _do_restart's/_do_proxmox_shutdown's revalidation pass."""
    app._is_stale = Mock(return_value=True)
    app._match_logs = Mock(return_value=(["No supported devices found"], []))


def test_do_restart_calls_addon_restart_service(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    _confirm_still_unhealthy(app)
    app._do_restart({})
    app.call_service.assert_called_once_with("hassio/addon_restart", addon=app.addon_slug)
    assert app.state["restart_attempts"] == 1
    assert app.state["last_restart_ts"] is not None


def test_dry_run_do_restart_never_calls_service(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": True})
    _confirm_still_unhealthy(app)
    app._do_restart({})
    app.call_service.assert_not_called()
    # Dry-run still advances the in-memory ladder for observability.
    assert app.state["restart_attempts"] == 1


def test_failed_dispatch_does_not_consume_restart_attempt(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    _confirm_still_unhealthy(app)
    app.call_service = Mock(side_effect=Exception("supervisor unreachable"))

    app._do_restart({})

    assert app.state["restart_attempts"] == 0
    assert app.state["last_restart_ts"] is None


# -- restart must revalidate immediately before dispatch (Codex P2) -------------


def test_restart_aborted_if_recovered_before_dispatch(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app._is_stale = Mock(return_value=False)  # genuine reading arrived during the delay

    app._do_restart({})

    restart_calls = [c for c in app.call_service.call_args_list if c.args and c.args[0] == "hassio/addon_restart"]
    assert not restart_calls
    assert app.state["restart_attempts"] == 0


def test_restart_aborted_if_recovery_uncertain_before_dispatch(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app._is_stale = Mock(return_value=None)

    app._do_restart({})

    restart_calls = [c for c in app.call_service.call_args_list if c.args and c.args[0] == "hassio/addon_restart"]
    assert not restart_calls
    assert app.state["restart_attempts"] == 0


def test_restart_aborted_if_log_evidence_no_longer_matches(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app._is_stale = Mock(return_value=True)  # still stale...
    app._match_logs = Mock(return_value=([], []))  # ...but no evidence remains

    app._do_restart({})

    restart_calls = [c for c in app.call_service.call_args_list if c.args and c.args[0] == "hassio/addon_restart"]
    assert not restart_calls
    assert app.state["restart_attempts"] == 0


def test_restart_proceeds_when_still_confirmed_at_dispatch(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    _confirm_still_unhealthy(app)

    app._do_restart({})

    app.call_service.assert_called_once_with("hassio/addon_restart", addon=app.addon_slug)
    assert app.state["restart_attempts"] == 1


def test_lost_callback_never_consumes_restart_attempt(monkeypatch, tmp_path):
    # Simulates an AppDaemon reload losing the scheduled run_in callback
    # during pre_action_delay: _restart_stage ran, but _do_restart never did.
    module, app = _make_app(monkeypatch, tmp_path, args={"max_restart_attempts": 3})
    app._restart_stage(["No supported devices found"])
    assert app.state["restart_attempts"] == 0


def test_ladder_reaches_shutdown_after_attempts_exhausted(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"max_restart_attempts": 3})
    app.state["restart_attempts"] = 3
    app._shutdown_stage = Mock()

    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    app._shutdown_stage.assert_called_once_with(True, ["No supported devices found"])


def test_generic_only_errors_never_reach_shutdown(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"max_restart_attempts": 3})
    app.state["restart_attempts"] = 3

    app._escalate(usb_fault=False, evidence=["Errno 111"])
    app.run_in.assert_not_called()
    app.call_service.assert_called_once()  # notify only


def test_shutdown_blocked_by_cooldown(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"min_shutdown_interval_hours": 24})
    app.state["restart_attempts"] = 3
    app.state["last_shutdown_ts"] = (app._now() - timedelta(hours=1)).isoformat()

    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    app.run_in.assert_not_called()


def test_shutdown_blocked_while_pending_verification_even_after_cooldown(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"min_shutdown_interval_hours": 24})
    app.state["restart_attempts"] = 3
    app.state["last_shutdown_ts"] = (app._now() - timedelta(days=2)).isoformat()
    app.state["shutdown_pending_verification"] = True

    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    app.run_in.assert_not_called()


def test_shutdown_stage_does_not_mark_state_before_dispatch(monkeypatch, tmp_path):
    # Codex P2: state must not claim a shutdown happened until it actually
    # has - _shutdown_stage only notifies and schedules; _do_proxmox_shutdown
    # marks state, and only after a real (or dry-run-simulated) dispatch.
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3

    app._escalate(usb_fault=True, evidence=["No supported devices found"])

    assert app.state["shutdown_pending_verification"] is False
    assert app.state["last_shutdown_ts"] is None
    app.run_in.assert_called_once()
    assert app.run_in.call_args[0][0] == app._do_proxmox_shutdown


def test_lost_shutdown_callback_never_marks_state(monkeypatch, tmp_path):
    # Simulates an AppDaemon reload losing the scheduled run_in callback
    # during shutdown_notice_seconds: _shutdown_stage ran, but
    # _do_proxmox_shutdown never did.
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3

    app._shutdown_stage(usb_fault=True, evidence=["No supported devices found"])

    assert app.state["shutdown_pending_verification"] is False
    assert app.state["last_shutdown_ts"] is None


def test_failed_shutdown_dispatch_does_not_mark_state(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app.call_service = Mock(side_effect=Exception("proxmox unreachable"))
    app._is_stale = Mock(return_value=True)

    app._do_proxmox_shutdown({})

    assert app.state["shutdown_pending_verification"] is False
    assert app.state["last_shutdown_ts"] is None


def test_shutdown_dispatch_failure_to_persist_is_logged_critically(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app._save_state = Mock(return_value=False)
    app._is_stale = Mock(return_value=True)

    app._do_proxmox_shutdown({})

    # The action already happened - state is still set optimistically in
    # memory (best effort), but the failure is escalated loudly since there
    # is no "abort" option left at this point.
    assert app.state["shutdown_pending_verification"] is True
    levels = [c.kwargs.get("level") for c in app.log.call_args_list]
    assert "ERROR" in levels
    titles = [c.kwargs.get("title", "") for c in app.call_service.call_args_list]
    assert any("not saved" in t.lower() for t in titles)


def test_shutdown_notifies_both_services(monkeypatch, tmp_path):
    module, app = _make_app(
        monkeypatch,
        tmp_path,
        args={"secondary_notify_service": "notify/example_secondary"},
    )
    app.state["restart_attempts"] = 3

    app._escalate(usb_fault=True, evidence=["No supported devices found"])

    services_called = [c.args[0] for c in app.call_service.call_args_list]
    assert "notify/example_primary" in services_called
    assert "notify/example_secondary" in services_called


def test_do_proxmox_shutdown_calls_rest_command_and_marks_state(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app._is_stale = Mock(return_value=True)
    app._do_proxmox_shutdown({})
    app.call_service.assert_called_once_with("rest_command/proxmox_shutdown")
    assert app.state["shutdown_pending_verification"] is True
    assert app.state["last_shutdown_ts"] is not None


def test_dry_run_proxmox_shutdown_never_calls_service(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": True})
    app._is_stale = Mock(return_value=True)
    app._do_proxmox_shutdown({})
    app.call_service.assert_not_called()
    # Dry-run still advances the in-memory ladder for observability.
    assert app.state["shutdown_pending_verification"] is True


# -- shutdown must revalidate immediately before dispatch (Codex P1) ------------


def test_shutdown_aborted_if_recovered_before_dispatch(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app._is_stale = Mock(return_value=False)  # genuine reading arrived in the notice window

    app._do_proxmox_shutdown({})

    rest_calls = [c for c in app.call_service.call_args_list if c.args and c.args[0] == "rest_command/proxmox_shutdown"]
    assert not rest_calls
    assert app.state["shutdown_pending_verification"] is False
    assert app.state["last_shutdown_ts"] is None


def test_shutdown_aborted_if_recovery_uncertain_before_dispatch(monkeypatch, tmp_path):
    # "Can't tell" (e.g. sensor briefly unreadable) must never be treated as
    # license to proceed with a destructive action either.
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app._is_stale = Mock(return_value=None)

    app._do_proxmox_shutdown({})

    rest_calls = [c for c in app.call_service.call_args_list if c.args and c.args[0] == "rest_command/proxmox_shutdown"]
    assert not rest_calls
    assert app.state["shutdown_pending_verification"] is False


def test_shutdown_proceeds_when_still_stale_at_dispatch(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app._is_stale = Mock(return_value=True)

    app._do_proxmox_shutdown({})

    app.call_service.assert_called_once_with("rest_command/proxmox_shutdown")
    assert app.state["shutdown_pending_verification"] is True


def test_recovery_resets_restart_and_shutdown_state(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 2
    app.state["shutdown_pending_verification"] = True
    app.state["last_shutdown_ts"] = (app._now() - timedelta(hours=1)).isoformat()
    app._verify_recovery = Mock(return_value=True)
    _prep_for_check(app, stale=False, logs=None)

    app.check({})

    assert app.state["restart_attempts"] == 0
    assert app.state["shutdown_pending_verification"] is False


def test_recovery_without_verified_shutdown_still_clears_restart_only_state(monkeypatch, tmp_path):
    # No shutdown ever happened (restart_attempts only) - _verify_recovery's
    # stricter check must not block ordinary restart-state recovery.
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 2
    app.state["shutdown_pending_verification"] = False
    _prep_for_check(app, stale=False, logs=None)

    app.check({})

    assert app.state["restart_attempts"] == 0


# -- shutdown recovery must verify an actual meter reading (Codex P1) -----------


def test_verify_recovery_false_when_no_shutdown_on_record(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    assert app._verify_recovery(None) is False


def test_verify_recovery_false_when_meter_value_unchanged(monkeypatch, tmp_path):
    # Simulates MQTT retained-state replay: last_seen's own state value is
    # still the OLD (pre-shutdown) reading, even though metadata may look
    # fresh elsewhere - _verify_recovery only looks at the state value.
    module, app = _make_app(monkeypatch, tmp_path)
    shutdown_ts = app._now() - timedelta(hours=1)
    old_reading = shutdown_ts - timedelta(hours=2)
    app.get_state = Mock(return_value=old_reading.isoformat())
    assert app._verify_recovery(shutdown_ts) is False


def test_verify_recovery_true_when_meter_value_advances_past_shutdown(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    shutdown_ts = app._now() - timedelta(hours=1)
    new_reading = app._now()
    app.get_state = Mock(return_value=new_reading.isoformat())
    assert app._verify_recovery(shutdown_ts) is True


def test_check_does_not_clear_pending_verification_on_mqtt_replay(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3
    app.state["shutdown_pending_verification"] = True
    shutdown_ts = app._now() - timedelta(hours=1)
    app.state["last_shutdown_ts"] = shutdown_ts.isoformat()
    # last_updated looks fresh (stale=False from _prep_for_check), but the
    # meter's own reported reading is still from before the shutdown.
    app._verify_recovery = Mock(return_value=False)
    _prep_for_check(app, stale=False, logs=None)

    app.check({})

    assert app.state["shutdown_pending_verification"] is True
    assert app.state["restart_attempts"] == 3


# -- persistence ----------------------------------------------------------------


def test_state_persists_across_reinitialization(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app.state["restart_attempts"] = 2
    assert app._save_state() is True

    module2, app2 = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    assert app2.state["restart_attempts"] == 2


def test_corrupt_state_file_falls_back_to_defaults(monkeypatch, tmp_path):
    state_path = tmp_path / "state.json"
    state_path.write_text("{not valid json")
    module, app = _make_app(monkeypatch, tmp_path)
    assert app.state["restart_attempts"] == 0
    assert app.state["shutdown_pending_verification"] is False


def test_state_write_failure_is_logged_not_raised(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    monkeypatch.setattr(module, "STATE_FILE", str(tmp_path / "missing_dir" / "state.json"))
    app.log.reset_mock()
    assert app._save_state() is False  # must not raise
    messages = [c.args[0] for c in app.log.call_args_list]
    assert any("could not write" in m for m in messages)


# -- state writes must be atomic (Codex P1) --------------------------------------


def test_successful_save_leaves_no_tmp_file_behind(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app.state["restart_attempts"] = 1
    assert app._save_state() is True
    assert not (tmp_path / "state.json.tmp").exists()
    assert (tmp_path / "state.json").exists()


def test_existing_state_file_untouched_when_write_fails(monkeypatch, tmp_path):
    # The core atomicity guarantee: a write that fails partway (simulated by
    # making json.dump raise) must never leave the real state file
    # truncated or corrupted - os.replace only swaps in a fully-written file.
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    app.state["restart_attempts"] = 1
    assert app._save_state() is True
    original_bytes = (tmp_path / "state.json").read_bytes()

    app.state["restart_attempts"] = 99
    monkeypatch.setattr(module.json, "dump", Mock(side_effect=OSError("disk full")))
    assert app._save_state() is False

    assert (tmp_path / "state.json").read_bytes() == original_bytes
    assert not (tmp_path / "state.json.tmp").exists()


# -- dry-run must never seed live escalation state (Codex P1) -------------------


def test_dry_run_save_state_does_not_write_file(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": True})
    app.state["restart_attempts"] = 3
    app.state["shutdown_pending_verification"] = True
    assert app._save_state() is True  # in-memory ladder still "succeeds"

    assert not (tmp_path / "state.json").exists()


def test_flipping_dry_run_off_after_dry_run_session_starts_clean(monkeypatch, tmp_path):
    # Simulate a dry-run session that walked the ladder all the way to a
    # simulated shutdown (all in memory, never persisted)...
    module, app = _make_app(monkeypatch, tmp_path, args={"dry_run": True})
    app.state["restart_attempts"] = 3
    app.state["shutdown_pending_verification"] = True
    app._save_state()

    # ...then the operator flips dry_run: false, which reloads the app
    # (fresh initialize() call) and must start from a clean slate, not the
    # simulated ladder position.
    module2, app2 = _make_app(monkeypatch, tmp_path, args={"dry_run": False})
    assert app2.state["restart_attempts"] == 0
    assert app2.state["shutdown_pending_verification"] is False


# -- ha_token fallback must also switch the log endpoint (Codex P2) -------------


def test_default_logs_url_uses_supervisor_proxy_without_ha_token(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    assert app.logs_url == "http://supervisor/core/api/hassio/addons/{}/logs".format(
        app.addon_slug
    )


def test_ha_token_switches_default_logs_url_to_core_rest_api(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"ha_token": "sometoken"})
    assert app.logs_url == "http://homeassistant:8123/api/hassio/addons/{}/logs".format(
        app.addon_slug
    )


def test_explicit_logs_url_overrides_ha_token_default(monkeypatch, tmp_path):
    module, app = _make_app(
        monkeypatch,
        tmp_path,
        args={"ha_token": "sometoken", "logs_url": "http://example.invalid/logs"},
    )
    assert app.logs_url == "http://example.invalid/logs"


# -- notify robustness ----------------------------------------------------------


def test_notify_failure_does_not_block_restart_scheduling(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.call_service = Mock(side_effect=Exception("notify down"))

    app._escalate(usb_fault=True, evidence=["No supported devices found"])

    app.run_in.assert_called_once()


# -- a second destructive action must never be queued while one is pending ------


def test_second_shutdown_is_not_queued_while_one_is_pending(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3

    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    first_handle = app._pending_shutdown_handle
    assert first_handle is not None

    # A second confirmed-unhealthy cycle arrives before the first shutdown
    # has fired (shutdown_pending_verification isn't set until dispatch).
    app._escalate(usb_fault=True, evidence=["No supported devices found"])

    app.run_in.assert_called_once()  # not called again
    assert app._pending_shutdown_handle is first_handle  # not overwritten


def test_second_restart_is_not_queued_while_one_is_pending(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path, args={"max_restart_attempts": 3})

    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    first_handle = app._pending_restart_handle
    assert first_handle is not None

    app._escalate(usb_fault=True, evidence=["No supported devices found"])

    app.run_in.assert_called_once()
    assert app._pending_restart_handle is first_handle


# -- recovery must not clear state that fails to persist (Codex P2) -------------


def test_recovery_keeps_cautious_state_when_save_fails(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3
    app.state["shutdown_pending_verification"] = False
    app._save_state = Mock(return_value=False)
    _prep_for_check(app, stale=False, logs=None)

    app.check({})

    # The in-memory state must stay in lockstep with what's actually on
    # disk - clearing it here despite the failed save would let a later
    # AppDaemon reload silently regress to the (correctly cautious) exhausted
    # state while the app itself believes it already recovered.
    assert app.state["restart_attempts"] == 3
    titles = [c.kwargs.get("title", "") for c in app.call_service.call_args_list]
    assert any("not persisted" in t.lower() for t in titles)


def test_recovery_clears_state_when_save_succeeds(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3
    _prep_for_check(app, stale=False, logs=None)

    app.check({})

    assert app.state["restart_attempts"] == 0
    titles = [c.kwargs.get("title", "") for c in app.call_service.call_args_list]
    assert any("recovered" in t.lower() for t in titles)


# -- manual reset must cancel a queued action (Codex P1) -------------------------


def test_manual_reset_cancels_pending_shutdown(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3
    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    handle = app._pending_shutdown_handle
    assert handle is not None

    app._manual_reset("rtlsdr_watchdog_reset", {}, {})

    app.cancel_timer.assert_called_once_with(handle)
    assert app._pending_shutdown_handle is None


def test_manual_reset_cancels_pending_restart(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    handle = app._pending_restart_handle
    assert handle is not None

    app._manual_reset("rtlsdr_watchdog_reset", {}, {})

    app.cancel_timer.assert_called_once_with(handle)
    assert app._pending_restart_handle is None


def test_manual_reset_with_no_pending_action_does_not_call_cancel_timer(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app._manual_reset("rtlsdr_watchdog_reset", {}, {})
    app.cancel_timer.assert_not_called()


def test_manual_reset_cancel_failure_is_logged_not_raised(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3
    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    app.cancel_timer = Mock(side_effect=Exception("no such timer"))

    app._manual_reset("rtlsdr_watchdog_reset", {}, {})  # must not raise

    # Cancellation could not be confirmed, so the handle is kept (not
    # cleared) and the failure is surfaced, not silently swallowed.
    assert app._pending_shutdown_handle is not None


def test_manual_reset_refused_when_cancellation_cannot_be_confirmed(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3
    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    app.cancel_timer = Mock(side_effect=Exception("no such timer"))

    app._manual_reset("rtlsdr_watchdog_reset", {}, {})

    # State must NOT be wiped when we can't confirm the queued action was
    # actually stopped - it may already reflect a real dispatched action.
    assert app.state["restart_attempts"] == 3
    titles = [c.kwargs.get("title", "") for c in app.call_service.call_args_list]
    assert any("refused" in t.lower() for t in titles)


def test_manual_reset_succeeds_when_cancellation_confirmed(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3
    app._escalate(usb_fault=True, evidence=["No supported devices found"])

    app._manual_reset("rtlsdr_watchdog_reset", {}, {})

    assert app.state["restart_attempts"] == 0


def test_manual_reset_refused_when_cancel_timer_returns_false(monkeypatch, tmp_path):
    # AppDaemon's cancel_timer can return False (no exception) when it
    # couldn't cancel - e.g. the callback is already executing. That must be
    # treated exactly like a raised exception, not silently as success.
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3
    app._escalate(usb_fault=True, evidence=["No supported devices found"])
    app.cancel_timer = Mock(return_value=False)

    app._manual_reset("rtlsdr_watchdog_reset", {}, {})

    assert app.state["restart_attempts"] == 3
    assert app._pending_shutdown_handle is not None
    titles = [c.kwargs.get("title", "") for c in app.call_service.call_args_list]
    assert any("refused" in t.lower() for t in titles)


def test_manual_reset_notifies_when_state_does_not_persist(monkeypatch, tmp_path):
    module, app = _make_app(monkeypatch, tmp_path)
    app.state["restart_attempts"] = 3
    app._save_state = Mock(return_value=False)

    app._manual_reset("rtlsdr_watchdog_reset", {}, {})

    # The in-memory reset still happens (fail-safe: reverts to the OLD, more
    # cautious state on reload, never less cautious) but is reported as not
    # durable rather than silently claimed as a clean reset.
    assert app.state["restart_attempts"] == 0
    titles = [c.kwargs.get("title", "") for c in app.call_service.call_args_list]
    assert any("did not persist" in t.lower() for t in titles)
    assert app._pending_shutdown_handle is None


# -- static config checks (no code execution) ------------------------------------


def test_apps_yaml_registers_rtlsdr_watchdog():
    config = APPS_YAML_PATH.read_text(encoding="utf-8")
    assert "rtlsdr_watchdog:" in config
    import re

    match = re.search(r"^rtlsdr_watchdog:\n(.*?)(?=^[A-Za-z0-9_]+:|\Z)", config, re.MULTILINE | re.DOTALL)
    assert match, "rtlsdr_watchdog block not found in apps.yaml"
    block = match.group(0)
    assert "module: rtlsdr_watchdog" in block
    assert "class: RtlSdrWatchdog" in block
    assert "dry_run: true" in block


def test_gitignore_whitelists_new_app_file():
    config = GITIGNORE_PATH.read_text(encoding="utf-8")
    assert "!appdaemon/apps/rtlsdr_watchdog.py" in config


def test_sync_script_excludes_watchdog_state_files():
    config = SYNC_SCRIPT_PATH.read_text(encoding="utf-8")
    assert ".rtlsdr_watchdog_state.json" in config
    assert ".last_host_reboot" in config


def test_notices_open_the_rtlamr2mqtt_app_on_both_platforms(monkeypatch, tmp_path):
    _, app = _make_app(monkeypatch, tmp_path)

    app._notify("RTL-SDR reader stuck", "No readings")

    data = app.call_service.call_args.kwargs["data"]
    assert data["url"] == data["clickAction"] == f"/hassio/addon/{app.addon_slug}/info"
    button, = data["actions"]
    assert button == {"action": "URI", "title": "App logs", "uri": f"/hassio/addon/{app.addon_slug}/logs"}
