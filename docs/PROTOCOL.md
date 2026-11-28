# Protocol notes

Everything below was observed on a HomeRun 2000 XU2000/10 (Tuya protocol 3.5)
and is what the integration actually implements. Anything not listed here is
unknown — nothing is guessed.

## Transport

* Tuya 3.5 over TCP, port `6668`, AES-128-ECB with the `local_key` from the
  Tuya IoT platform (handled by `tinytuya`, see `device.py`).
* One persistent socket is kept for polling; it is closed and reopened when a
  request fails or before a capture session.
* Polling interval: 15 s (`UPDATE_INTERVAL`). The robot also pushes changed DPs;
  the integration merges every packet into the last known state, because during
  cleaning a packet only contains the DPs that changed.

## Data points

See [DP_REGISTRY.md](DP_REGISTRY.md). The registry in
`custom_components/philips_homerun/dp_registry.py` is the source of truth and a
unit test fails when a `DP_*` constant has no entry.

## Binary frames on DP 15

DP 15 (`command_trans`) carries base64 strings whose decoded payload is a
sequence of frames:

```
AA 00 LEN CMD <LEN bytes of data> CS
```

* `AA` — frame header (`FRAME_HEADER`).
* `LEN` — 16-bit big-endian length of `CMD` + data.
* `CMD` — command byte.
* `CS` — checksum: sum of `CMD` and the data bytes modulo 256.

Frames can be concatenated; `protocol.iter_frames` walks the buffer and skips
bytes that do not start a valid frame, so a corrupted block does not break the
rest of the stream.

### Known commands

| CMD | Name | Blocks | Used for |
| --- | --- | --- | --- |
| `0x27` | room order | list of room IDs | order in which rooms are cleaned |
| `0x39` | room geometry | 8-byte blocks | room bounding boxes (map work) |
| `0x51` | room configuration | 10-byte blocks | room template — the frame sent back to clean a room |
| `0x53` | room state report | 12-byte blocks | same data as `0x51` plus a state byte |

`0x53` blocks are converted to a `0x51` template by taking the first 8 bytes and
appending `01 00` (`protocol.extract_templates`).

### Template rewriting

A room template is a complete `0x51` frame for one room. Before sending,
`protocol.build_room_frame` rewrites passes, suction and water inside the
`05 00` block and recomputes the checksum. Room sequence
(`protocol.build_room_sequence`) is:

1. `WAKE` and `SYNC` (two fixed base64 payloads the robot expects before a
   sequence; their inner frames are not understood, they are replayed as-is),
2. one `0x51` frame per room,
3. a `0x27` frame with the room order.

### What is not known

* the meaning of the individual bytes inside `0x39` beyond the geometry values,
* the frame used for zone cleaning and for splitting/merging rooms — the robot
  did not send it while only the official app can trigger it,
* the contents of DP 14 (`path_data`),
* whether `WAKE` / `SYNC` are required for every command or only for room
  sequences.

Capturing those needs the official app open on the matching screen while
`philips_homerun.capture_frames` listens (30–3600 s). The service returns every
distinct frame per command byte so the format can be documented honestly.
