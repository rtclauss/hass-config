# Device Inventory

This file tracks available or unused smart-home devices that can be repurposed for Home Assistant planning, plus the battery stock and notable configured Zigbee2MQTT device models needed to keep the active fleet running.

## How To Use

- `quantity` is the number of available devices on hand.
- `brand` and `model` should use the canonical product name when possible.
- `technology` is the transport or protocol used by the device.
- `possible_home_assistant_domain` is the best-fit HA domain or control surface for automation planning.
- `battery` is the primary battery form factor, or `n/a` for line-powered devices.
- `cells_per_device` is the number of cells installed in each device.
- `notes` can capture useful behavior, constraints, or likely uses.

## Inventory

| Quantity | Brand | Model | Technology | Possible Home Assistant Domain | Battery | Cells / Device | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 4 | IKEA | INSPELNING smart plug | Zigbee | `switch` | `n/a` | 0 | Smart plug with energy monitoring; useful for appliance control, power-based automations, and Zigbee routing. |
| 4 | IKEA | RODRET wireless dimmer | Zigbee | `button` | `AAA` | 1 | Battery remote for lighting scenes and manual overrides. Best treated as a scene controller or trigger source. |
| 8 | Philips Hue | White bulbs | Zigbee | `light` | `n/a` | 0 | Groupable bulbs for rooms, paths, bedtime lighting, and adaptive light scenes. |
| 6 | Aqara | Motion Sensor (RTCGQ11LM) | Zigbee | `binary_sensor` | `CR2450` | 1 | PIR motion sensor for occupancy, entry-path lighting, and room-level presence automations. |
| 2 | Xiaomi | Motion Sensor (RTCGQ01LM) | Zigbee | `binary_sensor` | `CR2450` | 1 | Legacy Xiaomi motion sensor for low-profile occupancy detection. |
| 8 | Aqara | Cube Controller (MKZQ01LM / MFKZQ01LM) | Zigbee | `sensor` | `CR2450` | 1 | Gesture-based scene controller. Issue #202 listed `mkzq01lm`; this row maps it to the Aqara cube family. |
| 2 | Aqara | Vibration Sensor (DJT11LM) | Zigbee | `binary_sensor` | `CR2032` | 1 | Vibration, knock, and tilt sensor for mailbox, drawer, appliance, or tamper automations. |
| 6 | Aqara | Temperature and Humidity Sensor (WSDCGQ11LM) | Zigbee | `sensor` | `CR2032` | 1 | Compact room climate sensor for HVAC balancing, humidity alerts, and occupancy context. |
| 4 | Ecolink | Firefighter (FFZB1-SM-ECO) | Zigbee | `binary_sensor` | `CR123A` | 1 | Audio listener for existing smoke and CO alarms. Zigbee is confirmed: one paired unit (`Office/Smoke Alarm`) reports model `FFZB1-SM-ECO` in Zigbee2MQTT. |
| 3 | Aqara | Door and Window Sensor (MCCGQ11LM) | Zigbee | `binary_sensor` | `CR1632` | 1 | Contact sensor for doors, windows, drawers, closets, and gate-style state tracking. |
| 1 | Xiaomi | Door and Window Sensor (MCCGQ01LM) | Zigbee | `binary_sensor` | `CR1632` | 1 | Legacy Xiaomi contact sensor for smaller door and window openings. |
| 1 | Aqara | Wireless Mini Switch (WXKG11LM) | Zigbee | `button` | `CR2032` | 1 | Single-button trigger source for scenes, shortcuts, bedside controls, or alerts. |
| 1 | Xiaomi | Mi Wireless Switch (WXKG01LM) | Zigbee | `button` | `CR2032` | 1 | Legacy Xiaomi single-button remote for scene triggers and manual overrides. |
| 4 | Aqara | Water Leak Sensor (SJCGQ11LM) | Zigbee | `binary_sensor` | `CR2032` | 1 | Leak detector for sinks, toilets, utility areas, and moisture-triggered shutoff automations. |
| 4 | IKEA | BADRING water leakage sensor | Zigbee | `binary_sensor` | `AAA` | 1 | Water leak sensor suited for laundry, utility, and under-sink placement. |
| 2 | IKEA | BILRESA remote control with smart scroll wheel | Thread | `button` | `AAA` | 2 | Thread remote with a scroll wheel that can be repurposed for lighting, shades, or media volume scenes. |
| 2 | IKEA | SYMFONISK sound remote | Zigbee | `button` | `CR2032` | 1 | Assumes the original Zigbee sound remote generation; update this row if these are Gen 2 remotes that use `2 x AAA`. |
| 4 | IKEA | PARASOLL door/window sensor | Zigbee | `binary_sensor` | `AAA` | 1 | Contact sensor for doors, windows, closets, and away-mode checks. Useful for open-window alerts and entry-point lighting. |
| 8 | Espressif | ESP32 development board | Wi-Fi, Bluetooth | `sensor` | `n/a` | 0 | General-purpose MCU for ESPHome nodes, BLE proxies, or custom sensor and switch firmware. Best domain depends on what you flash onto it. |

