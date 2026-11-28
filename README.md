# Philips HomeRun 2000 — Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.11%2B-41BDF5.svg)](https://www.home-assistant.io)
[![Validate](https://github.com/Heyxtomas/homerun-integration/actions/workflows/validate.yml/badge.svg)](https://github.com/Heyxtomas/homerun-integration/actions/workflows/validate.yml)
[![GitHub Release](https://img.shields.io/github/v/release/Heyxtomas/homerun-integration?display_name=tag)](https://github.com/Heyxtomas/homerun-integration/releases)
[![License](https://img.shields.io/github/license/Heyxtomas/homerun-integration)](LICENSE)

A local integration for the **Philips HomeRun 2000 (XU2000)** robot vacuum. Control,
state, sensors and per-room cleaning all run entirely over your LAN using the Tuya
3.5 protocol. The cloud is used **only for the map**, and only when you provide your
own Tuya IoT credentials.

> **Status:** 0.2.0 — the integration runs locally; the map is downloaded from the
> cloud. Room templates are learned from the robot's own frames (see
> [Room templates](#room-templates)). The map decoder is verified on synthetic
> data, not yet on a real map file from the robot.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Entities](#entities)
- [Services](#services)
- [Automation examples](#automation-examples)
- [Map](#map)
- [Room templates](#room-templates)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)
- [Development](#development)
- [License](#license)

## Features

| Feature | Source | Notes |
| --- | --- | --- |
| Start, pause, stop, return to dock, locate | local (DP 1–4, 11) | |
| Fan speed `low` / `medium` / `high` | local (DP 9) | |
| Sensors: status, battery, cleaning time and area, consumable lifetimes, faults | local | 12 sensors, all from DPs |
| Per-room cleaning | local (DP 15) | requires room templates |
| Room template capture | local | `capture_templates` service |
| Map as PNG | cloud (optional) | refreshed 2 minutes after docking |
| Diagnostics without secrets | local | *Settings → Devices → ⋮ → Download diagnostics* |

The integration is `local_polling` (15 s) and uses a `DataUpdateCoordinator`; when
the robot is unreachable its entities become `unavailable` and recover on their own.

## Requirements

- Home Assistant **2024.11** or newer (uses `ConfigFlowResult`, `runtime_data`,
  `OptionsFlow.config_entry`).
- A HomeRun 2000 with its **local key** (Tuya protocol 3.5).
- Optionally a Tuya IoT project (Access ID + Secret) for the map.
- The robot only allows a limited number of local connections — do **not** run this
  integration at the same time as `tuya_local` or `tuya-vacuum-local` for the same device.

## Installation

### Marketplace (Home Assistant 2026.11 and newer)

HACS was folded into the built-in Marketplace in 2026.11; it uses the same catalog
and the same `hacs.json`.

1. *Settings → **Marketplace***.
2. Search for **Philips HomeRun 2000** → **Install** → pick the release → **Install**.
3. Restart Home Assistant when the Marketplace asks for it.
4. *Settings → Devices & services → Add integration → Philips HomeRun 2000*.

If the repository is not in the catalog yet: *Marketplace → ⋮ → **Add custom
repository***, URL `https://github.com/Heyxtomas/homerun-integration`, category
**Integration**.

### HACS (Home Assistant older than 2026.11)

1. HACS → *Integrations* → ⋮ → **Custom repositories**.
2. URL `https://github.com/Heyxtomas/homerun-integration`, category **Integration**.
3. Install **Philips HomeRun 2000** and restart Home Assistant.
4. *Settings → Devices & services → Add integration → Philips HomeRun 2000*.

### Manual

Copy `custom_components/philips_homerun` into `<config>/custom_components/` and
restart Home Assistant.

## Configuration

### Adding the robot

| Field | Meaning |
| --- | --- |
| IP address | The robot's LAN address (a DHCP reservation is recommended). |
| Device ID | Tuya device ID; also used as the unique ID of the entry. |
| Local key | Key from the Tuya IoT platform (`iot-03` → *Device details*) or from the app's QR login. |
| Protocol version | `3.5` (default). |

The form connects to the robot and reads its DPs before saving, so a wrong IP, key
or protocol version shows up as `cannot_connect` / `timeout`.

To change the IP or key: *Devices & services → Philips HomeRun 2000 → ⋮ →
Reconfigure*. If the robot stops accepting the stored key, Home Assistant offers
re-authentication by itself.

### Options

| Option | Meaning |
| --- | --- |
| Rooms | `ID=Name` pairs, e.g. `0=Living room, 1=Kitchen, 2=Bedroom`. IDs come from the Philips app. |
| Tuya Access ID / Secret | Optional, map only. |
| Cloud region | `eu`, `us`, `cn` or `in`. |

Without cloud credentials everything still works; only the `image` entity with the
map is missing.

## Entities

Entity IDs are derived from the device name (e.g. `HomeRun 192.168.0.91`), so yours
may differ — rename them in the UI if you like.

| Platform | Entity | Description |
| --- | --- | --- |
| `vacuum` | `<device>` | Start, pause, stop, dock, fan speed, `send_command` |
| `sensor` | `..._status` | Robot status as a translated enum |
| `sensor` | `..._battery` | Battery in % |
| `sensor` | `..._cleaning_time`, `..._cleaned_area` | Last run |
| `sensor` | `..._cleaning_runs`, `..._total_cleaning_time`, `..._total_cleaned_area` | Lifetime totals |
| `sensor` | `..._*_lifetime` | Side brush, roller brush, filter, mop |
| `sensor` | `..._fault_code` | DP 28 |
| `image` | `..._map` | PNG map (`image_last_updated` changes on every download) |

The vacuum also exposes the attributes `status`, `mode`, `clean_time`,
`clean_area`, `fault`, `custom_room`, `rooms`, `room_templates` and
`missing_templates`.

## Services

| Service | Description |
| --- | --- |
| `philips_homerun.clean_rooms` | Sends the stored templates for the selected rooms and starts cleaning. |
| `philips_homerun.capture_templates` | Listens to DP 15 and stores room templates. Returns the new room IDs. |
| `philips_homerun.refresh_map` | Downloads the map from the cloud. |
| `philips_homerun.upload_floorplan` | Stores a custom map background (screenshot) and its calibration. |
| `philips_homerun.remove_floorplan` | Deletes the custom map background. |

All services accept an optional `device_id` (when you have more than one robot);
`clean_rooms` also takes `suction` (1–4), `water` (0–3) and `passes` (1–3).

```yaml
service: philips_homerun.clean_rooms
data:
  rooms: [0, 3]
  suction: 3
  water: 1
  passes: 1
```

```yaml
service: philips_homerun.capture_templates
data:
  duration: 300
response_variable: captured
```

The same commands are available through `vacuum.send_command`:

```yaml
service: vacuum.send_command
target:
  entity_id: vacuum.homerun_192_168_0_91
data:
  command: clean_rooms
  params:
    rooms: [0]
    suction: 2
```

Supported commands: `clean_rooms`, `clean_room_by_name` (`name: Kitchen`),
`capture_templates` (`duration`), `refresh_map`.

## Automation examples

Refresh the map after every run (the integration already does this 2 minutes after
docking; this is a safety net):

```yaml
automation:
  - alias: HomeRun – refresh map after cleaning
    triggers:
      - trigger: state
        entity_id: vacuum.homerun_192_168_0_91
        from: cleaning
        to: docked
        for: "00:02:00"
    actions:
      - action: philips_homerun.refresh_map
```

Clean the kitchen at noon when nobody is home:

```yaml
  - alias: HomeRun – kitchen at noon
    triggers:
      - trigger: time
        at: "12:00:00"
    conditions:
      - condition: state
        entity_id: person.resident
        state: not_home
    actions:
      - action: philips_homerun.clean_rooms
        data:
          rooms: [1]
          suction: 2
          water: 0
```

## Map

`image.<device>_map` is downloaded:

- when the integration starts,
- 2 minutes after the `cleaning → docked` transition (same as the Philips app),
- via the `philips_homerun.refresh_map` service.

Every download updates `image_last_updated`, so the dashboard card refreshes by
itself — no cache-buster in the URL.

The map is read from the cloud (`realtime-map`, falling back to `list` +
`download`), then decoded: 24-byte header, LZ4 block (the decoder falls back to pure
Python when the `lz4` wheel is not available, so no native dependency is required),
palette `0xFF` background,
`0xF9` wall, `0xF4` free floor, `0x00/0x04/0x08/0x0C/0x10` rooms. If Tuya does not
return a map, the integration only logs a warning and the entity stays without an
image.

### Custom map background (screenshot)

`/config/www` does not have to be writable: `philips_homerun.upload_floorplan`
stores the picture inside the integration (`.storage/philips_homerun/`) and
serves it on the stable URL `/api/philips_homerun/floorplan` (auth, `no-store`).
The map entity publishes it as the `floorplan` attribute — `image_url`, `size`,
`source` and `calibration` — so a dashboard can switch its `picture-elements`
background without touching the robot.

Upload a screenshot (PNG, JPEG, WebP or GIF, up to 8 MB) together with the
calibration: two reference points that say where a room sits in the picture
versus in the robot map, both in percent. Without calibration the picture is
used 1:1, which fits a cropped screenshot of the robot map.

```yaml
service: philips_homerun.upload_floorplan
data:
  image: "data:image/png;base64,iVBORw0KGgo…"   # base64 or a full data URI
  calibration:
    - image: {x: 18, y: 42}      # Bathroom centre on the screenshot
      map: {x: 42.1, y: 26.1}    # Bathroom centre in the robot map
    - image: {x: 74, y: 63}      # Hallway centre on the screenshot
      map: {x: 70.9, y: 42.7}    # Hallway centre in the robot map
  source: "Tuya app screenshot"

# back to the PNG rendered from the robot map
service: philips_homerun.remove_floorplan
```

Room centres of the robot map are in the `rooms` attribute of the map entity
(`center_pct`), so the calibration only needs the positions in your picture.
`upload_floorplan` can also be called with `calibration` alone to re-calibrate
the already uploaded picture.

## Compatibility

| Model | Status |
| --- | --- |
| Philips HomeRun 2000 XU2000/10 | **VERIFIED** — reference device |
| Other HomeRun 2000 regional variants | **EXPERIMENTAL** — same Tuya profile assumed, untested |
| HomeRun 3000 / 5000 / 7000, Aqua | **UNSUPPORTED** — different DP sets and maps |

Feature-by-feature status (what is verified, experimental and unsupported) is
in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md). Nothing is claimed verified
without an observation on the robot itself.

## Documentation

| Document | Content |
| --- | --- |
| [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) | Model and feature matrix, what “verified” required |
| [docs/PROTOCOL.md](docs/PROTOCOL.md) | Tuya 3.5 transport, `AA 00 LEN CMD … CS` frames on DP 15, `0x27`/`0x39`/`0x51`/`0x53` |
| [docs/DP_REGISTRY.md](docs/DP_REGISTRY.md) | Every data point with type, access, unit and verification status |

The registry is also available at runtime: the integration diagnostics show
counts per status and list any DP the robot sends that is not documented yet.

Diagnostics entities are disabled by default except the connectivity sensor:
`binary_sensor.<device>_connection`, plus `sensor.<device>_last_error`,
`sensor.<device>_connection_failures` and `sensor.<device>_last_success`.

## Room templates

The robot sends proprietary frames on DP 15: `0x51` (room configuration), `0x53`
(room state report) and `0x27` (cleaning order). From `0x51`/`0x53` the integration
builds a "room template" — a ready-made frame in which the number of passes, fan
speed and water level are rewritten before sending. Without a template the robot
rejects a room cleaning request.

Templates only appear while the app works with rooms (cleaning a single room, editing
a room) — a whole-house cleaning does not send them. You can capture them:

* **automatically** — the integration stores templates whenever it sees them on DP 15;
* **manually** — `philips_homerun.capture_templates` listens for the given time
  (300 s by default); start a single-room cleaning in the app while it listens.

Missing templates are reported by the `missing_templates` attribute and in diagnostics.

> **Status (2026-11-28): blocked.** Capturing works — while the robot was cleaning,
> DP 15 delivered `0x39`, `0x49`, `0x4d`, `0x53`, `0x55` and `0x57` frames — but the
> robot has never emitted `0x51`, and the captured `0x53` payload does not match the
> 12-byte block layout this integration assumes. Until more captures explain the real
> format (see [docs/PROTOCOL.md](docs/PROTOCOL.md)), `clean_rooms` refuses to send a
> guessed frame and the room tiles stay on their “templates missing” explanation.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `cannot_connect` while adding | Check the IP (`ping`), the local key and protocol 3.5; the robot must be within Wi-Fi range. |
| Entities are `unavailable` | Something else holds the local connection — disable `tuya_local` / `tuya-vacuum-local` for this robot. |
| `missing_room_templates` | Run `capture_templates` and start a single-room cleaning in the app. |
| The map does not update | Without cloud credentials no map is downloaded; check the region and that your Tuya IoT project is still valid. |
| The map entity has no image | The robot has not uploaded a map yet, or the credentials are wrong — see the `philips_homerun` log. |

Integration log: *Settings → System → Logs*, filter `philips_homerun`.
Diagnostics: *Settings → Devices & services → Philips HomeRun 2000 → ⋮ → Download
diagnostics* (local key, secrets and templates are redacted).

## Limitations

* The robot allows only a limited number of local connections; the integration keeps one open.
* The map decoder is described above and tested on a synthetic file; a real
  `app_map` from your robot has not been verified yet.
* Without templates you cannot clean a specific room (whole-house cleaning always works).
* `stop` pauses the robot (DP 2) — the HomeRun has no separate "stop".

## Development

```bash
python3 tests/test_protocol.py   # offline tests for frames, templates and the map decoder
python3 -m pyflakes custom_components/philips_homerun
```

The tests need neither Home Assistant nor the robot. CI
(`.github/workflows/validate.yml`) runs `hassfest` and HACS validation on every push.

Layout:

```
custom_components/philips_homerun/
├── __init__.py        # setup, services, unload
├── config_flow.py     # config / reauth / reconfigure / options
├── coordinator.py     # polling, template learning, map scheduling
├── device.py          # tinytuya connection (blocking, in the executor)
├── protocol.py        # 0x51/0x53/0x27 frames, DP 15
├── map.py             # cloud download + decoding + PNG
├── entity.py          # shared entity base and DeviceInfo
├── vacuum.py sensor.py image.py
├── diagnostics.py quality_scale.yaml icons.json
└── brand/icon.png
```

## License

[MIT](LICENSE)
