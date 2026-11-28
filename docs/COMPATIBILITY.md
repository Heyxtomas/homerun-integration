# Compatibility matrix

Status words used across the repository:

| Status | Meaning |
| --- | --- |
| **VERIFIED** | Exercised on the physical device listed below. |
| **EXPERIMENTAL** | Implemented or documented from the Tuya profile / captured frames, not yet reproduced on hardware. |
| **UNKNOWN** | Seen in traffic, semantics not understood. |
| **UNSUPPORTED** | Not available on the device or not implemented. |

## Devices

| Model | Status | Notes |
| --- | --- | --- |
| Philips HomeRun 2000 XU2000/10 | **VERIFIED** | Reference device (`192.168.0.91`, firmware reported by DP 5 / protocol 3.5). Local control, state, maintenance counters and the map decoder are exercised on it. |
| HomeRun 2000 other regional variants | **EXPERIMENTAL** | Same Tuya product profile is assumed; not tested. |
| HomeRun 3000 / 5000 / 7000 series, Aqua models | **UNSUPPORTED** | Different DP sets and map formats. They need their own captures before any claim. |

## Features on XU2000/10

| Feature | Status | Where |
| --- | --- | --- |
| Local Tuya 3.5 connection, polling, DP merging | VERIFIED | `device.py`, `coordinator.py` |
| Start / pause / stop / return to dock | VERIFIED | `vacuum.py`, services |
| Fan speed presets (gentle / normal / strong) | EXPERIMENTAL | mapping taken from the Tuya profile (DP 9) |
| Water level (DP 10) | EXPERIMENTAL | read from the profile, write path not exercised |
| Battery, fault code, cleaning time and area | VERIFIED | `sensor.py` (DP 6, 7, 8, 28) |
| Consumable lifetimes (side brush, roller, filter, mop) | VERIFIED | `sensor.py` (DP 17, 19, 21, 23) |
| Lifetime totals (area, runs, time) | VERIFIED | `sensor.py` (DP 29, 30, 31) |
| Map download and rendering (cloud) | VERIFIED | `map.py`, `image.py`; requires Tuya IoT keys |
| Room geometry from the map (area, centre) | VERIFIED | `map.room_geometry`, `rooms` attribute |
| Custom map background (screenshot upload) | VERIFIED | `floorplan.py`, `upload_floorplan` |
| Room-name mapping | VERIFIED | options flow, `CONF_ROOMS` |
| Room cleaning (`clean_rooms`, 0x51 templates) | **UNSUPPORTED** | Blocked: the robot has never emitted a `0x51` frame, and the captured `0x53` does not match the assumed block layout (see [PROTOCOL.md](PROTOCOL.md)). Building a template from it would be a guess, so no room frame is sent. |
| Room templates capture (`capture_templates`) | **EXPERIMENTAL** | Listening works (verified: 15 DP 15 packets, 45 frames in 90 s while cleaning), but nothing is extracted yet. |
| Zone cleaning / virtual walls | **UNSUPPORTED** | Frame format not captured yet; no command is ever sent. |
| Split / merge rooms | **UNSUPPORTED** | Same as zones. |
| Robot position, dock position, cleaning path on the map | **UNSUPPORTED** | DP 14 exists but its format is not understood. |
| Scheduling inside the integration | **UNSUPPORTED (by design)** | Use Home Assistant automations; the app's schedule is not read. |
| Cleaning history stored locally | **UNSUPPORTED** | Device totals are exposed; a local session history is not implemented yet. |

## What "verified" required

* a real command sent over the LAN and the robot's DP echo observed,
* or a value read from the robot and cross-checked against the official app,
* or the map decoder compared with the map the app shows for the same robot.

Anything that only came from the Tuya product profile stays **EXPERIMENTAL**
until someone reproduces it on hardware. The per-DP status is in
[DP_REGISTRY.md](DP_REGISTRY.md) and is also available at runtime through the
integration diagnostics.
