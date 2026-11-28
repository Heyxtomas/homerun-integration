"""Mapa z Tuya cloudu: stažení ``app_map`` a vykreslení na PNG.

Formát mapového souboru (ověřeno na HomeRun 2000):

* hlavička 24 B = 12 × big-endian uint16, kde [2] = šířka, [3] = výška,
  [6] = rozlišení v cm, [11] = délka LZ4 bloku
* dál LZ4 blok: ``width × height`` bajtů gridu + sekce s místnostmi

Pole [10] hlavičky vypadá jako velikost po dekompresi, ale u novějších map
neodpovídá (bývá menší než samotný grid), takže se podle něj nedekóduje —
velikost gridu se bere z rozměrů a zbytek je sekce s místnostmi.

Hodnoty gridu: 0xFF pozadí, 0xF9 zeď, 0xF4 volná plocha,
0x00/0x04/0x08/0x0C/0x10 = místnosti.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import logging
import struct
import time

import requests

from .const import REGIONS

_LOGGER = logging.getLogger(__name__)

BACKGROUND = (245, 245, 245)
WALL = (80, 80, 80)
FREE = (215, 222, 230)
UNKNOWN = (200, 195, 190)
ROOM_CELLS = (0x00, 0x04, 0x08, 0x0C, 0x10)
ROOM_COLORS = (
    (255, 210, 175),
    (200, 185, 240),
    (245, 185, 205),
    (210, 185, 245),
    (170, 195, 240),
)
CELL_TO_ROOM = {value: index for index, value in enumerate(ROOM_CELLS)}


# ── cloud ──────────────────────────────────────────────────────────────────
def _sign(client_id: str, client_secret: str, method: str, path: str, token: str = "") -> dict:
    ts = str(int(time.time() * 1000))
    body_hash = hashlib.sha256(b"").hexdigest()
    string_to_sign = "\n".join([method, body_hash, "", path])
    message = client_id + (token or "") + ts + string_to_sign
    signature = hmac.new(
        client_secret.encode(), message.encode(), digestmod=hashlib.sha256
    ).hexdigest().upper()
    return {
        "client_id": client_id,
        "sign": signature,
        "t": ts,
        "sign_method": "HMAC-SHA256",
        "access_token": token or "",
    }


def _token(client_id: str, client_secret: str, base: str) -> str:
    path = "/v1.0/token?grant_type=1"
    response = requests.get(
        base + path, headers=_sign(client_id, client_secret, "GET", path), timeout=15
    ).json()
    if not response.get("success"):
        raise RuntimeError(f"Tuya token error: {response.get('msg') or response}")
    return response["result"]["access_token"]


def fetch_layout(
    device_id: str,
    client_id: str,
    client_secret: str,
    region: str = "eu",
) -> bytes | None:
    """Stáhne binární půdorys (``app_map``) z cloudu."""
    base = REGIONS.get(region, REGIONS["eu"])
    token = _token(client_id, client_secret, base)

    def api_get(path: str) -> dict:
        return requests.get(
            base + path, headers=_sign(client_id, client_secret, "GET", path, token), timeout=20
        ).json()

    realtime = api_get(f"/v1.0/users/sweepers/file/{device_id}/realtime-map")
    if realtime.get("success") and realtime.get("result"):
        for entry in realtime["result"]:
            if entry.get("map_type") == 0 and entry.get("map_url"):
                return requests.get(entry["map_url"], timeout=30).content

    listing = api_get(f"/v1.0/users/sweepers/file/{device_id}/list?file_type=pic&page_no=1&page_size=1")
    datas = (listing.get("result") or {}).get("datas") or []
    if not datas:
        return None
    download = api_get(f"/v1.0/users/sweepers/file/{device_id}/download?id={datas[0]['id']}")
    url = (download.get("result") or {}).get("app_map")
    if not url:
        return None
    return requests.get(url, timeout=30).content


# ── dekódování ─────────────────────────────────────────────────────────────
def lz4_block_decompress(data: bytes, uncompressed_size: int = 0) -> bytes:
    """Rozbalí LZ4 blok čistě v Pythonu (bez nativní knihovny).

    Home Assistant běží na Pythonu 3.14, pro který zatím nejsou wheels `lz4`,
    takže se dekodér musí obejít i bez něj.
    """
    out = bytearray()
    index = 0
    length = len(data)
    while index < length:
        token = data[index]
        index += 1

        literals = token >> 4
        if literals == 15:
            while index < length:
                extra = data[index]
                index += 1
                literals += extra
                if extra != 255:
                    break
        if literals:
            out += data[index : index + literals]
            index += literals

        if index >= length:
            break
        if index + 2 > length:
            raise ValueError("LZ4 blok je poškozený (chybí offset)")

        offset = data[index] | (data[index + 1] << 8)
        index += 2
        if offset == 0 or offset > len(out):
            raise ValueError(f"LZ4 blok má neplatný offset {offset}")

        match = token & 0x0F
        if match == 15:
            while index < length:
                extra = data[index]
                index += 1
                match += extra
                if extra != 255:
                    break
        match += 4

        start = len(out) - offset
        if offset >= match:
            out += out[start : start + match]
        else:
            for position in range(match):
                out.append(out[start + position])

    if uncompressed_size and len(out) != uncompressed_size:
        raise ValueError(
            f"LZ4 blok má {len(out)} B, čekáno {uncompressed_size}"
        )
    return bytes(out)


def _decompress(blob: bytes, size: int = 0) -> bytes:
    """Rozbalí LZ4 blok pure-Python dekodérem.

    ``size`` je jen volitelná kontrola; výsledná velikost není v hlavičce
    spolehlivě uložená, protože za gridem následuje ještě sekce s místnostmi.
    """
    return lz4_block_decompress(blob, size)


def decode(raw: bytes) -> tuple[bytes, int, int, bytes]:
    """Vrátí ``(grid, width, height, room_section)``."""
    if len(raw) < 24:
        raise ValueError("Mapový soubor je příliš krátký")
    fields = [struct.unpack(">H", raw[i : i + 2])[0] for i in range(0, 24, 2)]
    width, height = fields[2], fields[3]
    compressed = fields[11]
    if not width or not height:
        raise ValueError(f"Neplatné rozměry mapy {width}×{height}")
    area = width * height
    blob = raw[24 : 24 + compressed]
    decoded = _decompress(blob)
    grid = decoded[:area]
    if len(grid) < area:
        raise ValueError(f"Grid má {len(grid)} B, čekáno {area}")
    return grid, width, height, decoded[area:]


def room_names(section: bytes) -> dict[int, str]:
    """Poskládá jména místností (délkově prefixované ASCII stringy)."""
    names: dict[int, str] = {}
    index = 0
    while index < len(section):
        length = section[index]
        if 3 <= length <= 40 and index + length < len(section):
            candidate = section[index + 1 : index + 1 + length]
            if all(32 <= byte < 127 for byte in candidate):
                names[len(names)] = candidate.decode("ascii").strip()
                index += 1 + length
                continue
        index += 1
    return names


def header_fields(raw: bytes) -> list[int]:
    """Dvanáct ``uint16`` hodnot hlavičky mapového souboru."""
    if len(raw) < 24:
        raise ValueError("Mapový soubor je příliš krátký")
    return [struct.unpack(">H", raw[i : i + 2])[0] for i in range(0, 24, 2)]


def map_info(raw: bytes) -> dict[str, int]:
    """Rozměry mapy a rozlišení jedné buňky v centimetrech."""
    fields = header_fields(raw)
    return {
        "width": fields[2],
        "height": fields[3],
        "cell_cm": fields[6],
        "compressed": fields[11],
    }


def room_geometry(raw: bytes) -> dict[int, dict[str, object]]:
    """Spočítá geometrii místností z mapy — podklad pro klikací mapu v HA.

    Vrací pro každou místnost počet buněk, plochu v m², rámeček v buňkách
