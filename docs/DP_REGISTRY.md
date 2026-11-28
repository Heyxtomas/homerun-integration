# DP registry — Philips HomeRun 2000 (XU2000/10)

Source of truth: `custom_components/philips_homerun/dp_registry.py`. A unit test
fails when a `DP_*` constant from `const.py` has no entry here, and the
diagnostics of the integration list DPs that the robot sends but the registry
does not know.

| Status | Meaning |
| --- | --- |
| VERIFIED | Read/written on the real robot. |
| EXPERIMENTAL | Taken from the Tuya product profile or captured frames, not reproduced yet. |
| UNKNOWN | DP exists in traffic, meaning not established. |

| DP | Key | Type | R/W | Unit | Status | Note |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `activate` | bool | rw | | VERIFIED | Starts cleaning in the mode from DP 4. |
| 2 | `pause` | bool | rw | | VERIFIED | Pauses cleaning, robot stays in place. |
| 3 | `charge` | bool | rw | | VERIFIED | Sends the robot back to the dock. |
| 4 | `command` | enum | rw | | VERIFIED | `smart`, `selectroom`, `chargego`. |
| 5 | `status` | enum | r | | VERIFIED | Drives `vacuum.activity` and the status sensor; values in `const.STATUS_VALUES`. |
| 6 | `clean_time` | int | r | min | VERIFIED | Duration of the current/last run. |
| 7 | `clean_area` | int | r | m² | VERIFIED | Area of the current/last run. |
| 8 | `battery` | int | r | % | VERIFIED | Battery level. |
| 9 | `fan_speed` | enum | rw | | EXPERIMENTAL | `gentle`/`normal`/`strong` mapping from the Tuya profile. |
| 10 | `water` | int | rw | level | EXPERIMENTAL | 0–3 from the profile; the room sequence carries water inside `0x51`. |
| 11 | `locate` | bool | rw | | EXPERIMENTAL | Blinks the robot; from the profile. |
| 14 | `path_data` | raw | r | | EXPERIMENTAL | Cleaning path binary; format unknown, never sent to diagnostics. |
| 15 | `command_trans` | raw | rw | | VERIFIED | `AA 00 LEN CMD … CS` frames (`0x27`, `0x39`, `0x51`, `0x53`) — see [PROTOCOL.md](PROTOCOL.md). |
| 16 | `fetch_request` | raw | rw | | UNKNOWN | Exists in the profile; meaning and format not established, never sent. |
| 17 | `side_brush` | int | r | h | VERIFIED | Remaining side-brush lifetime. |
| 19 | `roll_brush` | int | r | h | VERIFIED | Remaining roller-brush lifetime. |
| 21 | `filter` | int | r | h | VERIFIED | Remaining filter lifetime. |
| 23 | `dust_cloth` | int | r | min | VERIFIED | Remaining mop lifetime. |
| 28 | `fault` | int | r | | VERIFIED | `0` = no fault; individual codes are only passed through. |
| 29 | `total_area` | int | r | m² | VERIFIED | Cumulative cleaned area reported by the robot. |
| 30 | `total_count` | int | r | | VERIFIED | Cumulative number of runs. |
| 31 | `total_time` | int | r | min | VERIFIED | Cumulative cleaning time. |
| 39 | `custom_room` | string | r | | EXPERIMENTAL | Selected rooms; format not verified. |
| 40 | `mop_installed` | bool | r | | EXPERIMENTAL | Mop presence, from the profile. |
| 41 | `cleaning_mode` | enum | rw | | UNKNOWN | Values unknown; not read or written by the integration. |

## Rules

* A new DP is added here **before** it is used in code.
* No entry is promoted to VERIFIED without a hardware observation; the note must
  say what was observed.
* Unknown semantics stay UNKNOWN even if the field name in the Tuya profile
  looks obvious.
