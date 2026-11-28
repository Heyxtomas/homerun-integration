# Philips HomeRun 2000 — Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.11%2B-41BDF5.svg)](https://www.home-assistant.io)
[![Validate](https://github.com/omerozcan/homerun-integration/actions/workflows/validate.yml/badge.svg)](https://github.com/omerozcan/homerun-integration/actions/workflows/validate.yml)
[![GitHub Release](https://img.shields.io/github/v/release/omerozcan/homerun-integration?display_name=tag)](https://github.com/omerozcan/homerun-integration/releases)
[![License](https://img.shields.io/github/license/omerozcan/homerun-integration)](LICENSE)

Lokální integrace pro robota **Philips HomeRun 2000 (XU2000)**. Ovládání, stav,
senzory i úklid konkrétních místností jdou přímo po LAN přes Tuya protokol 3.5.
Cloud se používá **jen na mapu** a jen když zadáte vlastní Tuya IoT klíče.

> **Stav:** 0.2.0 — integrace běží lokálně, mapa se stahuje z cloudu. Šablony
> místností se učí z rámců robota (viz [Šablony místností](#šablony-místností)).
> Dekodér mapy je ověřený na syntetických datech, na reálném souboru robota zatím ne.

## Obsah

- [Funkce](#funkce)
- [Požadavky](#požadavky)
- [Instalace](#instalace)
- [Konfigurace](#konfigurace)
- [Entity](#entity)
- [Služby](#služby)
- [Příklady automatizací](#příklady-automatizací)
- [Mapa](#mapa)
- [Šablony místností](#šablony-místností)
- [Řešení problémů](#řešení-problémů)
- [Omezení](#omezení)
- [Vývoj](#vývoj)
- [Licence](#licence)

## Funkce

| Funkce | Zdroj | Poznámka |
| --- | --- | --- |
| Start, pauza, stop, návrat do stanice, lokalizace | lokálně (DP 1–4, 11) | |
| Výkon vysávání `low` / `medium` / `high` | lokálně (DP 9) | |
| Senzory: stav, baterie, doba a plocha úklidu, životnosti, chyby | lokálně | 12 senzorů, vše z DP |
| Úklid konkrétních místností | lokálně (DP 15) | vyžaduje šablony místností |
| Zachycení šablon místností | lokálně | služba `capture_templates` |
| Mapa jako PNG | cloud (volitelné) | obnoví se 2 min po dojetí do stanice |
| Diagnostika bez klíčů | lokálně | *Nastavení → Zařízení → ⋮ → Stáhnout diagnostiku* |

Integrace je `local_polling` (15 s) a používá `DataUpdateCoordinator`; při výpadku
robota entity zobrazí `unavailable` a integrace se sama zotaví.

## Požadavky

- Home Assistant **2024.11** nebo novější (používá `ConfigFlowResult`, `runtime_data`,
  `OptionsFlow.config_entry`).
- Robot HomeRun 2000 s **local key** (Tuya protokol 3.5).
- Volitelně Tuya IoT projekt (Access ID + Secret) pro mapu.
- Robot dovolí jen omezený počet lokálních spojení — integraci **neprovozujte
  současně** s `tuya_local` ani s `tuya-vacuum-local` pro stejné zařízení.

## Instalace

### HACS (doporučeno)

1. HACS → *Integrations* → ⋮ → **Custom repositories**.
2. URL `https://github.com/omerozcan/homerun-integration`, kategorie **Integration**.
3. Nainstalujte **Philips HomeRun 2000** a restartujte Home Assistant.
4. *Nastavení → Zařízení a služby → Přidat integraci → Philips HomeRun 2000*.

### Ručně

Zkopírujte `custom_components/philips_homerun` do `<config>/custom_components/`
a restartujte Home Assistant.

## Konfigurace

### Přidání robota

| Pole | Význam |
| --- | --- |
| IP adresa | Adresa robota v LAN (doporučeno mu dát DHCP rezervaci). |
| Device ID | Tuya device ID; slouží jako unique ID integrace. |
| Local key | Klíč z Tuya IoT platformy (`iot-03` → *Device details*) nebo z QR loginu appky. |
| Verze protokolu | `3.5` (výchozí). |

Formulář se před uložením připojí k robotovi a přečte DP; špatná IP, klíč nebo
verze se projeví hláškou `cannot_connect` / `timeout`.

Změna IP nebo klíče: *Zařízení a služby → Philips HomeRun 2000 → ⋮ → Znovu
nakonfigurovat*. Když robot přestane klíč přijímat, HA sám nabídne reautentizaci.

### Nastavení (Options)

| Volba | Význam |
| --- | --- |
| Místnosti | Dvojice `ID=Název`, např. `0=Obývák, 1=Kuchyně, 2=Ložnice`. ID jsou z appky Philips. |
| Tuya Access ID / Secret | Volitelné, jen pro mapu. |
| Region cloudu | `eu`, `us`, `cn` nebo `in`. |

Bez cloudových klíčů integrace funguje celá; chybí jen entita `image` s mapou.

## Entity

Názvy entit vycházejí z názvu zařízení (např. `HomeRun 192.168.0.91`), takže se
entity ID mohou lišit — přejmenovat je můžete v UI.

| Platforma | Entita | Popis |
| --- | --- | --- |
| `vacuum` | `<zařízení>` | Start, pauza, stop, stanice, výkon, `send_command` |
| `sensor` | `..._stav` | Stav robota jako přeložený enum |
| `sensor` | `..._baterie` | Baterie v % |
| `sensor` | `..._doba_uklidu`, `..._uklizena_plocha` | Poslední úklid |
| `sensor` | `..._pocet_uklidu`, `..._celkovy_cas_uklidu`, `..._celkova_uklizena_plocha` | Celkové statistiky |
| `sensor` | `..._zivotnost_*` | Boční a rotační kartáč, filtr, mop |
| `sensor` | `..._chybovy_kod` | DP 28 |
| `image` | `..._mapa` | PNG mapa (`image_last_updated` se mění při každém stažení) |

Vysavač má navíc atributy `status`, `mode`, `clean_time`, `clean_area`, `fault`,
`custom_room`, `rooms`, `room_templates` a `missing_templates`.

## Služby

| Služba | Popis |
| --- | --- |
| `philips_homerun.clean_rooms` | Pošle šablony vybraných místností a spustí úklid. |
| `philips_homerun.capture_templates` | Poslouchá DP 15 a uloží šablony místností. Vrací seznam nových ID. |
| `philips_homerun.refresh_map` | Stáhne mapu z cloudu. |

Všechny služby berou volitelný `device_id` (při více robotech) a `clean_rooms`
také `suction` (1–4), `water` (0–3) a `passes` (1–3).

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
response_variable: zachycene
```

Z vysavače jde totéž poslat přes `vacuum.send_command`:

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

Podporované příkazy: `clean_rooms`, `clean_room_by_name` (`name: Kuchyně`),
`capture_templates` (`duration`), `refresh_map`.

## Příklady automatizací

Obnovit mapu po každém úklidu (integrace to dělá sama 2 min po dojetí do stanice,
tohle je pojistka):

```yaml
automation:
  - alias: HomeRun – obnovit mapu po úklidu
    triggers:
      - trigger: state
        entity_id: vacuum.homerun_192_168_0_91
        from: cleaning
        to: docked
        for: "00:02:00"
    actions:
      - action: philips_homerun.refresh_map
```

Uklidit kuchyň, když nikdo není doma:

```yaml
  - alias: HomeRun – kuchyň v poledne
    triggers:
      - trigger: time
        at: "12:00:00"
    conditions:
      - condition: state
        entity_id: person.obyvatel
        state: not_home
    actions:
      - action: philips_homerun.clean_rooms
        data:
          rooms: [1]
          suction: 2
          water: 0
```

## Mapa

`image.<zařízení>_mapa` se stáhne:

- při startu integrace,
- 2 minuty po přechodu `cleaning → docked` (stejně jako appka Philips),
- službou `philips_homerun.refresh_map`.

Po každém stažení se změní `image_last_updated`, takže se karta v dashboardu
obnoví sama — není potřeba cache-buster v URL.

Mapa se čte z cloudu (`realtime-map`, fallback `list` + `download`), dekóduje se
24bajtová hlavička, LZ4 blok a paleta `0xFF` pozadí, `0xF9` zeď, `0xF4` volná
plocha, `0x00/0x04/0x08/0x0C/0x10` místnosti. Když Tuya nevrátí mapu, integrace
jen zaloguje warning a entita zůstane bez obrázku.

## Šablony místností

Robot posílá na DP 15 vlastní rámce: `0x51` (konfigurace místností), `0x53`
(report stavu místností) a `0x27` (pořadí úklidu). Z `0x51`/`0x53` integrace staví
„šablonu místnosti" — hotový rámec, ve kterém před odesláním přepíše počet
průchodů, výkon a vodu. Bez šablony robot úklid místnosti nepřijme.

Šablony vznikají, když v appce pracujete s místnostmi (úklid jedné místnosti,
úprava místnosti) — při úklidu celého domu je appka neposílá. Zachytit je jde:

* **automaticky** — integrace ukládá šablony pokaždé, když je v DP 15 uvidí;
* **ručně** — `philips_homerun.capture_templates` poslouchá zadanou dobu
  (výchozí 300 s); během poslechu spusťte v appce úklid jedné místnosti.

Chybějící šablony hlásí atribut `missing_templates` a diagnostika.

## Řešení problémů

| Problém | Řešení |
| --- | --- |
| `cannot_connect` při přidání | Ověřte IP (`ping`), local key a verzi 3.5; robot musí být v dosahu Wi-Fi. |
| Entity jsou `unavailable` | Něco jiného drží lokální spojení — vypněte `tuya_local` / `tuya-vacuum-local` pro tento robot. |
| `missing_room_templates` | Spusťte `capture_templates` a v appce úklid jedné místnosti. |
| Mapa se neaktualizuje | Bez cloudových klíčů se mapa nestahuje; zkontrolujte region a platnost Tuya IoT projektu. |
| Entita mapy nemá obrázek | Robot ještě neposlal mapu do cloudu, nebo jsou klíče neplatné — viz log `philips_homerun`. |

Log integrace: *Nastavení → Systém → Protokoly*, filtr `philips_homerun`.
Diagnostika: *Nastavení → Zařízení a služby → Philips HomeRun 2000 → ⋮ →
Stáhnout diagnostiku* (local key, secrets i šablony jsou redigované).

## Omezení

* Robot povolí jen omezený počet lokálních spojení; integrace drží jedno trvalé.
* Dekodér mapy je popsaný výše a testovaný na syntetickém souboru; reálný
  `app_map` z vašeho robota zatím ověřený není.
* Bez šablon nelze uklidit konkrétní místnost (úklid celého domu funguje vždy).
* `stop` robota pozastaví (DP 2) — HomeRun nemá samostatný „stop".

## Vývoj

```bash
python3 tests/test_protocol.py   # offline testy rámců, šablon a dekodéru mapy
python3 -m pyflakes custom_components/philips_homerun
```

Testy nepotřebují Home Assistant ani robota. CI (`.github/workflows/validate.yml`)
spouští `hassfest` a HACS validaci při každém pushi.

Struktura:

```
custom_components/philips_homerun/
├── __init__.py        # setup, služby, unload
├── config_flow.py     # config / reauth / reconfigure / options
├── coordinator.py     # polling, učení šablon, plánování mapy
├── device.py          # tinytuya spojení (blocking, v executoru)
├── protocol.py        # rámce 0x51/0x53/0x27, DP 15
├── map.py             # cloud download + dekódování + PNG
├── entity.py          # společný základ entit a DeviceInfo
├── vacuum.py sensor.py image.py
├── diagnostics.py quality_scale.yaml icons.json
└── brand/icon.png
```

## Licence

[MIT](LICENSE)
