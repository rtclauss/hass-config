# AGENTS.md

## Branching
- `main` is stable/live.
- `develop` is the HA test branch.
- Start every Codex worktree and feature branch from `origin/develop`; never branch from `main`.
- Feature/fix PRs must explicitly target `develop`; never rely on the repo default branch.
- `main` only accepts promotion PRs from `develop`.
- Do not push directly to `main`.
- After HA soak testing, promote with a PR from `develop` to `main`.
- Run `uv run --with pytest pytest` before PRs and merges.

## Reviews
- Audit GraphQL `reviewThreads` before merge.
- Treat `chatgpt-codex-connector` and `chatgpt-codex-connector[bot]` as the same reviewer.
- Classify each unresolved Codex comment as fixed, declined, or follow-up required.
- If fixed elsewhere, open a linked issue/PR and reference the source PR/comment.
- Re-check unresolved Codex threads after merge.

## Review guidelines
- Skip `custom_components/**` except `custom_components/smartcat/`. The rest is vendored third-party code refreshed from HACS, not authored here, so do not review it or leave comments on it.
- Review `custom_components/smartcat/` like our own config: it is authored here (see `docs/smartcat.md`).
- If a PR touches only vendored `custom_components/**` (not `smartcat/`), say that it is a vendored-integration refresh and stop.
- Spend review attention on our own config: `packages/`, `lovelace/`, `esphome/`, `appdaemon/`, `scripts/`, `tests/`, `docs/`, `specs/`, and `custom_components/smartcat/`.

## Room Intent
- Use `docs/room_intent.yaml` as the source of truth for room purpose, guest privacy, and room-sensitive automation behavior.
- Read it before changing guest mode, occupancy, lighting, media, vacuum, climate, dashboards, or other room-targeted logic.
- If convenience behavior conflicts with room intent, preserve privacy-first behavior.

## Dashboard Design
- Read `docs/dashboard_design.md` before changing dashboard layout, navigation, theme, controls, context, or readiness reporting. It contains the owner's design brief, vocabulary, decision rationale, and instructions for future agents.
- Keep that guide current in the same change when design intent, decisions, evidence semantics, or validation lessons evolve. Distinguish owner-approved preferences, observed constraints, and proposals; do not turn an assumption into an owner preference.
- Use `docs/calm_dashboard.md` for implementation, deployment, rollback, and soak details. Preserve room intent and the relevant behavioral specs when applying the design guide.

