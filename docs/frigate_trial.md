# Frigate trial (swap with Scrypted)

Source of truth for running Frigate beside the existing Scrypted app so the two
can be compared. Scrypted stays the default. Only one of them runs at a time
because both want the single Coral USB; `script.camera_stack_switch` swaps them.

Files: `packages/frigate.yaml` (swap script, Frigate-side alerts, one helper),
`deploy/frigate/config.example.yml` (public template, placeholders only),
`tests/test_frigate_trial.py`.

## Baseline being matched

- Scrypted is the HAOS app `09e60fb6_scrypted`, with the HACS `scrypted`
  integration. Cameras: Front Door (doorbell), Dining Room (legacy ids
  `living_room_*`, see `docs/room_names.md`), Tiki Room. Each has
  `event.<camera>_object_detected` with `event_type`, `label`, and `score`.
- The existing pet alert `living_room_camera_animal_detected_notify`
  (`packages/camera.yaml`) depends on that event entity, so it goes silent while
  Scrypted is stopped. `automation.frigate_dining_room_animal_detected_notify`
  is its Frigate-side twin (same title, tag, and cooldown).
- No Scrypted camera covers the deck, so the raccoon alert has nothing to
  watch until an under-deck camera exists.

### Home Assistant notification-image retention

Scrypted's Home Assistant notifier writes Companion notification JPEGs under
`/config/www/scrypted/tmp` and sends their unauthenticated `/local/scrypted/tmp`
URLs. The upstream plugin clears that directory when the plugin loads, but it
does not otherwise expire individual files. `packages/scrypted_retention.yaml`
runs `scripts/prune_scrypted_snapshots.py` hourly and removes only regular JPEG
files older than six hours directly inside that fixed directory. It never
recurses or accepts a caller-supplied path. This preserves recent notification
images while bounding their public lifetime; it does not make `/local` private.

After deployment, reload `shell_command` and automations, run the cleanup once,
and confirm the Spook `lovelace_public_www_files_scrypted` count contains no
file older than six hours. Roll back by removing the package and script; Scrypted
will continue its upstream plugin-start cleanup behavior.

## Capability map