i v procentech obrázku a střed v procentech (ten se používá pro umístění
    tlačítka/štítku na kartě).
    """
    grid, width, height, section = decode(raw)
    cell_cm = header_fields(raw)[6] or 5
    names = room_names(section)
    geometry: dict[int, dict[str, object]] = {}
    for value in ROOM_CELLS:
        index = CELL_TO_ROOM[value]
        cells = [(i % width, i // width) for i, cell in enumerate(grid) if cell == value]
        if not cells:
            continue
        xs = [x for x, _ in cells]
        ys = [y for _, y in cells]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        geometry[index] = {
            "name": names.get(index, ""),
            "cells": len(cells),
            "area_m2": round(len(cells) * (cell_cm / 100) ** 2, 1),
            "bbox_cells": {
                "x": min_x,
                "y": min_y,
                "w": max_x - min_x + 1,
                "h": max_y - min_y + 1,
            },
            "bbox_pct": {
                "x": round(min_x / width * 100, 1),
                "y": round(min_y / height * 100, 1),
                "w": round((max_x - min_x + 1) / width * 100, 1),
                "h": round((max_y - min_y + 1) / height * 100, 1),
            },
            "center_pct": {
                "x": round(sum(xs) / len(xs) / width * 100, 1),
                "y": round(sum(ys) / len(ys) / height * 100, 1),
            },
        }
    return geometry


def render_map(raw: bytes, scale: int = 4) -> bytes | None:
    """Převede mapový soubor na PNG."""
    from PIL import Image, ImageDraw

    grid, width, height, section = decode(raw)
    palette = [BACKGROUND] * 256
    palette[0xFF] = BACKGROUND
    palette[0xF9] = WALL
    palette[0xF4] = FREE
    for value, color in zip(ROOM_CELLS, ROOM_COLORS):
        palette[value] = color
    image = Image.new("RGB", (width, height))
    image.putdata([palette[value] for value in grid])
    image = image.resize((width * scale, height * scale), Image.NEAREST)

    names = room_names(section)
    if names:
        draw = ImageDraw.Draw(image)
        for index, name in names.items():
            if index >= len(ROOM_CELLS):
                break
            cells = [
                (position % width, position // width)
                for position, value in enumerate(grid)
                if value == ROOM_CELLS[index]
            ]
            if not cells:
                continue
            center_x = sum(x for x, _ in cells) // len(cells) * scale
            center_y = sum(y for _, y in cells) // len(cells) * scale
            draw.text((center_x, center_y), name, fill=(40, 40, 40), anchor="mm")

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
