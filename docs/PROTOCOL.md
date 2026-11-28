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

## Observed frames (XU2000/10, 2026-11-28)

Captured with `philips_homerun.capture_frames` while the robot was cleaning and
the official app had room selection open. These are raw, unedited payloads:

```
0x49  aa000b490101fb82fec0fd76fee8                     (14 B)
0x39  aa00813901070004ff42fee8ffc4fee8ffc4fd26ff42fd260204f8c6... (132 B)
0x4d  aa00074d01003b9acac9                               (10 B)
0x53  aa001b5301020602000000010003ffffffff0302000100010003ffffffff (30 B)
0x55  aa0003550100                                       (6 B)
0x57  aa000157                                           (4 B)
```

What the bytes show:

* **No checksum byte.** `LEN` counts `CMD` + payload, so the whole frame is
  `3 + LEN` bytes. The received `0x49` payload `01 01 fb 82 fe c0 fd 76 fe e8`
  has no trailing sum byte that matches the data, and `0x55`/`0x57` are exactly
  `3 + LEN` long. The builder in `protocol.frame()` appends a sum byte, which is
  therefore **unverified** — it has never been accepted by the robot for a real
  room frame yet.
* **`0x53` is not the 12-byte block layout we assumed.** The payload is 26 bytes
  (`01 02 06` followed by 23 bytes) and contains no `05 00` block markers, so
  `protocol.extract_templates` finds nothing in it. That is why zero templates
  were stored even though frames arrive.
* **`0x51` has never been observed.** The 10-byte block layout, the `05 00`
  marker and the `01 00` suffix used when converting `0x53` → `0x51` come from
  an earlier assumption; none of them is confirmed by the captures above.
* `0x39` is 129 bytes of payload with a `07 00 04` prefix — room geometry, exact
  field layout still unconfirmed.

Reproducing the captures: start the app on the room screen (or a single-room
clean), then run

```yaml
service: philips_homerun.capture_frames
data:
  duration: 120
response_variable: frames
```

The response contains `frames` (distinct hex frame per command byte) and
`capture` (packet/frame/error counters), so “robot sent nothing” and “frames were
lost” can be told apart.

### What is not known

* the meaning of the individual bytes inside `0x39` beyond the geometry values,
* the frame used for zone cleaning and for splitting/merging rooms — the robot
  did not send it while only the official app can trigger it,
* the contents of DP 14 (`path_data`),
* whether `WAKE` / `SYNC` are required for every command or only for room
  sequences,
* whether frames we send must be without the trailing checksum byte,
* the meaning of `0x49`, `0x4d`, `0x55` and `0x57`, which appear next to the
  room frames during cleaning.

Capturing those needs the official app open on the matching screen while
`philips_homerun.capture_frames` listens (30–3600 s). The service returns every
distinct frame per command byte so the format can be documented honestly.