## Loose Battery Stock

| Battery | Quantity | Notes |
| --- | --- | --- |
| `AAA` | 8 | Loose spare cells on hand for PARASOLL sensors, RODRET dimmers, BADRING leak sensors, BILRESA remotes, and other AAA-powered accessories. |
| `AA` | 8 | Loose spare cells on hand for AA-powered accessories. |
| `CR2032` | 4 | Loose spare cells on hand for CR2032-powered accessories. |

## Configured Zigbee2MQTT Devices

This table lists every mains-powered (router) Zigbee2MQTT model that is paired today. Counts come from the Zigbee2MQTT device database (`zigbee2mqtt/database.db`), and model names come from the Zigbee2MQTT definitions, refreshed 2026-12-09.

| Quantity | Brand | Model | Technology | Possible Home Assistant Domain | Battery | Cells / Device | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 30 | Inovelli | 2-in-1 switch + dimmer (VZM31-SN) | Zigbee | `light` | `n/a` | 0 | Most wall switches. Several run in Smart Bulb Mode and are bound to bulb groups (for example the foyer switch bound to the hallway group). |
| 1 | Inovelli | mmWave Zigbee Dimmer (VZM32-SN) | Zigbee | `light` | `n/a` | 0 | `Hall/Transition Switch`. |
| 2 | Inovelli | Fan controller (VZM35-SN) | Zigbee | `fan` | `n/a` | 0 | Basement bathroom and guest bathroom exhaust fans. |
| 8 | Eaton | Halo wireless LED retrofit downlight (RL460WHZHA69 / Halo_RL5601) | Zigbee | `light` | `n/a` | 0 | Hall foyer and upstairs, owner-suite bathroom shower and tub, and basement bathroom shower. All eight run 2017 firmware (`20170417-206`) with no update available. An already-off unit turns on when sent off with a transition (see `script.hallway_lights_turn_off`). `Hall/Main Foyer 2` regularly times out on commands. |
| 11 | Philips Hue | White and color ambiance 5/6" retrofit recessed downlight (5996611U5 / LCD002) | Zigbee | `light` | `n/a` | 0 | Basement great room, landing, and north hallway cans. |
| 11 | Philips Hue | White filament Edison ST19 E26 warm-to-cool (929002478401 / LTV004) | Zigbee | `light` | `n/a` | 0 | Dining-room overhead, kitchen bay, stairway bulbs 1-3, laundry hall, transition, and basement stair landing. |
| 8 | Philips Hue | White and Color Ambiance slim downlight 6" (579573 / LCD007) | Zigbee | `light` | `n/a` | 0 | Kitchen overhead and sink downlights. |
| 6 | Philips Hue | Outdoor Econic wall lantern (1743930V7 / 1744030V7) | Zigbee | `light` | `n/a` | 0 | Front door, garage, and deck door lanterns. |
| 3 | Philips Hue | White and color ambiance E26 (9290012573A / LCT007) | Zigbee | `light` | `n/a` | 0 | Dining-room lamps and tiki-room floor lamp. |
| 3 | Philips Hue | White filament Edison ST23 E26 warm-to-cool (9290029808 / LTV005) | Zigbee | `light` | `n/a` | 0 | Stairway bulbs 4-6. |
| 2 | Philips Hue | White ambiance BR30 flood (464800 / LTB002) | Zigbee | `light` | `n/a` | 0 | Den floods. |
| 2 | Philips Hue | White single filament A19 E26 1100 lm (9290024691 / LWA019) | Zigbee | `light` | `n/a` | 0 | Office floor lamp. They turn on when power is restored. |
| 1 | Philips Hue | White A19 E26 (9290018215 / LWA002) | Zigbee | `light` | `n/a` | 0 | Basement water-meter light. |
| 2 | EcoSmart | Tuneable white A19 (A9A19A60WESDZ02) | Zigbee | `light` | `n/a` | 0 | Owner-suite lamp bulbs. |
| 1 | Innr | E26/24 bulb 1100lm, dimmable, white spectrum | Zigbee | `light` | `n/a` | 0 | Den leather chair lamp bulb is now paired through Zigbee2MQTT for dimmable white-spectrum accent lighting. |
| 4 | IKEA | INSPELNING smart plug | Zigbee | `switch` | `n/a` | 0 | Laundry washer and dryer energy-monitoring plugs, the dining-room cat diffuser, and one plug still named by its IEEE address (`0x781c9dfffe555896`). |
| 3 | IKEA | TRADFRI control outlet (E160x/E170x/E190x) | Zigbee | `switch` | `n/a` | 0 | Den lamp, office red lava lamp, and tiki-room camera. |
| 1 | IKEA | TRETAKT smart plug (E22x4) | Zigbee | `switch` | `n/a` | 0 | Owner-suite cat diffuser. |
| 2 | Sengled | Smart plug with energy tracker (E1C-NB7) | Zigbee | `switch` | `n/a` | 0 | Basement sump pump and owner-suite CPAP. |
| 2 | Securifi | Peanut Smart Plug (PP-WHT-US) | Zigbee | `switch` | `n/a` | 0 | Tiki-room heater and basement grow light. The grow-light plug reports a corrupted manufacturer string and no model ID, so it is counted as a Peanut from its Securifi prefix. |
| 1 | Enbrighten | Zigbee plug-in outdoor smart switch (43100) | Zigbee | `light` | `n/a` | 0 | Deck string lights (`light.deck_string`). |
| 1 | Tuya | Smart water/gas valve (ZN231392 / TS0001) | Zigbee | `switch` | `n/a` | 0 | Basement main water shutoff (`switch.basement_water_shutoff`). |
| 2 | Aqara | Smart pet feeder C1 (ZNCWWSQ01LM) | Zigbee | `button` | `n/a` | 0 | Main-level and upstairs cat feeders. |

