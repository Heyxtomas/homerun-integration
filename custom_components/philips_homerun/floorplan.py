"""Vlastní podklad mapy (screenshot půdorysu) — úložiště, kalibrace a URL.

Do ``/config/www`` se z tohohle projektu zapisovat nedá (na Umbrelu není SSH
ani SMB), ale integrace běží uvnitř Home Assistantu, takže si obrázek uloží
sama do ``.storage/philips_homerun/`` a vydá ho na stálé URL
``/api/philips_homerun/floorplan``. Mapová entita pak v atributu ``floorplan``
nese, že podklad existuje a jak je kalibrovaný; dashboard podle toho přepočítá
pozice dlaždic místností.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import logging
import os
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

FLOORPLAN_URL = f"/api/{DOMAIN}/floorplan"
CACHE_KEY = f"{DOMAIN}_floorplan"
DIR_NAME = ".storage/philips_homerun"
IMAGE_NAME = "floorplan.img"
META_NAME = "floorplan.json"
MAX_BYTES = 8 * 1024 * 1024


def _sniff(data: bytes) -> str | None:
    """Pozná formát obrázku podle hlavičky (bez závislosti na Pillow)."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"GIF8"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _image_size(data: bytes) -> dict[str, int] | None:
    """Rozměry obrázku — jen doplňková informace pro dashboard."""
    try:
        from PIL import Image  # pylint: disable=import-outside-toplevel

        with Image.open(io.BytesIO(data)) as image:
            return {"width": image.width, "height": image.height}
    except Exception:  # noqa: BLE001 - bez Pillow se jen nevyplní velikost
        return None


def _decode(value: str) -> bytes:
    """Přijme holé base64 i celý data URI (tak ho posílá prohlížeč)."""
    raw = value.strip()
    if raw.startswith("data:") and "," in raw:
        raw = raw.split(",", 1)[1]
    try:
        return base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as err:
        raise HomeAssistantError(f"Obrázek není platné base64: {err}") from err


def normalise_calibration(
    value: Any,
) -> list[dict[str, dict[str, float]]] | None:
    """Dva referenční body: poloha v obrázku ↔ poloha v mapě robota (v %)."""
    if value is None:
        return None
    points: list[dict[str, dict[str, float]]] = []
    for item in value:
        try:
            points.append(
                {
                    "image": {
                        "x": round(float(item["image"]["x"]), 2),
                        "y": round(float(item["image"]["y"]), 2),
                    },
                    "map": {
                        "x": round(float(item["map"]["x"]), 2),
                        "y": round(float(item["map"]["y"]), 2),
                    },
                }
            )
        except (KeyError, TypeError, ValueError) as err:
            raise HomeAssistantError(
                "Kalibrace musí být seznam bodů {image: {x, y}, map: {x, y}}."
            ) from err
    return points


def _paths(hass: HomeAssistant) -> tuple[str, str]:
    folder = hass.config.path(DIR_NAME)
    return folder, os.path.join(folder, IMAGE_NAME)


def _read_sync(hass: HomeAssistant) -> dict[str, Any]:
    """Načte obrázek a metadata z disku (prázdný záznam, když nic není)."""
    _, image_path = _paths(hass)
    meta_path = os.path.join(os.path.dirname(image_path), META_NAME)
    empty: dict[str, Any] = {"image": None, "meta": {}}
    try:
        with open(image_path, "rb") as file:
            image = file.read()
        with open(meta_path, encoding="utf-8") as file:
            meta = json.load(file)
    except (OSError, ValueError):
        return empty
    if not image or not isinstance(meta, dict):
        return empty
    return {"image": image, "meta": meta}