| Scrypted today | Frigate trial | Status |
| --- | --- | --- |
| RTSP/Amcrest camera ingest | go2rtc streams + ffmpeg inputs | Template; real URLs come from each camera's Streams settings in Scrypted |
| Object detection (OpenVINO/TFLite) | Coral `edgetpu` detector, bundled MobileDet | Documented; Frigate's docs say the Coral is no longer recommended for new installs but still supported |
| NVR recording | `record:` | Off in the template: the HAOS disk was ~86% full (215 of 251 GB). Free space before enabling; clips and the Frigate review timeline need it |
| Face recognition | `face_recognition` + Face Library; name arrives as `sub_label` | Template |
| "Animal" class | Tracked as cat/dog/bear; custom `wildlife` classification refines to a species | Template; needs training in the UI |
| HA integration | Frigate HACS integration + MQTT | Manual install |
| HomeKit / HKSV | Not part of the swap; see [HomeKit](#homekit) | Live view works through Frigate's bundled go2rtc; HKSV needs HA's HomeKit Bridge or Scrypted |
| Doorbell press, two-way audio | Not covered | Gap, not verified either way: Frigate docs read for this work did not mention a doorbell press event |

## Verified in Frigate's documentation (0.18 docs)

- Add the app repository `https://github.com/blakeblackshear/frigate-hass-addons`.
  Variants: Frigate, Frigate (Full Access), old-x86_64-CPU, Beta, Full Access
  Beta, Proxy. Config file: `/addon_configs/<variant dir>/config.yml`
  (`ccab4aaf_frigate-fa` for Full Access, `ccab4aaf_frigate` for standard).
- A USB Coral under HAOS "may need" the Full Access variant with Protection
  mode disabled. In a Proxmox VM, both Coral USB IDs must be passed through:
  `1a6e:089a` (uninitialized) and `18d1:9302` (after first use).
- Default labels include bird, cat, dog, horse, sheep, cow, elephant, bear,
  zebra, and giraffe. There is no raccoon, fox, deer, or opossum.
- Alerts can be limited to labels plus `required_zones`; the label must also be
  in `objects: track`. Zone membership uses the bottom centre of the box.
- Face recognition needs `person` tracked first. Small model runs on CPU; large
  needs a GPU/NPU. Faces use colour images, so infrared frames work poorly.
  Enrol 5-10 images per person to start, 20-30 for robust results, building the
  set in phases and not bulk-importing a photo library.
- Custom object classification trains a model on crops from your detections, in
  the UI, with an automatic `none` class. A label is assigned only above the
  threshold and when at least 3 attempts agree 60%. Training needs an internet
  connection to fetch base weights; inference runs offline.
- MQTT: `frigate/events` (tracked objects; `after.sub_label` carries a
  recognized face name as `[name, score]`), `frigate/tracked_object_update`
  (face and classification results), and `frigate/reviews`. Notification
  images use `/api/frigate/notifications/<event id>/thumbnail.jpg` from the
  integration.
- Checked in the Frigate 0.18.0 source: the review maintainer skips any camera
  whose recording is disabled (`frigate/review/maintainer.py`), so with this
  trial's recording off there are no `frigate/reviews` messages. Object events
  are published on every update with no such check
  (`frigate/track/object_processing.py`), so every alert here uses
  `frigate/events` or `frigate/tracked_object_update`.

## HomeKit

Scrypted is what exposes the cameras to Apple Home today, so stopping it takes
them offline in Home until you swap back. Options, from the Frigate, go2rtc,
Home Assistant, and Scrypted docs:

- **Frigate's own export (live view only).** Frigate's bundled go2rtc can publish
  a camera as a HomeKit accessory. The docs describe live streaming only and do
  not mention HKSV. It needs host networking, an H.264 stream at 1080p, 720p, or
  240p with mono 16 kHz Opus audio (no re-encoding unless you add a transcoded
  stream), and a separate `/config/go2rtc_homekit.yml`; the `homekit:` section
  must not go in `config.yml`. The installed Frigate (Full Access) app reports
  `host_network: false`, so this option is not available here.
- **Home Assistant HomeKit Bridge, camera in accessory mode (HKSV supported).**
  HA's docs say cameras in accessory mode can record to HomeKit Secure Video,
  with a home hub and iCloud+. Link a Frigate motion `binary_sensor` with
  `linked_motion_sensor`. Caveats from the same page: no prebuffer, so the first
  seconds of an event are missing; each recording opens its own camera
  connection and runs FFmpeg; the stream needs a keyframe interval of 4 seconds
  or less for native H.264.
- **Hybrid: Scrypted keeps HomeKit, Frigate does detection.** Scrypted's docs say
  HKSV detection of people, cars, and packages happens on the Apple hub, so
  Scrypted needs no Coral for it, but it does need a motion source. Point
  Scrypted's RTSP plugin at Frigate's RTSP restream (port 8554, path
  `/<camera>`), disable Scrypted's own detection so the Coral stays with Frigate,
  and drive motion from a Dummy Motion Switch. That recipe is inferred: the
  Scrypted pages read describe webhook or mail triggers, not MQTT, and mention
  no Frigate plugin. This option is not compatible with the swap script, which
  stops Scrypted.

Apple's own person and face recognition in Home comes from HKSV, not from
Scrypted or Frigate, so it survives whichever path keeps HKSV working.

## Not verified

- Whether one Coral can be shared by two programs. The docs do not say, so the
  swap script stops one side, waits, then starts the other.
- How to feed credentials to the HAOS app through environment variables.
  Frigate substitutes `{FRIGATE_*}` values only in specific fields, and the docs
  read do not describe supplying them under HAOS. The template therefore holds
  placeholders you fill in on the host; the filled file is never committed.
- That the custom classifier separates raccoons from your pets at a deck camera.
- A cheaper alternative if it does not: `llmvision` is already installed in
  HACS and can name a species from a snapshot. Its provider is not configured
  here, and a cloud provider would receive the images. Not implemented.

## Live state (2026-12-09)

- Installed: Frigate (Full Access) `ccab4aaf_frigate-fa` 0.18.4, stopped, boot
  `manual`, watchdog off, so a host reboot never starts it beside Scrypted.
  The app reports Protection mode on and no USB mapping, so the Coral will
  likely need Protection mode turned off.
- `/addon_configs/ccab4aaf_frigate-fa/config.yml` holds the template with only
  the MQTT host filled in. Home Assistant's MQTT entry points at the EMQX app
  (`a0d7b954-emqx`, port 1883); the Mosquitto app is stopped. Camera URLs,
  camera credentials, and the MQTT login are still `REPLACE_*`.
- Not yet done: Coral passthrough check, Protection mode, Frigate HACS
  integration (needs a Home Assistant restart), first start.

## One-time install

1. Proxmox: pass the Coral through to the HAOS VM, mapping both USB IDs.
2. Add the repository above, install Frigate (Full Access), disable Protection
   mode, and leave it stopped. If you use the standard variant instead, change
   `frigate_app` in `script.camera_stack_switch`.
3. Copy `deploy/frigate/config.example.yml` to that variant's directory on the
   host and fill in every `REPLACE_*` value. Point MQTT at the broker Home
   Assistant uses. Match each camera's `detect` size to its sub stream.
4. Install the Frigate integration from HACS (it requires MQTT) and add it.
5. Merge the package to `develop`, deploy, and reload scripts/automations.

## Swapping

Run `script.camera_stack_switch` with `stack: frigate`, `scrypted`, or `none`.
It stops the other side and waits for its Supervisor running sensor
(`binary_sensor.scrypted_running`, `binary_sensor.frigate_full_access_running`;
enabled for this, they are off by default) to report `off`. Only then does it
wait 15 seconds for the Coral to be released and start the target. The script
fails closed: if a stop is not confirmed within 2 minutes, or either sensor is
unavailable, it ends with an error and starts nothing, so the two stacks never
hold the Coral together. Apps already in the wanted state are left alone.

The sensors follow Supervisor app events as they happen, not the 15-minute
app poll. While Scrypted is stopped its cameras, HomeKit exposure, and event
entities are unavailable; while Frigate is stopped there are no Frigate
detections.

## Trying it

- **Known people:** enrol faces in Frigate's Face Library, then set
  `input_text.frigate_suppress_alert_names` to the enrolled name (comma-
  separated for several). The front-door person alert fires on a new person
  event and waits up to 10 seconds for that same tracked person to be named,
  either through the event's sub label or a face result, and sends nothing if
  a listed name appears. This only
  controls Home Assistant notifications, not Apple Home/HKSV ones. Names live in
  the helper so they stay out of the repository.
- **Raccoon:** add the under-deck camera and zone, then create the `wildlife`
  classification in the UI with classes such as raccoon, opossum, and one per
  household pet. `automation.frigate_under_deck_raccoon_alert` sends "Raccoon
  detected under deck." for sub label `raccoon` from the `under_deck` camera.
- Detection, faces, and alerts work with recording off. Only snapshots (7 days)
  are kept, which is what the notification thumbnails use.
- Every Frigate push opens the Frigate app page (`/hassio/ingress/ccab4aaf_frigate-fa`)
  on both iOS (`url`) and Android (`clickAction`), per `docs/notification_policy.md`.
- Compare like for like: same camera, same hour, same person walking up, then
  count hits, misses, and false alerts for each stack.

## Rollback

Run `script.camera_stack_switch` with `stack: scrypted`. Nothing else changes:
the Scrypted app, its integration, and `packages/camera.yaml` are untouched.
