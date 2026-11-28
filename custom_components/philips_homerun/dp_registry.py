"""Centrální registry datových bodů (DP) robota HomeRun 2000.

Každý záznam říká, **odkud** význam DP pochází a **jak dobře** je ověřený:

``VERIFIED``
    Viděno na reálném XU2000/10 a integrace podle toho čte nebo zapisuje.
``EXPERIMENTAL``
    Přejaté z Tuya profilu / z rámců robota, ale chování nebylo reprodukováno
    na hardware. Integrace to smí použít, ale nesmí to vydávat za ověřené.
``UNKNOWN``
    DP v provozu existuje (je v datech robota), ale jeho význam není známý.

Registry je zdroj pravdy pro dokumentaci i pro diagnostiku: DP, který v datech
robota je a v registry chybí, se v diagnostice vypíše jako ``undocumented``.
Nic se tu nesmí domýšlet — když si nejsi jistý, je to ``EXPERIMENTAL`` nebo
``UNKNOWN`` a v ``note`` to musí být řečené.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Final


class Verification(str, Enum):
    """Jak dobře je význam DP ověřený."""

    VERIFIED = "verified"
    EXPERIMENTAL = "experimental"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class DpEntry:
    """Jeden datový bod robota."""

    dp: int
    key: str
    name: str
    type: str
    access: str  # "r" nebo "rw"
    verification: Verification
    note: str
    unit: str | None = None
    values: Mapping[str, str] = field(default_factory=dict)


def _status_values() -> dict[str, str]:
    """Hodnoty DP 5 popsané v ``const.STATUS_VALUES`` (anglické významy)."""
    return {
        "standby": "pohotovost",
        "smart": "úklid celého domu",
        "cleaning": "uklízí",
        "select_room": "úklid vybraných místností",
        "zone_clean": "úklid zóny",
        "part_clean": "úklid části",
        "paused": "pozastaveno",
        "goto_pos": "přesun na pozici",
        "pos_arrived": "na pozici",
        "pos_unarrive": "pozice nedosažitelná",
        "goto_charge": "návrat do stanice",
        "charging": "nabíjí se",
        "charge_done": "nabito",
        "sleep": "spí",
    }


DP_REGISTRY: Final[dict[int, DpEntry]] = {
    1: DpEntry(
        dp=1,
        key="activate",
        name="Spuštění úklidu",
        type="bool",
        access="rw",
        verification=Verification.VERIFIED,
        note="Zapíná úklid v režimu z DP 4 (smart / selectroom).",
    ),
    2: DpEntry(
        dp=2,
        key="pause",
        name="Pauza",
        type="bool",
        access="rw",
        verification=Verification.VERIFIED,
        note="Pozastaví úklid; robot zůstane na místě.",
    ),
    3: DpEntry(
        dp=3,
        key="charge",
        name="Návrat do stanice",
        type="bool",
        access="rw",
        verification=Verification.VERIFIED,
        note="Pošle robota do dokovací stanice.",
    ),
    4: DpEntry(
        dp=4,
        key="command",
        name="Režim úklidu",
        type="enum",
        access="rw",
        verification=Verification.VERIFIED,
        note="Režim, se kterým se má úklid spustit; selectroom vyžaduje šablony místností.",
        values={"smart": "celý dům", "selectroom": "vybrané místnosti", "chargego": "do stanice"},
    ),
    5: DpEntry(
        dp=5,
        key="status",
        name="Stav robota",
        type="enum",
        access="r",
        verification=Verification.VERIFIED,
        note="Řídí vacuum.activity i senzor status; hodnoty jsou v const.STATUS_VALUES.",
        values=_status_values(),
    ),
    6: DpEntry(
        dp=6,
        key="clean_time",
        name="Doba úklidu",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Minuty aktuálního (po dojezdu posledního) úklidu.",
        unit="min",
    ),
    7: DpEntry(
        dp=7,
        key="clean_area",
        name="Uklizená plocha",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Plocha aktuálního (po dojezdu posledního) úklidu.",
        unit="m²",
    ),
    8: DpEntry(
        dp=8,
        key="battery",
        name="Baterie",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Procenta nabití.",
        unit="%",
    ),
    9: DpEntry(
        dp=9,
        key="fan_speed",
        name="Výkon vysávání",
        type="enum",
        access="rw",
        verification=Verification.EXPERIMENTAL,
        note="Mapování gentle/normal/strong → low/medium/high je z Tuya profilu; zápis na hardware zatím neověřený.",
        values={"gentle": "tichý", "normal": "normální", "strong": "silný"},
    ),
    10: DpEntry(
        dp=10,
        key="water",
        name="Množství vody",
        type="int",
        access="rw",
        verification=Verification.EXPERIMENTAL,
        note="Formát 0–3 pochází z Tuya profilu; zápis přes integraci zatím neověřený, úklid místností posílá vodu v rámci 0x51.",
        unit="level",
    ),
    11: DpEntry(
        dp=11,
        key="locate",
        name="Nalezení robota",
        type="bool",
        access="rw",
        verification=Verification.EXPERIMENTAL,
        note="Rozblikání pro nalezení robota; z Tuya profilu.",
    ),
    14: DpEntry(
        dp=14,
        key="path_data",
        name="Data dráhy",
        type="raw",
        access="r",
        verification=Verification.EXPERIMENTAL,
        note="Binární data dráhy úklidu; formát nezdokumentovaný, do diagnostiky se neposílá.",
    ),
    15: DpEntry(
        dp=15,
        key="command_trans",
        name="Binární rámce",
        type="raw",
        access="rw",
        verification=Verification.VERIFIED,
        note="Rámce AA 00 LEN CMD … CS; 0x27 pořadí místností, 0x39 geometrie, 0x51 konfigurace, 0x53 report.",
    ),
    16: DpEntry(
        dp=16,
        key="fetch_request",
        name="Požadavek na data",
        type="raw",
        access="rw",
        verification=Verification.UNKNOWN,
        note="V Tuya profilu jako fetch_request; význam ani formát nejsou ověřené, integrace ho neposílá.",
    ),
    17: DpEntry(
        dp=17,
        key="side_brush",
        name="Boční kartáč",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Zbývající životnost bočního kartáče v hodinách.",
        unit="h",
    ),
    19: DpEntry(
        dp=19,
        key="roll_brush",
        name="Rotační kartáč",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Zbývající životnost rotačního kartáče v hodinách.",
        unit="h",
    ),
    21: DpEntry(
        dp=21,
        key="filter",
        name="Filtr",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Zbývající životnost filtru v hodinách.",
        unit="h",
    ),
    23: DpEntry(
        dp=23,
        key="dust_cloth",
        name="Mop",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Zbývající životnost mopu; senzor ji vede v minutách.",
        unit="min",
    ),
    28: DpEntry(
        dp=28,
        key="fault",
        name="Kód poruchy",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="0 = bez poruchy. Význam jednotlivých kódů není popsaný, integrace je jen předává.",
    ),
    29: DpEntry(
        dp=29,
        key="total_area",
        name="Celkem uklizeno",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Kumulativní uklizená plocha z robota.",
        unit="m²",
    ),
    30: DpEntry(
        dp=30,
        key="total_count",
        name="Počet úklidů",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Kumulativní počet úklidů z robota.",
    ),
    31: DpEntry(
        dp=31,
        key="total_time",
        name="Celkový čas úklidu",
        type="int",
        access="r",
        verification=Verification.VERIFIED,
        note="Kumulativní čas úklidu z robota v minutách.",
        unit="min",
    ),
    39: DpEntry(
        dp=39,
        key="custom_room",
        name="Vybrané místnosti",
        type="string",
        access="r",
        verification=Verification.EXPERIMENTAL,
        note="Formát (seznam ID, nebo řetězec) není ověřený; úklid místností jde přes 0x51.",
    ),
    40: DpEntry(
        dp=40,
        key="mop_installed",
        name="Nasazený mop",
        type="bool",
        access="r",
        verification=Verification.EXPERIMENTAL,
        note="Podle Tuya profilu; na hardware zatím neověřeno.",
    ),
    41: DpEntry(
        dp=41,
        key="cleaning_mode",
        name="Režim čištění",
        type="enum",
        access="rw",
        verification=Verification.UNKNOWN,
        note="Hodnoty nejsou známé, integrace ho nečte ani neposílá.",
    ),
}

VERIFICATIONS: Final[tuple[Verification, ...]] = tuple(Verification)


def get(dp: int) -> DpEntry | None:
    """Záznam pro jedno DP (``None`` = nezdokumentované)."""
    return DP_REGISTRY.get(int(dp))


def unknown_dps(dps: Mapping[str, Any]) -> list[int]:
    """DP, které robot posílá a registry o nich nic neví."""
    unknown: list[int] = []
    for key in dps:
        try:
            number = int(key)
        except (TypeError, ValueError):
            continue
        if number not in DP_REGISTRY:
            unknown.append(number)
    return sorted(unknown)


def summary() -> dict[str, Any]:
    """Počty podle stavu ověření — pro diagnostiku a dokumentaci."""
    counts = {status.value: 0 for status in VERIFICATIONS}
    for entry in DP_REGISTRY.values():
        counts[entry.verification.value] += 1
    return counts