## Behavioral Specs
- Use `specs/private_runtime_config.allium` as the source of truth for private information, secrets, public templates, synthetic fixtures, private rendering, and configuration privacy migrations. Read `docs/private_runtime_config.md` for deployment and rollback details.
- Use `specs/alarm_wakeup.allium` as the source of truth for alarm, wake-up, snooze, and morning audio behavior.
- Use `specs/night_routines.allium` as the source of truth for bedtime preparation and overnight goodnight behavior.
- Use `specs/diffusers.allium` as the source of truth for scent/oil diffuser sleep/wake participation and oil-replacement reminders (owner-approved in PR #925).
- Before changing related Home Assistant automations, scripts, helpers, dashboards, or tests, read the relevant Allium spec first and keep implementation changes aligned with it.
- Always compare behavior changes against the relevant Allium spec, but do not update `.allium` definitions unless the owner explicitly approves that spec change.

## E-Ink Displays
- Use `docs/inky_displays.md` as the source of truth before changing e-ink payloads, renderer behavior, MQTT topics, Pi service deployment, display layouts, or display-triggering automations.
- The owner-suite display is a Pimoroni Inky wHAT red/black/white `400x300` panel on a Raspberry Pi Zero W. It reports as `Red wHAT (SSD1683)` and must use `INKY_PANEL_TYPE=auto`; do not force the legacy `what` driver for this board.
- Home Assistant owns desired state and publishes compact retained MQTT payloads. The Pi service owns rendering, duplicate suppression, local cache restore, and physical refresh.
- Current owner-suite command topic is `home/inky/owner_suite/state`. Keep future health/status topics separate from desired-state topics.
- E-ink updates are expensive whole-panel refreshes. Do not add `sensor.time`, minute-level clock ticks, animation, or cosmetic-only refresh triggers. The footer update time must reflect the payload publish time, not drive periodic redraws.
- New display content should be distance-legible: high-contrast `400x300`, one large title, one subtitle, at most four rows, Material Design Icons names where possible, and no dense dashboard-style text.
- Preserve color semantics: red means urgent/exception on the owner-suite board; yellow means emphasis/hospitality on the future office board.
- Test renderer changes with `python3 -m pytest tests/test_inky_display_renderer.py tests/test_inky_display_service.py tests/test_inky_displays_package.py`. For physical changes, verify on the Pi Zero W and confirm the panel visibly changes, not just that `show()` returns.

## Media / Music Assistant
- Use `docs/music_assistant.md` as the source of truth before changing Music Assistant / Sonos playback, sync groups, bedtime/wake audio wiring, or Spotify URIs.
- Never hardcode a `spotify--<instance>` provider-instance id; use bare `spotify:playlist:<id>` URIs and let MA route to the live instance (it changes on every MA re-onboard).
- Always target the explicit MA room entities (`media_player.ma_bedroom`,
  `media_player.ma_bathroom`, `media_player.ma_office`, `media_player.ma_den`,
  and `media_player.ma_tiki_room`), not generated `*_sonos_2` or native
  `*_sonos` entities. Keep their entity-registry names room-friendly for the UI,
  HomeKit, and Siri; set group volume on individual member entities, never the
  group entity.

## Water Meter Reader
- The Pi-side reader lives in its own repo (`rtclauss/water-meter`); this repo holds only `packages/water_meter.yaml` and its test.
- Use `docs/water_meter.md` for the MQTT contract before changing the package; do not add reader code here.

## RTL-SDR / Gas Meter Watchdog
- Use `docs/rtlsdr_watchdog.md` as the source of truth before changing `appdaemon/apps/rtlsdr_watchdog.py`, its `apps.yaml` args, the rtlamr2mqtt add-on, or `rest_command.proxmox_shutdown`.
- It ships with `dry_run: true`; only flip it to `false` in `apps.yaml` after watching real dry-run notifications for a while, per the doc's rollout section.
- Test with `uv run --with pytest pytest tests/test_appdaemon_rtlsdr_watchdog.py`.

## Notifications
- Use `docs/notification_policy.md` as the source of truth before adding or changing push notifications, persistent notices, notification buttons/links, or their routing. `docs/notification_audit.md` classifies the remaining producers and follow-ups.
- Push only when a task needs attention. Routine reports, successful automatic actions, and changing measurements stay in Home Assistant; recoveries update the original alert silently instead of sending a new one.
- Every phone push sets `url` (Apple) and `clickAction` (Android) to the same Home Assistant path for the relevant page, device, or entity. Buttons are `URI` status links or actions with a `mobile_app_notification_action` handler; device commands go through `packages/notification_actions.yaml` and only close, lock, or shut off. Do not link a safety alert to a control whose dialog makes the wrong action one tap away.
- Test with `uv run --with pytest pytest tests/test_actionable_notifications.py`.

## Coffee Station
- Use `docs/coffee_station.md` as the source of truth before changing `appdaemon/apps/coffee_station.py`, its `apps.yaml` block, `packages/coffee.yaml`, or `lovelace/dashboards/coffee.yaml`.
- The AppDaemon app is the only thing that may turn the coffee maker ON; YAML automations may only switch it off. Arming may persist across restarts only under the safe-recovery rules in `docs/coffee_station.md` (owner decision 2026-11-28); a restored arming must never start a brew by itself.
- Do not energize the real appliance from tests or automation runs. Test with `uv run --with pytest pytest tests/test_appdaemon_coffee_station.py tests/test_coffee_package.py`.

## Frigate Trial / Scrypted Swap
- Use `docs/frigate_trial.md` as the source of truth before changing `packages/frigate.yaml`, `deploy/frigate/config.example.yml`, `script.camera_stack_switch`, or any Frigate-side camera alert.
- Scrypted stays the default stack. Only one of Scrypted and Frigate runs at a time because they share one Coral USB; swap with `script.camera_stack_switch`, never by starting both.
- The Frigate config template holds placeholders only. Camera hosts, credentials, and MQTT credentials live in the filled copy on the Home Assistant host and are never committed. Names for the person-alert skip list live in `input_text.frigate_suppress_alert_names`, not in the repo.
- Keep the Frigate pet alert aligned with `living_room_camera_animal_detected_notify` in `packages/camera.yaml` (the Dining Room camera's legacy id is `living_room`).

## Local Runtime Targets
- Keep machine-local runtime verification targets in `AGENTS.local.md`.
- Do not commit `AGENTS.local.md` unless explicitly asked.
