# Changelog

Formát vychází z [Keep a Changelog](https://keepachangelog.com/cs/1.1.0/),
verze se řídí [SemVer](https://semver.org/lang/cs/).

## [0.4.2] — 2026-11-28

### Živě zjištěno (XU2000/10)

- Během úklidu posílá robot na DP 15 rámce `0x39`, `0x49`, `0x53`, `0x55`
  a `0x57` (18 paketů / 60 rámců za 150 s). Šablony tedy nechybí kvůli
  spojení, ale kvůli zpracování `0x53`.

### Opraveno

- **`capture_frames` znovu vrací hex rámců.** Klíč `frames` se v odpovědi
  přepsal počtem rámců, takže se seznam rámců ztratil a zůstaly jen počty.
  Statistiky jsou teď pod `capture` a počty mají vlastní klíč `frame_count`.

## [0.4.1] — 2026-11-28

### Opraveno

- **Naslouchání na DP 15 už nekončí po ~30 s.** Robot pošle payload, který
  tinytuya neumí rozparsovat (`Unexpected Payload from Device`, Err 904) a stará
  smyčka kvůli tomu naslouchání ukončila — u pětiminutového zachytávání šablon
  tak reálně běželo jen půl minuty. Teď se socket zavře, znovu otevře a naslouchá
  se dál až do vypršení času; chyby se jen počítají.
- **Služba `capture_templates` vrací i `capture`:** počet DP 15 paketů, rámců,
  chyb a reconnectů. „0 šablon“ tak jde odlišit od „robot nic neposlal“.
  Stejný souhrn je v diagnostice (`connection.last_capture`) a v odpovědi
  `capture_frames`.

## [0.4.0] — 2026-11-28

### Opraveno

- **Zachytávání rámců už nezmrazí integraci.** `capture_templates` a
  `capture_frames` držely hlavní zámek spojení celou dobu naslouchání (až
  hodinu), takže polling na něj čekal a entity zamrzly. Naslouchání teď otevírá
  vlastní spojení a koordinátor po tu dobu polling přeskakuje — entity zůstanou
  dostupné a po skončení se stav hned obnoví.
- **Odložené úlohy se ruší při odpojení** (`async_cancel_tasks`) — naplánované
  stažení mapy po úklidu už nepřežije reload integrace.
- **Chybové logy nejsou spam:** první neúspěch a pak každý desátý; zbytek je
  vidět v diagnostice.

### Přidáno

- **Diagnostika spojení:** `binary_sensor.<device>_connection` (CONNECTIVITY) a
  volitelné `sensor.<device>_last_error`, `connection_failures`, `last_success`
  (kategorie diagnostic, ve výchozím stavu vypnuté).
- **`dp_registry.py`:** centrální registry všech DP s typem, přístupem,
  jednotkou a stavem ověření (VERIFIED / EXPERIMENTAL / UNKNOWN). Test hlídá,
  že žádný `DP_*` z `const.py` v registry nechybí.
- **Diagnostika vypisuje** počty podle stavu ověření a DP, které robot posílá,
  ale registry je nezná (`undocumented_in_state`) — vodítko pro další
  reverzní inženýrství.
- **Dokumentace:** `docs/PROTOCOL.md` (Tuya 3.5, rámce `AA 00 LEN CMD … CS`,
  0x27/0x39/0x51/0x53), `docs/DP_REGISTRY.md`, `docs/COMPATIBILITY.md`
  s maticí modelů a funkcí; README na ně odkazuje.
- **Testy 16/16** (nově: registry pokrývá konstanty, nezdokumentované DP,
  naslouchání neblokuje polling).

## [0.3.3] — 2026-11-28

### Přidáno

- **Vlastní podklad mapy ze screenshotu** — služby `upload_floorplan`
  (obrázek jako base64/data URI + volitelná kalibrace) a `remove_floorplan`.
  Obrázek se ukládá do `.storage/philips_homerun/` uvnitř Home Assistantu, takže
  není potřeba zapisovat do `/config/www` (na Umbrelu není SSH ani SMB).
- **Stálá URL `/api/philips_homerun/floorplan`** (auth, `no-store`) vedle mapy
  robota; podporované formáty PNG, JPEG, WebP a GIF do 8 MB.
- **Atribut `floorplan` mapové entity** — `image_url`, `size`, `source`,
  `calibration` a `bytes`. `None` znamená, že karta kreslí mapu z robota.
- **Kalibrace na dvě místnosti** (obrázek ↔ mapa robota v procentech), aby
dlaždice místností zůstaly na svých pokojích i na jiném půdorysu.

## [0.3.2] — 2026-11-28

### Přidáno

- **Mapová entita nese stav šablon místností** (bez nové entity): atributy
  `templates` (ID místností se zachycenou šablonou), `templates_missing`
  (jejich názvy z options), `templates_badge` (krátké „šablony chybí“ pro
  dlaždici v mapě) a `templates_hint` (vysvětlení pro `more-info`).
  Dashboard podle nich pozná, jestli dlaždice místnosti může spustit úklid,
  nebo má jen zobrazit vysvětlení — klepnutí tak nekončí chybou
  `missing_room_templates`, dokud šablony nejsou zachycené.

## [0.3.1] — 2026-11-28

### Přidáno

- Služba `capture_frames` (s odpovědí): naslouchá 30–3600 s na DP 15 a vrátí
  všechny zachycené rámce po typech (`0x39`, `0x51`, `0x53`, …) jako hex.
  Slouží k zachycení formátu pro úklid volné oblasti a pro rozdělení/sloučení
  místností — ty robot posílá jen když v appce otevřeš výběr místnosti nebo
  kreslení oblasti.

## [0.3.0] — 2026-11-28

### Přidáno

- **Geometrie místností z mapy** (`map.room_geometry`): počet buněk, plocha
  v m², rámeček v buňkách i v procentech obrázku a střed v procentech.
  Mapová entita je vystavuje v atributu `rooms` (s názvy z options) spolu
  s `map_info` (rozměry mapy a rozlišení buňky) — na tom stojí klikací mapa
  v dashboardu.
- **Stabilní URL mapy** `/api/philips_homerun/map` (`map_view.py`, pouze pro
  přihlášené, `Cache-Control: no-store`), takže `picture-elements` nemusí
  řešit token ani cache-buster a vždy ukáže poslední mapu.

### Změněno

- `decode()` už velikost gridu nebere z hlavičky (viz 0.2.4), takže mapa
  z aktuálního firmwaru projde i se sekcí místností.

## [0.2.4] — 2026-11-28

### Opraveno

- Mapa se z Tuya cloudu stahuje, ale nešla dekódovat: pole `[10]` hlavičky
  (domnělá velikost po dekompresi) bývá menší než samotný grid + sekce
  s místnostmi, takže dekodér hlásil `LZ4 blok má … B, čekáno …` a entita
  zůstala `unknown`. Dekodér teď velikost nebere z hlavičky, ale z rozměrů
  mapy a zbytku bloku. Pokryto testem `test_decode_ignores_bogus_size_field`.

## [0.2.3] — 2026-11-28

### Opraveno

- Během úklidu posílá robot jen pakety se změněnými DP (např. pouze baterii),
  takže se stav robota ztratil: senzor `Stav` i vysavač přešly na `unknown`
  a zmizely údaje o ploše a času. `HomerunDevice` teď pakety slévá do
  posledního známého stavu, takže částečný paket hodnoty ostatních DP nesmaže.
  Pokryto testem `test_device_merges_partial_status_packets`.

## [0.2.2] — 2026-11-28

### Změněno

- README popisuje instalaci přes vestavěný Marketplace (HA 2026.11+) i přes HACS
  pro starší verze.

## [0.2.1] — 2026-11-28

### Opraveno

- Integrace se odmítala načíst na Pythonu 3.14: HA nemá wheel pro `lz4` a jeho
  kompilace ze zdroje selhala (`RequirementsNotFound: lz4>=4.3.3`). Dekodér mapy
  má nově pure-Python fallback a `lz4` už není v `requirements`; `Pillow` je
  součástí Home Assistant, takže se také nedeklaruje.

## [0.2.0] — 2026-11-28

### Přidáno

- Diagnostika (`Stáhnout diagnostiku`) s redigovaným local key, cloudovými klíči
  a šablonami místností.
- Reautentizace a *Znovu nakonfigurovat* (změna IP, klíče, verze protokolu).
- Senzor `Stav` jako přeložený enum (14 stavů robota).
- Služby berou volitelný `device_id`, `capture_templates` vrací seznam nových ID.
- Překlady entit, služeb a chyb do angličtiny a češtiny, `icons.json`,
  `quality_scale.yaml` (bronze), lokální brand ikona.
- CI workflow s `hassfest` a HACS validací.

### Změněno

- Entity používají `has_entity_name` a `translation_key`, název zařízení je
  název položky integrace, atributy vysavače jsou anglicky (`status`, `mode`, …).
- Mapová entita správně kombinuje `ImageEntity` a `CoordinatorEntity`.
- Chybové stavy jsou `HomeAssistantError` s překladem místo `ValueError`.
- Manifest: `integration_type`, `iot_class`, `quality_scale`, `loggers`,
  odkazy na dokumentaci a issue tracker.

## [0.1.0] — 2026-11-27

### Přidáno

- První verze: lokální ovládání robota (Tuya 3.5), 11 senzorů, úklid místností
  přes DP 15, učení šablon místností, mapa z Tuya cloudu jako PNG.