### Configured but not paired

These names are still in the Zigbee2MQTT `configuration.yaml`, but the devices are missing from its database. They have left the network or were removed without the decommission flow, so they are not counted in the tables above. Re-pair each one, or decommission it and move it back to spare stock per the update rule below.

| Zigbee2MQTT name | Likely model (from IEEE prefix) |
| --- | --- |
| `Basement/Closet TPH` | Aqara Temperature and Humidity Sensor (WSDCGQ11LM) |
| `Basement/TPH` | Aqara Temperature and Humidity Sensor (WSDCGQ11LM) |
| `Hall/Upstairs/Linen Closet/TPH` | Aqara Temperature and Humidity Sensor (WSDCGQ11LM) |
| `Kitchen/Bay Middle Window` | IKEA PARASOLL door/window sensor |
| `Owner Suite/Bathroom/Bay North Window` | IKEA PARASOLL door/window sensor |
| `Den/Sonos Controls` | IKEA SYMFONISK sound remote, gen 2 |
| `East Bed Button` | IKEA SOMRIG shortcut button |
| `Owner Suite/Blind Control` | Unknown (verify model) |
| `Owner Suite/Bathroom/Exhaust` | Inovelli Fan controller (VZM35-SN) |
| `Owner Suite/Bathroom/Shower Switch` | Inovelli 2-in-1 switch + dimmer (VZM31-SN) |

## Configured Battery Devices

This table summarizes battery-powered devices that are already represented in the active Home Assistant configuration. Counts come from live battery entities where available plus the currently defined MiFlora-backed plant package entries.

