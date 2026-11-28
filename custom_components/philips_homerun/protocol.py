"""Surový protokol HomeRun 2000 (Tuya 3.5) — rámce na DP 15.

Robot používá na DP 15 (``command_trans``) vlastní binární rámce ``AA 00 LEN ... CS``:

* ``0x51`` konfigurace místností — 10bajtové bloky, z nich se staví šablona místnosti
* ``0x53`` report stavu místností — 12bajtové bloky (stejná data + stav)
* ``0x27`` objednávka místností — pořadí, v jakém je má robot uklidit

Šablona místnosti je hotový 0x51 rámec pro jednu místnost; před odesláním se v něm
jen přepíše počet průchodů, výkon a voda a dopočítá se checksum.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Iterator

# Konstanty, které robot očekává před každou sekvencí příkazů.
WAKE = "qgAGTQE7msoD8A=="
SYNC = "qgACVwFYqgADVQEAVqoAAzkBADqqAAMTAQAUqgADUwEAVA=="

CMD_ROOM_CONFIG = 0x51
CMD_ROOM_REPORT = 0x53
CMD_ROOM_ORDER = 0x27
CMD_ROOM_GEOMETRY = 0x39

FRAME_HEADER = 0xAA


def checksum(data: bytes) -> int:
    """Součet bajtů modulo 256 — poslední bajt rámce."""
    return sum(data) & 0xFF


def frame(command: int, payload: bytes | bytearray | list[int] = ()) -> bytes:
    """Postaví rámec ``AA 00 LEN CMD ... CS``."""
    data = bytes([command]) + bytes(payload)
    return bytes([FRAME_HEADER, 0x00, len(data)]) + data + bytes([checksum(data)])


def iter_frames(raw: bytes) -> Iterator[tuple[int, bytes]]:
    """Projde surová data a vrátí ``(cmd, frame)`` pro každý platný rámec."""
    i = 0
    while i < len(raw):
        if raw[i] != FRAME_HEADER or i + 3 >= len(raw):
            i += 1
            continue
        length = (raw[i + 1] << 8) | raw[i + 2]
        end = i + 3 + length
        if end > len(raw):
            i += 1
            continue
        yield raw[i + 3], raw[i:end]
        i = end


def extract_templates(raw: bytes) -> dict[str, str]:
    """Vytáhne šablony místností z rámců 0x51 a 0x53."""
    templates: dict[str, str] = {}
    for command, block_frame in iter_frames(raw):
        if len(block_frame) < 6:
            continue
        room_count = block_frame[5]
        if command == CMD_ROOM_CONFIG:
            size = 10
        elif command == CMD_ROOM_REPORT:
            size = 12
        else:
            continue
        for index in range(room_count):
            start = 6 + index * size
            block = block_frame[start : start + size]
            if len(block) < size:
                break
            if block[1] != 0x05 or block[2] != 0x00:
                continue
            # Z 0x53 bereme prvních 8 bajtů a doplníme 01 00 na 10bajtový blok 0x51.
            room_block = block[:8] + bytes([0x01, 0x00]) if size == 12 else block
            payload = bytes([CMD_ROOM_CONFIG, 0x01, 0x01]) + room_block
            templates[str(block[0])] = (
                bytes([FRAME_HEADER, 0x00, len(payload)]) + payload + bytes([checksum(payload)])
            ).hex()
    return templates


def decode_dp15(value: object) -> bytes:
    """DP 15 může dorazit jako base64 string, hex string nebo bytes."""
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if not isinstance(value, str):
        return b""
    text = value.strip()
    compact = text.replace(" ", "")
    if (
        compact
        and len(compact) % 2 == 0
        and re.fullmatch(r"[0-9a-fA-F]+", compact)
        and compact.lower().startswith("aa")
    ):
        return bytes.fromhex(compact)
    try:
        return base64.b64decode(text, validate=False)
    except (ValueError, TypeError):
        return b""


def build_room_frame(
    template_hex: str,
    *,
    passes: int | None = None,
    suction: int | None = None,
    water: int | None = None,
) -> bytes:
    """Vezme uloženou šablonu a přepíše průchody / výkon / vodu, checksum přepočítá."""
    frame_bytes = bytearray(bytes.fromhex(template_hex.replace(" ", "")))
    try:
        idx = frame_bytes.index(b"\x05\x00", 3)
    except ValueError as err:
        raise ValueError(f"Šablona nemá očekávanou strukturu: {template_hex}") from err
    if len(frame_bytes) < idx + 7:
        raise ValueError(f"Šablona je krátká: {template_hex}")
    if passes and passes != 1:
        frame_bytes[idx + 4] = passes
    if suction is not None:
        frame_bytes[idx + 5] = suction
    if water is not None:
        frame_bytes[idx + 6] = water
    frame_bytes[-1] = checksum(bytes(frame_bytes[3:-1]))
    return bytes(frame_bytes)


def order_frame(rooms: list[int]) -> bytes:
    """Rámec 0x27 — pořadí úklidu místností."""
    return frame(CMD_ROOM_ORDER, [0x01, len(rooms)] + list(rooms))


def build_room_sequence(
    room_ids: list[int],
    templates: dict[str, str],
    *,
    suction: int | None = None,
    water: int | None = None,
    passes: int | None = None,
) -> list[str]:
    """Poskládá base64 payloady pro DP 15 včetně wake/sync a objednávky."""
    missing = [str(room) for room in room_ids if str(room) not in templates]
    if missing:
        raise ValueError(
            "Chybí šablona pro místnosti " + ", ".join(missing) + " — spusťte zachycení šablon."
        )
    payloads = [WAKE, SYNC]
    for room_id in room_ids:
        payloads.append(
            base64.b64encode(
                build_room_frame(
                    templates[str(room_id)], passes=passes, suction=suction, water=water
                )
            ).decode()
        )
    payloads.append(base64.b64encode(order_frame(room_ids)).decode())
    return payloads


def geometry_frames(dps: dict) -> list[bytes]:
    """Vrátí rámce 0x39 (geometrie místností) z posledního DP 15 payloadu."""
    raw = decode_dp15(dps.get("15"))
    return [block_frame for command, block_frame in iter_frames(raw) if command == CMD_ROOM_GEOMETRY]
