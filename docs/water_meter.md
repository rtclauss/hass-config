# Water Meter Reader

The reader is a Raspberry Pi that photographs the water meter's display every 20 minutes,
reads the digits (a Coral Edge TPU digit classifier, with a vision LLM as fallback) and
publishes over MQTT. Its code, deployment units, operations guide and model evidence live in
their own repository, `rtclauss/water-meter` (split out of this repo on 2026-12-10). This
repo holds only the Home Assistant side: `packages/water_meter.yaml` and
`tests/test_water_meter_package.py`.

Read the reader repo's `docs/water_meter.md` (reference) and
`docs/water_meter_operations.md` (health checks, troubleshooting, retraining) before
changing anything that depends on the reader's behavior.

## MQTT contract

The reader publishes; Home Assistant only subscribes.

| Purpose | Topic | Payload |
| --- | --- | --- |
| Reading (retained) | `waterreader/sensor/water_meter/state` | plain number, gallons, one decimal |
| Last accepted reading time (retained) | `waterreader/sensor/water_meter/last_reading_time` | ISO 8601 |
| Run status (retained, every run) | `waterreader/sensor/water_meter/status` | `ok` or `error:<reason>` |
| Discovery config (retained) | `homeassistant/sensor/water_meter/config` | MQTT discovery JSON |

- Discovery creates `sensor.water_meter_reader_water_meter` (`device_class: water`,
  `state_class: total_increasing`) under the "Water Meter Reader" device. There is
  deliberately no `availability_topic`: a rejected run keeps the last good value.
- The reading is only published when accepted. It never decreases; a rejected run
  (dark frame, status screen, implausible value) publishes an `error:` status and no
  reading. A value unchanged for the reader's whole history window publishes
  `error:stuck: ...`.
- The reader also turns its Zigbee light on and off directly through Zigbee2MQTT
  (`zigbee2mqtt/Basement/Water Meter Hue/set`), so it works while HA is down.

`packages/water_meter.yaml` builds `sensor.water_meter_status`,
`sensor.water_meter_last_reading_time` and `binary_sensor.water_meter_reader_problem` on
these topics, and alerts when no accepted reading has arrived for an hour or the status
is an error, either lasting 30 minutes.

## Not yet wired here

When a rejected value cannot be resolved automatically, the reader sends a phone
notification with Approve / Reject / Modify actions (`WATER_METER_APPROVE_...` style action
ids). The Home Assistant automation that turns those actions into a `POST /correction` to
the reader's correction listener is not in `packages/water_meter.yaml`, so the buttons
currently do nothing. Restoring it needs the listener URL and bearer token as private
secrets (see `docs/private_runtime_config.md`); the reader repo's `docs/water_meter.md`,
"Human-in-the-loop notifications", describes the expected behavior.