| Quantity | Brand | Model | Technology | Possible Home Assistant Domain | Battery | Cells / Device | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 6 | Aqara | Motion Sensor (RTCGQ11LM) | Zigbee | `binary_sensor` | `CR2450` | 1 | Six installed Zigbee motion sensors currently expose battery percentages in Home Assistant. |
| 1 | Aqara | Motion and Light Sensor P2 | Matter | `binary_sensor` | `CR2450` | 1 | Counted from `sensor.aqara_motion_and_light_sensor_p2_battery`; Home Assistant also exposes a `battery_type` entity confirming `CR2450`. |
| 1 | Aqara | Cube Controller (MKZQ01LM / MFKZQ01LM) | Zigbee | `sensor` | `CR2450` | 1 | Live Home Assistant device reports model `Cube`; counted with the Aqara cube family used in the spare inventory section. |
| 9 | Aqara | Temperature and Humidity Sensor (WSDCGQ11LM) | Zigbee | `sensor` | `CR2032` | 1 | Nine paired room climate sensors in Zigbee2MQTT. Three more are configured but not paired (see above). |
| 1 | Aqara | Vibration Sensor (DJT11LM) | Zigbee | `binary_sensor` | `CR2032` | 1 | Laundry washer vibration node. |
| 1 | Aqara | Water Leak Sensor (SJCGQ11LM) | Zigbee | `binary_sensor` | `CR2032` | 1 | Basement unfinished leak node. |
| 6 | Aqara | Door and Window Sensor (MCCGQ11LM) | Zigbee | `binary_sensor` | `CR1632` | 1 | Hall garage entry, main foyer front door, kitchen deck, den doors, tiki room deck, and laundry washer door contact sensors. |
| 1 | Xiaomi | Mi Wireless Switch (WXKG01LM) | Zigbee | `button` | `CR2032` | 1 | Hall button scene trigger. |
| 1 | Xiaomi | Door and Window Sensor (MCCGQ01LM) | Zigbee | `binary_sensor` | `CR1632` | 1 | `Basement/Mouse Bucket` contact sensor. |
| 1 | Ecolink | Firefighter (FFZB1-SM-ECO) | Zigbee | `binary_sensor` | `CR123A` | 1 | `Office/Smoke Alarm` audio listener. |
| 18 | IKEA | PARASOLL door/window sensor | Zigbee | `binary_sensor` | `AAA` | 1 | Eighteen paired contact sensors across kitchen, dining room, owner suite, guest, office, basement, powder room, and mailbox openings. Two more are configured but not paired (see above). |
| 1 | IKEA | RODRET wireless dimmer | Zigbee | `button` | `AAA` | 1 | One live RODRET dimmer is paired today; the spare inventory section tracks four more. |
| 1 | IKEA | SOMRIG shortcut button | Zigbee | `button` | `AAA` | 1 | West bedside shortcut button. The east button is configured but not paired (see above). |
| 2 | IKEA | TRADFRI remote control | Zigbee | `button` | `CR2032` | 1 | Office light buttons are the older CR2032-powered TRADFRI remote generation, not STYRBAR. |
| 1 | IKEA | SYMFONISK sound remote, gen 2 | Zigbee | `button` | `AAA` | 2 | Tiki-room Sonos remote, a Gen 2 model using `2 x AAA`. The den remote is configured but not paired (see above). |
| 2 | IKEA | FYRTUR roller blind, block-out | Zigbee | `cover` | `FYRTUR battery pack` | 1 | Counted as one removable rechargeable pack per blind. |
| 1 | SmartThings | Arrival sensor | Zigbee | `binary_sensor` | `AA` | 2 | README documents this sensor as modified to use `2 x AA` instead of the stock coin cell. |
| 1 | Schlage | Encode Plus Smart WiFi Deadbolt (BE499WB) | HomeKit over Thread | `lock` | `AA` | 4 | Counted from the Home app screenshot you provided (`Schlage`, model `be499WB`). Schlage documents the BE499WB family as using `4 x AA` alkaline batteries. |
| 5 | ecobee Inc. | Remote occupancy and temperature sensor (EBERS41) | Proprietary RF / HomeKit | `sensor` | `CR2477` | 1 | Guest room, bedroom, den, basement, and office sensors report battery through HomeKit Controller. |
| 12 | Xiaomi | MiFlora plant sensor | Bluetooth LE | `plant` | `CR2032` | 1 | Counted from the twelve active plant definitions in `packages/plants.yaml`; assumes the current plant-monitor fleet is still MiFlora-family hardware. |

## Battery Planning

This table combines the spare inventory above with the currently configured battery fleet. The `swap / charge overhead` column is the extra stock to keep ready so a low-battery alert never has to wait on a charger cycle, shipping delay, or a special-order cell.

