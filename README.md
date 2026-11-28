# Philips HomeRun 2000 — lokální integrace pro Home Assistant

Vlastní integrace pro robota **Philips HomeRun 2000 (XU2000)**, která mluví s robotem
přímo po LAN (Tuya protokol 3.5). Cloud používá **jen na mapu** a jen když mu zadáš
vlastní Tuya IoT klíče — ovládání, stav i úklid místností jdou čistě lokálně.

## Co umí

| Funkce | Zdroj | Poznámka |
| --- | --- | --- |
| Start / pauza / stop / návrat do stanice | lokálně (DP 1, 2, 3, 4) | |
| Výkon vysávání (low/medium/high) | lokálně (DP 9) | |
| Senzory: baterie, doba a plocha úklidu, životnosti kartáčů a filtru, chyby | lokálně | 11 senzorů |
| Úklid konkrétních místností | lokálně (DP 15) | potřebuje šablony místností, viz níže |
| Šablony místností | lokálně nebo cloud logy | `philips_homerun.capture_templates` |
| Mapa (PNG) | cloud (volitelné) | stáhne se 2 min po dojetí do stanice |

### Proč šablony místností

Robot posílá na DP 15 vlastní binární rámce: `0x51` (konfigurace místností),
`0x53` (report stavu místností) a `0x27` (pořadí úklidu). Z `0x51`/`0x53` se staví
„šablona místnosti" — hotový rámec pro jednu místnost, ve kterém se před odesláním
přepíše počet průchodů, výkon a voda. Bez šablony robot úklid místnosti nepřijme.

Rámce vznikají, když v appce pracuješ s místnostmi (úklid jedné místnosti, úprava
místnosti), ne při úklidu celého domu. Zachytit je můžeš dvěma způsoby:

* **automaticky** — integrace ukládá šablony pokaždé, když je uvidí v DP 15;
* **ručně** — služba `philips_homerun.capture_templates` poslouchá zadanou dobu
  (výchozí 300 s); během poslechu v appce spusť úklid jedné místnosti.

## Instalace přes HACS

1. HACS → *Integrations* → ⋮ → **Custom repositories**.
2. Vlož URL tohoto repozitáře, kategorie **Integration**.
3. Nainstaluj „Philips HomeRun 2000" a restartuj Home Assistant.
4. *Nastavení → Zařízení a služby → Přidat integraci → Philips HomeRun 2000*.

Potřebuješ **IP adresu**, **Device ID** a **local key** (protocol 3.5). Local key
získáš z Tuya IoT cloudu (`iot-03` → *Device details*) nebo z QR loginu appky.

### Nastavení (Options)

* **Místnosti** — `0=Obývák, 1=Kuchyně, 2=Ložnice` (ID z appky; po zachycení šablon
  integrace ukáže v atributech, které má a které chybí).
* **Tuya Access ID / Secret / Region** — volitelné, jen pro mapu. Bez nich integrace
  funguje, jen nemá mapovou entitu s obrázkem.

## Služby

```yaml
service: philips_homerun.clean_rooms
data:
  rooms: [0, 3]
  suction: 3      # 1–4
  water: 1        # 0–3
  passes: 1       # 1–3
```

```yaml
service: philips_homerun.capture_templates
data:
  duration: 300
```

```yaml
service: philips_homerun.refresh_map
```

Z vysavače jde navíc poslat `vacuum.send_command` s `command: clean_rooms`
(stejné parametry) nebo `command: clean_room_by_name` s `name: Kuchyně`.

## Mapa

`image.<robot>_mapa` se obnoví:

* při startu integrace,
* po každém úklidu (2 minuty po přechodu `cleaning → docked`, stejně jako appka),
* službou `philips_homerun.refresh_map`.

Po každém stažení se změní `image_last_updated`, takže se karta v dashboardu
obnoví sama — bez cache-busteru v URL.

## Omezení

* Dekodér mapy je postavený na veřejně dokumentovaném formátu (24bajtová hlavička,
  LZ4 grid, paleta `0xFF/0xF9/0xF4/0x00,0x04,0x08,0x0C,0x10`) a je otestovaný na
  syntetických datech; na reálném souboru z tvého robota zatím ne.
* Robot dovolí jen omezený počet lokálních spojení — tuhle integraci nepoužívej
  současně s `tuya_local` a `tuya-vacuum-local` pro stejné zařízení.
* Bez zachycených šablon nelze uklidit konkrétní místnost (start celého domu funguje
  vždy).

## Vývoj

```bash
python3 tests/test_protocol.py   # offline testy rámců a dekodéru mapy
```