def _write_sync(hass: HomeAssistant, image: bytes, meta: dict[str, Any]) -> None:
    """Zapíše obrázek i metadata přes dočasné soubory (atomicky)."""
    folder, image_path = _paths(hass)
    os.makedirs(folder, exist_ok=True)
    tmp_image = f"{image_path}.tmp"
    with open(tmp_image, "wb") as file:
        file.write(image)
    os.replace(tmp_image, image_path)

    meta_path = os.path.join(folder, META_NAME)
    tmp_meta = f"{meta_path}.tmp"
    with open(tmp_meta, "w", encoding="utf-8") as file:
        json.dump(meta, file, ensure_ascii=False, indent=2)
    os.replace(tmp_meta, meta_path)


def _remove_sync(hass: HomeAssistant) -> None:
    folder, image_path = _paths(hass)
    for path in (image_path, os.path.join(folder, META_NAME)):
        try:
            os.remove(path)
        except OSError:
            pass


async def async_load(hass: HomeAssistant) -> None:
    """Načte podklad při startu, aby entita nemusela sahat na disk."""
    hass.data[CACHE_KEY] = await hass.async_add_executor_job(_read_sync, hass)


async def async_save(
    hass: HomeAssistant,
    *,
    image: str | None,
    calibration: list[dict[str, Any]] | None,
    source: str | None,
) -> dict[str, Any] | None:
    """Uloží nahraný obrázek a/nebo jen kalibraci k už nahranému obrázku."""
    record = hass.data.get(CACHE_KEY) or await hass.async_add_executor_job(
        _read_sync, hass
    )
    meta: dict[str, Any] = dict(record.get("meta") or {})
    binary: bytes | None = record.get("image")

    if image is not None:
        binary = _decode(image)
        if len(binary) > MAX_BYTES:
            raise HomeAssistantError(
                f"Obrázek je moc velký ({len(binary)} B, limit {MAX_BYTES} B)."
            )
        content_type = _sniff(binary)
        if content_type is None:
            raise HomeAssistantError("Podporované jsou PNG, JPEG, WebP a GIF.")
        meta["content_type"] = content_type
        meta["bytes"] = len(binary)
        meta["size"] = _image_size(binary)

    if binary is None:
        raise HomeAssistantError(
            "Nejdřív nahraj obrázek podkladu (image) — kalibrace sama nestačí."
        )

    if calibration is not None:
        meta["calibration"] = normalise_calibration(calibration) or []
    if source is not None:
        meta["source"] = source
    meta["uploaded_at"] = dt_util.utcnow().isoformat()

    await hass.async_add_executor_job(_write_sync, hass, binary, meta)
    hass.data[CACHE_KEY] = {"image": binary, "meta": meta}
    _LOGGER.info(
        "Podklad mapy uložen (%s B, kalibrace %s bodů)",
        len(binary),
        len(meta.get("calibration") or []),
    )
    return floorplan_info(hass)


async def async_remove(hass: HomeAssistant) -> None:
    """Smaže vlastní podklad; mapa se vrací k PNG z robota."""
    await hass.async_add_executor_job(_remove_sync, hass)
    hass.data[CACHE_KEY] = {"image": None, "meta": {}}
    _LOGGER.info("Podklad mapy odebrán")


def floorplan_info(hass: HomeAssistant) -> dict[str, Any] | None:
    """Atributy pro mapovou entitu (``None`` = karta kreslí mapu robota)."""
    record = hass.data.get(CACHE_KEY) or {}
    image = record.get("image")
    meta = record.get("meta") or {}
    if not image:
        return None
    return {
        "image_url": FLOORPLAN_URL,
        "uploaded_at": meta.get("uploaded_at"),
        "size": meta.get("size"),
        "source": meta.get("source"),
        "calibration": meta.get("calibration") or [],
        "bytes": len(image),
    }


async def async_image(hass: HomeAssistant) -> tuple[bytes, str] | None:
    """Obrázek a jeho content type pro HTTP view."""
    record = hass.data.get(CACHE_KEY)
    if record is None:
        record = await hass.async_add_executor_job(_read_sync, hass)
        hass.data[CACHE_KEY] = record
    image = record.get("image")
    if not image:
        return None
    meta = record.get("meta") or {}
    return image, str(meta.get("content_type") or _sniff(image) or "image/png")