| Battery | Kind | Inventory Cells | Configured Cells | Swap / Charge Overhead | Total To Keep Ready | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `AAA` | Rechargeable cylindrical | 16 | 22 | 16 | 54 | Covers deployed window sensors and remotes plus a half-set rechargeable buffer for same-day swaps. Eight loose spare AAA cells are also currently on hand. |
| `AA` | Rechargeable cylindrical | 0 | 6 | 4 | 10 | Covers the modified arrival sensor plus one full replacement set for the Schlage lock so a low-battery alert does not leave the front door waiting on a charger cycle or a store run. |
| `FYRTUR battery pack (BRAUNIT)` | Rechargeable pack | 0 | 2 | 1 | 3 | One charged spare pack keeps a blind online while the other pack recharges. |
| `CR2450` | Primary coin cell | 16 | 8 | 6 | 30 | Shared across the legacy motion sensors, the cube, and the Matter P2 motion sensor. |
| `CR2032` | Primary coin cell | 16 | 26 | 11 | 53 | This becomes the largest family once the installed climate sensors, plant sensors, TRADFRI remotes, and small Aqara/Xiaomi nodes are included. |
| `CR1632` | Primary coin cell | 4 | 7 | 3 | 14 | Small but easy-to-forget door-sensor cell; keep a few ahead of failures for the active Aqara door contacts plus any spare replacements. |
| `CR2477` | Primary coin cell | 0 | 5 | 3 | 8 | Niche ecobee sensor cell that is worth stocking instead of special-ordering after a failure. |
| `CR123A` | Primary cylindrical lithium | 4 | 1 | 4 | 9 | Keep a full spare round for the FireFighter fleet because this cell is less interchangeable with the rest of the house. |
| `TOTAL` | 8 battery families / 4 kinds | 56 | 77 | 48 | 181 | Kinds in use: rechargeable cylindrical cells, rechargeable packs, primary coin cells, and primary cylindrical lithium cells. |

## Battery Assumptions

- `SYMFONISK` spare inventory row is still counted as the original Zigbee sound remote (`1 x CR2032`), but the currently configured Home Assistant devices are Gen 2 remotes (`2 x AAA` each).
- `TRADFRI remote control` in Home Assistant is counted as the older `CR2032`-powered remote, not a later `AAA`-powered STYRBAR-style remote.
- `MiFlora plant sensor` assumes the current plant-monitor fleet behind `packages/plants.yaml` still uses the Xiaomi MiFlora / Flower Care battery profile (`1 x CR2032` each).
- `SmartThings Arrival sensor` uses the README-documented `2 x AA` battery mod in the current setup.
- `Schlage` model `be499WB` from the Home app screenshot is treated as the Encode Plus family, which Schlage documents as using `4 x AA` batteries.
- `FYRTUR` is counted as one removable rechargeable battery pack per blind, with one extra charged pack kept as swap coverage.
- `MKZQ01LM` in issue #202 appears to refer to the Aqara cube controller family (`MKZQ01LM` CN / `MFKZQ01LM` global), which uses a single `CR2450`.
- The `FireFighter` row reflects the Ecolink FireFighter battery family (`CR123A`), and Zigbee2MQTT confirms the `FFZB1-SM-ECO` SKU is Zigbee.

## Automation Ideas

- Map each `RODRET` remote to a nearby Hue bulb group for on/off, dim, and scene cycling.
- Use `INSPELNING` power monitoring to detect appliance state changes and notify when a load starts or finishes.
- Use the Hue white bulbs as a dedicated hallway or bedroom group with adaptive lighting, bedtime shutdown, and low-brightness night scenes.
- Use one or more `INSPELNING` plugs as smart fail-safes for devices that should turn off when the house enters away mode.
- Use the remotes and bulbs together to create a physical "all lights off" exit routine near doors or bedrooms.
- Use `Aqara` motion sensors for hallway, bathroom, stair, and closet occupancy automations with restart-mode lighting.
- Use the Aqara/Xiaomi temperature sensors to build room-by-room humidity and temperature drift alerts for HVAC tuning.
- Use the Aqara/Xiaomi mini switches, cube controllers, `BILRESA`, and `SYMFONISK` remotes as scene, media, or shade controllers without touching the app.
- Use the Aqara and IKEA leak sensors under sinks, near the water heater, and behind toilets for faster water-loss detection.
- Combine the laundry `INSPELNING` plugs with the washer-door contact sensor to detect load completion, catch stuck running states, and trigger move-the-laundry reminders.
- Use the Ecolink `FireFighter` sensors to surface legacy smoke or CO alarms into Home Assistant notifications and alarm flows.
- Use `PARASOLL` contact sensors to pause HVAC when windows open, send door-left-open alerts, and trigger entry/exit lighting.
- Keep spare `AAA` batteries on hand so battery alerts for contact sensors and remotes can be cleared immediately without device downtime.
- Use `ESP32` boards as ESPHome BLE proxies or custom sensor nodes in weak-signal areas of the house.

## Update Rule

When more examples are provided, append rows here and keep the model names canonical. If a device can reasonably fit more than one Home Assistant domain, prefer the control surface that matches how it is actually used.

When a Zigbee2MQTT device is intentionally decommissioned, update this file in the same repo change: decrement the matching row in `Configured Battery Devices` or `Configured Zigbee2MQTT Devices`, increment the matching spare row in `Inventory`, and then re-check `Battery Planning` totals if the model uses replaceable cells.
