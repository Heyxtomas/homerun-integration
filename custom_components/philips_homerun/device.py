"""Blocking tinytuya wrapper — všechny metody volá koordinátor v executoru."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

import tinytuya

from . import protocol
from .const import DP_COMMAND_TRANS

_LOGGER = logging.getLogger(__name__)


class HomerunDevice:
    """Jedno trvalé lokální spojení s robotem (protokol 3.5)."""

    def __init__(
        self,
        host: str,
        device_id: str,
        local_key: str,
        version: float = 3.5,
    ) -> None:
        self.host = host
        self.device_id = device_id
        self.local_key = local_key
        self.version = version
        self._lock = threading.Lock()
        self._device: tinytuya.OutletDevice | None = None
        # Poslední známé DP. Robot během úklidu posílá jen změněné hodnoty,
        # takže samotný paket nestačí — sléváme ho s tímto stavem.
        self._dps: dict[str, Any] = {}
        # Souhrn posledního naslouchání na DP 15 (počty paketů, chyb, reconnectů).
        self.last_capture: dict[str, Any] | None = None

    # ── spojení ────────────────────────────────────────────────────────────
    def _build(self, persistent: bool) -> tinytuya.OutletDevice:
        dev = tinytuya.OutletDevice(self.device_id, self.host, self.local_key)
        dev.set_version(self.version)
        dev.set_socketTimeout(6)
        dev.set_socketPersistent(persistent)
        return dev

    def _get_device(self) -> tinytuya.OutletDevice:
        if self._device is None:
            self._device = self._build(persistent=True)
            try:
                self._remember(self._device.status())
            except Exception as err:  # noqa: BLE001 — tinytuya hází kde co
                _LOGGER.debug("První spojení selhalo (%s), zkusím znovu", err)
        return self._device

    def _remember(self, packet: Any) -> None:
        """Uloží DPs z paketu do posledního známého stavu."""
        if isinstance(packet, dict) and isinstance(packet.get("dps"), dict):
            self._dps.update(packet["dps"])

    def _open_capture_device(self) -> tinytuya.OutletDevice:
        """Uvolní trvalé spojení a otevře vlastní pro naslouchání.

        Držet při naslouchání hlavní zámek by na minuty zablokovalo polling
        (a s ním celou integraci), proto se spojení jen krátce zavře a rámce
        poslouchá samostatné spojení. Polling se mezitím přeskakuje
        (``HomerunCoordinator.capturing``).
        """
        with self._lock:
            self.close()
        return self._build(persistent=True)

    def close(self) -> None:
        if self._device is not None:
            try:
                self._device.close()
            except Exception:  # noqa: BLE001
                pass
            self._device = None

    # ── čtení ──────────────────────────────────────────────────────────────
    def status(self) -> dict[str, Any]:
        """Vrátí DPs robota; při chybě spojení se jednou zkusí znovu."""
        with self._lock:
            for attempt in (1, 2):
                try:
                    data = self._get_device().status()
                    if isinstance(data, dict) and isinstance(data.get("dps"), dict):
                        self._remember(data)
                        return dict(self._dps)
                    _LOGGER.debug("Neočekávaná odpověď robota: %s", data)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug("status() pokus %s selhal: %s", attempt, err)
                self.close()
            raise ConnectionError("Robot neodpověděl na dotaz stavu")

    # ── zápis ──────────────────────────────────────────────────────────────
    def set_values(self, values: dict[str, Any]) -> None:
        with self._lock:
            dev = self._get_device()
            try:
                result = dev.set_multiple_values(values)
            except Exception as err:  # noqa: BLE001
                self.close()
                raise ConnectionError(f"Nastavení DP selhalo: {err}") from err
            if isinstance(result, dict) and result.get("Error"):
                raise ConnectionError(f"Robot odmítl DP {values}: {result}")
            self._remember(result)

    def send_trans(self, payload_b64: str) -> None:
        with self._lock:
            dev = self._get_device()
            try:
                result = dev.set_value(DP_COMMAND_TRANS, payload_b64)
            except Exception as err:  # noqa: BLE001
                self.close()
                raise ConnectionError(f"Odeslání DP15 selhalo: {err}") from err
            if isinstance(result, dict) and result.get("Error"):
                raise ConnectionError(f"Robot odmítl DP15: {result}")
            self._remember(result)

    # ── zachycení rámců ───────────────────────────────────────────────────
    def _start_listening(self, dev: tinytuya.OutletDevice) -> None:
        """Uvede spojení do stavu, kdy robot posílá rámce na DP 15."""
        dev.status()
        dev.set_value(DP_COMMAND_TRANS, protocol.WAKE)
        dev.set_value(DP_COMMAND_TRANS, protocol.SYNC)

    def _listen_dp15(
        self, seconds: float, handle: Callable[[int, bytes], None]
    ) -> dict[str, Any]:
        """Naslouchá DP 15 a každý rámec předá do ``handle(command, frame)``.

        Robot občas pošle payload, který tinytuya neumí rozparsovat
        (``Unexpected Payload from Device``, Err 904) — dřív naslouchání po
        půl minutě ukončil a rámce se ztratily. Teď se socket zavře, znovu
        otevře a naslouchá se dál až do vypršení času.
        """
        deadline = time.time() + seconds
        stats: dict[str, Any] = {
            "packets": 0,
            # Záměrně ne "frames" — dřív se tenhle počet přepsal se seznamem
            # rámců v odpovědi služby a hex se ztratil.
            "frame_count": 0,
            "errors": 0,
            "reconnects": 0,
            "seconds": round(seconds, 1),
        }
        dev = self._open_capture_device()
        try:
            try:
                self._start_listening(dev)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Úvodní sekvence selhala: %s", err)
            while time.time() < deadline:
                try:
                    packet = dev.receive()
                except Exception as err:  # noqa: BLE001
                    packet = {"Error": str(err)}
                if not packet:
                    continue
                if packet.get("Error"):
                    stats["errors"] += 1
                    _LOGGER.debug("receive() chyba: %s", packet)
                    try:
                        dev.close()
                    except Exception:  # noqa: BLE001
                        pass
                    if time.time() >= deadline:
                        break
                    dev = self._build(persistent=True)
                    stats["reconnects"] += 1
                    try:
                        self._start_listening(dev)
                    except Exception as err:  # noqa: BLE001
                        _LOGGER.debug("Obnovení naslouchání selhalo: %s", err)
                        time.sleep(0.5)
                    continue
                for dp, value in (packet.get("dps") or {}).items():
                    if str(dp) != str(DP_COMMAND_TRANS):
                        continue
                    raw = protocol.decode_dp15(value)
                    if not raw:
                        continue
                    stats["packets"] += 1
                    for command, block_frame in protocol.iter_frames(raw):
                        stats["frame_count"] += 1
                        handle(command, block_frame)
        finally:
            try:
                dev.close()
            except Exception:  # noqa: BLE001
                pass
        self.last_capture = stats
        _LOGGER.info(
            "Naslouchání DP 15 skončilo: %s paketů, %s rámců, %s chyb, %s reconnectů",
            stats["packets"],
            stats["frame_count"],
            stats["errors"],
            stats["reconnects"],
        )
        return stats

    def capture_frames(self, seconds: float) -> dict[str, Any]:
        """Poslouchá DP 15 a vrátí všechny rámce po typech (pro vývoj zón).

        Slouží k reverznímu inženýrství: když v appce otevřeš výběr místnosti
        nebo kreslení oblasti, robot pošle rámce, ze kterých jde odvodit
        formát pro úklid zón a rozdělení/sloučení místností.
        """
        frames: dict[str, list[str]] = {}

        def handle(command: int, block_frame: bytes) -> None:
            bucket = frames.setdefault(f"0x{command:02x}", [])
            hex_frame = block_frame.hex()
            if hex_frame not in bucket and len(bucket) < 40:
                bucket.append(hex_frame)

        stats = self._listen_dp15(seconds, handle)
        stats["kinds"] = {key: len(value) for key, value in frames.items()}
        self.last_capture = stats
        return {"frames": frames, "stats": stats}

    # ── zachycení šablon ───────────────────────────────────────────────────
    def capture_templates(self, seconds: float) -> dict[str, str]:
        """Poslouchá DP 15 a vytáhne z něj šablony místností (0x51/0x53)."""
        templates: dict[str, str] = {}

        def handle(command: int, block_frame: bytes) -> None:
            if command not in (protocol.CMD_ROOM_CONFIG, protocol.CMD_ROOM_REPORT):
                return
            fresh = protocol.extract_templates(block_frame)
            if fresh:
                templates.update(fresh)
                _LOGGER.debug("Zachyceny šablony: %s", sorted(fresh))

        self._listen_dp15(seconds, handle)
        if self.last_capture is not None:
            self.last_capture["templates"] = sorted(templates)
        return templates
