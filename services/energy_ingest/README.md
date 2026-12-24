# energy-ingest

Lädt Day-Ahead-Preise (DE-LU), Netzlast, Residuallast, Erzeugung je Energieträger, die
Folgetag-Prognosen der ÜNB sowie die Monats- und Jahresmarktwerte nach EEG für Deutschland
aus allen kostenfreien Quellen nach TimescaleDB
(Schema `energy`, Kapitel 3.2, 3.3 und 5.3 in `docs/ARCHITEKTUR.md`). Dazu kommen Preise
fossiler Energieträger und der Euro-Dollar-Kurs (Abschnitt „Brennstoffpreise“) sowie die
Gasspeicher, LNG-Terminals und die Monatsbilanz Erdgas (Abschnitt „Gasspeicher, LNG und
Gasbilanz“).

| Quelle | Zugang | Datensätze | Rang | frei |
|---|---|---|---|---|
| SMARD, Bundesnetzagentur (`smard`) | offen | je Reihe ein Datensatz (`da_price_de_lu`, `load_actual`, …, Ausgleichsenergie `imbalance_price` = reBAP, `imbalance_volume_pos`/`_neg`, ab 07/2022 Summe der vier Regelzonen) | 10 | ja, CC BY 4.0 |
| Netztransparenz.de, ÜNB (`netztransparenz`) | kostenloser OAuth-Client, `PDB_NETZTRANSPARENZ_CLIENT_ID` und `_CLIENT_SECRET` | `market_value_month`, `market_value_year` | 15 | nein, **nur Training** (Vervielfältigung nur mit Zustimmung, soweit nicht gesetzlich gestattet) |
| ENTSO-E Transparency (`entsoe`) | kostenloser Token, `PDB_ENTSOE_TOKEN` | `price`, `load`, `generation`, `wind_solar_forecast` | 20 | nein, Preis, Last, Erzeugung nicht auf der Freigabeliste |
| ENTSO-E, freier Teil (`entsoe_last`) | wie `entsoe`, ohne Schalter | `load_forecast` (Day-Ahead-Lastprognose 6.1.b), `load_forecast_<zone>` (dieselbe für AT, BE, CH, CZ, DK1, DK2, FR, NL, NO2, PL, SE4 als `load_da_forecast_<zone>`) | 20 | ja, CC BY 4.0 (Freigabeliste) |
| Energy-Charts, Fraunhofer ISE (`energy_charts`) | offen | `price`, `price_<zone>` (Nachbarzonen AT, BE, CH, CZ, DK1, DK2, FR, HU, IT-North, NL, NO2, PL, SE4, SI als `da_price_<zone>`), `public_power`, `forecast_solar`, `forecast_wind_onshore`, `forecast_wind_offshore`, `forecast_load`, `cbet` und `cbpf` (Handel bzw. physikalischer Fluss je Grenze als `xb_trade_<land>`/`xb_flow_<land>`, Summe `_net`, MW, + = Import) | 30 | ja, CC BY 4.0 laut API-Dokumentation; Preise DE-LU und Nachbarzonen CC BY 4.0 (SMARD), Vermerk wird geprüft |
| Eigene Marktwerte (`pdb_marktwert`) | Berechnung aus `energy.value_best` | `market_value_month`, `market_value_year` | 40 | ja, aus SMARD |
| EIA, eigene Reihen (`eia`) | `PDB_EIA_API_KEY`, ohne Schlüssel Bulk-Dateien | `prices` (ULSD New York Harbor und Gulf Coast) | 10 | ja, Public Domain |
| EIA, Reihen von Thomson Reuters (`eia_reuters`) | wie `eia` | `prices` (Brent, WTI, Benzin, Heizöl, Kerosin, Propan, Henry Hub) | 10 | nein, urheberrechtlich geschützt |
| EZB (`ecb`) | offen | `fx` (USD je EUR) | 10 | ja, Weiterverwendung mit Quellenangabe |
| Weltbank, Pink Sheet (`worldbank`) | offen, xlsx | `prices` (Monatsmittel Brent, WTI, Dubai, Kohle AU/ZA, Erdgas US/Europa, LNG Japan) | 10 | ja, CC BY 4.0 |
| EU Weekly Oil Bulletin (`oil_bulletin`) | offen, xlsx | `retail_de` (Super E5, Diesel, Heizöl, LPG mit und ohne Steuern) | 10 | ja, CC BY 4.0 |
| Trading Hub Europe (`the`) | offen | `gas_prices` (VTP-Tagesmittel, Ausgleichsenergiepreise ab 10/2021) | 10 | nein, Vervielfältigung nur mit Zustimmung |
| regelleistung.net, ÜNB (`regelleistung`) | offen, xlsx je Liefertag | `fcr_capacity`, `afrr_capacity`, `mfrr_capacity` (Leistungspreise in EUR/MW/h, Bedarf, angebotene und zugeschlagene Leistung; Reihen `rl_*`) | 10 | nein, **nur Training** (Vervielfältigung nur mit Zustimmung, soweit nicht gesetzlich gestattet) |
| GIE AGSI+ (`gie_agsi`) | kostenloser Schlüssel, `PDB_GIE_API_KEY` | `storage_de`, `storage_at`, `storage_nl`, `storage_cz`, `storage_eu` (Gasspeicher je Gastag) | 10 | ja, Weiterverwendung frei mit Quellenangabe „GIE AGSI+“ |
| GIE ALSI (`gie_alsi`) | wie `gie_agsi` | `lng_de`, `lng_nl`, `lng_be`, `lng_fr`, `lng_eu` (LNG-Terminals je Gastag) | 10 | ja, wie AGSI+ |
| Eurostat (`eurostat`) | offen | `gas_stock` (Bestand am Monatsende), `gas_balance` (Monatsbilanz), `gas_import_origin` (Importe nach Herkunft), `oil_crude_import` (Rohöl-Einfuhrpreis DE), `oil_crude_balance`, `oil_stock`, `oil_import_origin`, `coal_balance`, `coal_stock` | 10 | ja, CC BY 4.0 |
| Hub'eau Hydrométrie (`hubeau`) | offen | `flow_day_<pegel>` (Tagesmittel QmnJ als `river_flow_<pegel>`), `flow_hour_<pegel>` (Stundenmittel der Echtzeitwerte als `river_flow_<pegel>_h`, nur gut ein Monat zurück); 14 Pegel an den französischen Kernkraftwerken mit Flusskühlung (`model.RIVER_GAUGES`), m³/s | 10 | ja, Licence Ouverte 2.0 |
| EIA Short-Term Energy Outlook (`eia_steo`) | offen, xlsx je Ausgabe | `outlook` (Monatsprognosen Brent und Henry Hub je Ausgabe und Vorlauf) | 10 | ja, Public Domain (nur Prognosen) |

**Nur freie Quellen als Standard.** Unfreie Quellen laufen nur mit ausdrücklicher Freigabe:
`PDB_ALLOW_ENTSO_E`, `PDB_ALLOW_NETZTRANSPARENZ`,
`PDB_ALLOW_EIA_REUTERS`, `PDB_ALLOW_THE`, `PDB_ALLOW_REGELLEISTUNG` (`true|false`,
Vorgabe `false`; ohne Präfix `PDB_` ebenfalls gelesen). Netztransparenz und regelleistung.net
haben die Klasse „nur Training“ (`meta.source.train`): ein veröffentlichtes Modell darf aus
ihnen lernen, ihre Reihen werden aber nicht exportiert oder öffentlich gezeigt. Beim Start schreibt der Dienst die
Freigaben nach `meta.source.enabled`, und `energy.value_best` liest nur freigegebene Quellen.
Bereits geladene Werte einer gesperrten Quelle bleiben in `energy.value`, fließen aber nicht
mehr in Training, Dashboards und Veröffentlichungen ein. Hintergrund: `docs/ARCHITEKTUR.md`
7.11.1.

Ohne Netztransparenz rechnet `pdb_marktwert` die Marktwerte nach Anlage 1 EEG selbst: `*_base`
als Mittel des Day-Ahead-Preises, `*_solar` und `*_wind_*` mit der Ist-Erzeugung gewichtet, auf
Stundenbasis aus SMARD. Die ÜNB gewichten mit ihrer Online-Hochrechnung und seit Oktober 2025
mit Viertelstundenpreisen, die eigenen Werte sind deshalb Schätzungen. Eine Periode wird erst
nach ihrem Ende und mit mindestens 98 % der Stunden geschrieben. Ist Netztransparenz
freigegeben, entfällt die eigene Rechnung, und die amtlichen Werte haben Vorrang.

Zugang zu den unfreien Quellen, falls freigegeben: Netztransparenz-Client im
[API-Portal](https://api-portal.netztransparenz.de/) anlegen, Client-ID und -Secret als
`PDB_NETZTRANSPARENZ_CLIENT_ID` und `PDB_NETZTRANSPARENZ_CLIENT_SECRET` in die `.env`.
ENTSO-E-Token: Konto auf [transparency.entsoe.eu](https://transparency.entsoe.eu) anlegen, dann
Mail an `transparency@entsoe.eu` mit Betreff „Restful API access“ und der Konto-Adresse.

## Datenmodell

- Jede Quelle schreibt eigene Reihen (`energy.series`, eindeutig je Quelle und Code), gleiche
  Codes sind über Quellen hinweg vergleichbar: Zeitstempel in UTC am Intervallbeginn,
  Leistungen in **MW** (SMARD liefert MWh je Intervall und wird umgerechnet), Preise in
  **EUR/MWh**.
- `energy.value_best` liefert je Code und Zeitpunkt den Wert der freigegebenen Quelle
  (`meta.source.enabled`) mit dem kleinsten Rang (`meta.source.priority`).
- `published` ist der Zeitpunkt, ab dem ein Wert bekannt war (Leakage-Schutz, Kapitel 7.4):
  der frühere aus Abrufzeit und regulärem Veröffentlichungstermin (Preis: Vortag 13:00,
  Lastprognose: Vortag 10:00, Wind-/PV-Prognose: Vortag 18:00 Ortszeit, Ist-Werte:
  Intervallende + 1 h). Beim Überschreiben bleibt der früheste Zeitpunkt erhalten.
- Prognosen der ÜNB werden je Zeitpunkt überschrieben, es bleibt also die zuletzt
  veröffentlichte Folgetag-Prognose.

- Marktwerte (`mw_*` je Monat, `jw_*` je Kalenderjahr; `*_base`, `*_solar`,
  `*_wind_onshore`, `*_wind_offshore`) stehen am Periodenbeginn (00:00 Ortszeit) in
  EUR/MWh; Netztransparenz liefert ct/kWh. Als Veröffentlichung gilt Periodenende plus zwei
  Wochen. Der laufende Abgleich schaut für sie 95 bzw. 400 Tage zurück, damit nachgereichte
  Werte ankommen. Monatswerte gibt es ab 1/2012, Jahreswerte ab 2013; vor 2015 nur per
  `energy-ingest --source netztransparenz backfill 2011-12-01 2015-01-01`.

Wichtige Codes: `da_price_de_lu`, `load_actual`, `load_da_forecast`, `residual_load`,
`gen_<träger>` (z. B. `gen_wind_onshore`, `gen_solar`, `gen_lignite`),
`gen_da_forecast_<träger>`, `load_da_forecast_<zone>` (Nachbarzonen), `xb_trade_<land>` und
`xb_flow_<land>` (Handel bzw. physikalischer Fluss an der Grenze, `xb_*_net` als Summe, positiv =
Import). Handel und Flüsse gelten als Ist-Werte, sind also erst nach der Lieferstunde bekannt.
Die vollständige Liste steht in `energy_ingest/model.py`.

## Brennstoffpreise

Codes und Einheiten (Notierungseinheit der Quelle, keine Umrechnung):

- Tageswerte am Handelstag 00:00 Ortszeit: `oil_ulsd_nyh`, `oil_ulsd_usgc` (USD/gal, frei),
  `oil_brent`, `oil_wti` (USD/bbl), `oil_gasoline_nyh`, `oil_heating_oil_nyh`, `oil_jet_usgc`,
  `lpg_propane_mb` (USD/gal), `gas_henry_hub` (USD/MMBtu), `fx_usd_eur` (USD je EUR).
- THE je Gastag ab 06:00 Ortszeit (EUR/MWh): `gas_the_vtp`, `gas_the_imbalance_pos`
  (Unterdeckung), `gas_the_imbalance_neg`.
- Oil Bulletin je Stichtag (Montag) in EUR/l: `retail_de_euro95`, `retail_de_diesel`,
  `retail_de_heating_oil`, `retail_de_lpg`, netto mit Suffix `_net`.
- Weltbank je Monat (Suffix `_m`): `oil_brent_m`, `oil_wti_m`, `oil_dubai_m` (USD/bbl),
  `coal_au_m`, `coal_za_m` (USD/t), `gas_henry_hub_m`, `gas_eu_m` (≈ TTF), `lng_japan_m`
  (USD/MMBtu).

Als Veröffentlichung gilt bei Tageswerten das Ende des Folgetags, beim Oil Bulletin der
Stichtag plus sieben Tage, bei Monatsmitteln Monatsende plus sieben Tage. Die Historie reicht
bei EIA bis 1986, beim Oil Bulletin bis 2005, bei der Weltbank bis 1960; vor 2015 nur per
`energy-ingest --source worldbank backfill 1960-01-01 2015-01-01` und entsprechend.

Prognosen der EIA aus dem Short-Term Energy Outlook (`eia_steo`), je Ausgabe und Vorlauf
k = 0 bis 23 Monate: `steo_brent_h<kk>` (USD/bbl) und `steo_henry_hub_h<kk>` (USD/MMBtu). Der
Zeitstempel ist der Ausgabemonat, der Wert die Prognose für Ausgabemonat + k; `h00` ist die
Schätzung für den laufenden Monat. So bleibt jede Ausgabe erhalten, obwohl `energy.value` je
Reihe und Zeitstempel nur einen Wert hat. Die EIA legt jede Ausgabe unter fester Adresse ab
(`https://www.eia.gov/outlooks/steo/archives/<mmmJJ>_base.xlsx`, Blatt `2tab`); gelesen werden
nur Monate nach dem letzten Ist-Monat (Blatt `Dates`), denn die Ist-Werte stammen von Thomson
Reuters. Als Veröffentlichung gilt der 14. des Ausgabemonats (die EIA veröffentlicht meist
zwischen dem 6. und 12.). Die Ausgabe des laufenden Monats fehlt bis dahin ohne Fehler; fehlt
eine ältere, meldet der Abruf einen Fehler. Historie ab Januar 2015. Verwendung als Merkmal:
`docs/analysen/preisniveau-schaetzung`.

Weltbank und Oil Bulletin liefern ganze xlsx-Dateien, die der Dienst zwölf Stunden im
Speicher hält. Ihre Adressen enthalten eine Dokument-ID und sind einstellbar
(`PDB_ENERGY_WORLDBANK_URL`, `PDB_ENERGY_OIL_BULLETIN_URL`); die Weltbank-Adresse wechselt
jedes Jahr. Die Kopplung der Preise (Brent als Leitpreis der Ölkette, TTF der Gaskette) und
die Bewertung weiterer Quellen stehen im Doc „Preise fossiler Energieträger“.

## Gasspeicher, LNG und Gasbilanz

Speicher je Gebiet (`de`, `at`, `nl`, `cz` und `eu`; die Nachbarn wegen der Speicher, die
auch am deutschen Markt hängen, etwa Haidach und 7Fields):

- AGSI+ je Gastag ab 06:00 Ortszeit: `gas_storage_<gebiet>` (Füllstand am Ende des Gastags,
  TWh), `gas_storage_full_<gebiet>` (Füllgrad, %), `gas_injection_<gebiet>` und
  `gas_withdrawal_<gebiet>` (GWh/d), `gas_storage_wgv_<gebiet>` (Arbeitsgasvolumen, TWh).
  Gastage mit Status `N` (keine Daten) entfallen, geschätzte Werte (`E`) werden 14 Tage lang
  neu abgerufen, bis GIE sie bestätigt. Als Veröffentlichung gilt der Folgetag 20:00 Ortszeit
  (GIE: 19:30 MEZ). Historie ab 2011, laut GIE vollständig ab 2016.
- Eurostat je Monat: `gas_storage_<gebiet>_m` (Schlussbestand Erdgas im Inland, aus TJ
  Brennwert in TWh umgerechnet). Der Bestand am Monatsende steht am Beginn des Folgemonats,
  als Veröffentlichung gelten 90 Tage danach. Historie ab 2008. Die Werte können von
  `gas_storage_<gebiet>` abweichen (eigene Abgrenzung), daher eigener Code.

LNG je Gebiet (`de`, `nl`, `be`, `fr`, `eu`; Rotterdam, Zeebrugge und Dunkerque liefern auch
nach Deutschland), ALSI je Gastag: `lng_inventory_<gebiet>` (LNG in den Tanks am Ende des
Gastags, GWh), `lng_sendout_<gebiet>` (Ausspeisung ins Netz, GWh/d), `lng_dtmi_<gebiet>`
(erklärte Tankkapazität, GWh), `lng_dtrs_<gebiet>` (erklärte Ausspeisekapazität, GWh/d).
Historie ab 2012, für DE ab Dezember 2022 (Wilhelmshaven). Geschätzte Tage (Status `E`)
schreibt ALSI für DE teils mit dem Vortageswert fort; sie werden wie bei AGSI+ 14 Tage lang neu
abgerufen.

Eurostat-Monatsmengen am Monatsbeginn (TWh, Suffix `_m`), als Veröffentlichung gelten
90 Tage nach Monatsende:

- Bilanz je Speicher-Gebiet (`nrg_cb_gasm`): `gas_import_<gebiet>_m`, `gas_export_<gebiet>_m`,
  `gas_production_<gebiet>_m`, `gas_consumption_<gebiet>_m` (Inlandsverbrauch),
  `gas_power_heat_<gebiet>_m` (Einsatz in Strom- und Wärmeerzeugung der Versorger),
  `gas_stock_change_<gebiet>_m` (Einspeicherung positiv; Verbrauch = Förderung + Import −
  Export − Speicheränderung).
- Importe nach Herkunft für `de` und `eu` (`nrg_ti_gasm`): `gas_import_<gebiet>_<herkunft>_m`
  mit `no`, `ru`, `us`, `qa`, `dz`, `uk`, `nl`, `be` und `nsp` (nicht angegeben). DE meldet
  seit 2022 vor allem Norwegen, Niederlande und Belgien als Herkunft; die eigentliche
  Herkunft des LNG zeigt die EU-Reihe.

Öl und Steinkohle von Eurostat je Monat (Suffix `_m`, Mengen in kt, Zeitstempel wie beim Gas):

- Rohöleinfuhr DE über alle Felder (`nrg_ti_coifpm`, ab 2005): `oil_crude_import_price_de_m`
  (mittlerer CIF-Preis frei Grenze, USD/bbl) und `oil_crude_import_volume_de_m` (kbbl). Das
  ist der einzige freie Rohölpreis; Brent und WTI der EIA stammen von Thomson Reuters
  (`eia_reuters`).
- Rohölbilanz für `de` und `eu` (`nrg_cb_oilm`): `oil_crude_import_<gebiet>_m`,
  `oil_crude_refinery_intake_<gebiet>_m` (Raffinerieeinsatz), `oil_crude_stock_change_<gebiet>_m`
  (Aufbau positiv).
- Schlussbestände im Inland (`nrg_stk_oilm`, ab 2013): `oil_stock_crude_<gebiet>_m` und
  `oil_stock_products_<gebiet>_m` (Mineralölprodukte), am Beginn des Folgemonats.
- Rohöl nach Herkunft für DE (`nrg_ti_oilm`): `oil_crude_import_de_<herkunft>_m` mit `no`, `us`,
  `kz`, `ly`, `uk`, `ru`, `iq`, `ng`, `az` und `sa`.
- Steinkohle für `de` und `eu` (`nrg_cb_sffm`): `coal_hard_import_<gebiet>_m`,
  `coal_hard_import_non_eu_<gebiet>_m`, `coal_hard_consumption_<gebiet>_m`
  (Bruttoinlandslieferung; DE meldet hier die Einfuhr) und `coal_hard_power_heat_<gebiet>_m`
  (Einsatz der Versorger in Strom- und Wärmeerzeugung), dazu `coal_hard_stock_eu_m`. DE meldet
  seit 2019 keine Kohlebestände (Wert 0), daher fehlt `coal_hard_stock_de_m`. Kohle nach
  Herkunft veröffentlicht Eurostat nur jährlich.

Die Ölzahlen für DE erscheinen etwa zwei Monate nach Monatsende (Veröffentlichung wie beim Gas
nach 90 Tagen angesetzt). Die EU-Summen für Öl und alle Kohlereihen kommen bis zu vier Monate
später; für sie gelten 150 Tage (Kinds `FLOW_MONTHLY_SLOW`, `STOCK_MONTHLY_SLOW`) und
„Reihe veraltet“ erst nach 240 Tagen (Migration `0014_freshness_eurostat_fuels`).

Tägliche Flüsse an den Grenzübergangspunkten gibt es nur bei ENTSOG; dessen
Nutzungsbedingungen enthalten keine offene Lizenz und untersagen leistungsmindernde
automatische Abrufe, deshalb ist ENTSOG nicht angebunden.

## Formatprüfung und Alarme

Jede Quelle prüft den Aufbau ihrer Antwort (Blätter, Spaltenköpfe, Einheiten, Reihen-IDs).
Weicht er ab, schreibt sie nichts und meldet `status = 'format'` (Log `energy.format_changed`).
Der letzte Ausgang je Quelle und Datensatz steht in `meta.energy_status`, der jüngste Wert je
Reihe in der Sicht `energy.series_freshness`. Grafana (`config/grafana/provisioning/alerting`)
schickt daraus E-Mails:

- **Format geändert:** sofort.
- **Abruf scheitert seit 24 h:** letzter erfolgreicher Abruf älter als 24 h.
- **Reihe veraltet:** jüngster Wert älter als erwartet (Tageswerte 7 Tage, Wochenwerte
  21 Tage, Monatswerte 75 Tage, Eurostat 150 Tage, Öl der EU und Kohle von Eurostat 240 Tage,
  STEO-Vorläufe 400 Tage, weil lange Vorläufe nur in den ersten Ausgaben eines Jahres
  vorkommen), etwa weil sich eine Download-Adresse geändert hat.
- **Ist-Last korrigiert:** eine Quelle hat Ist-Lastwerte, die älter als 12 h waren, um mehr als
  1 % geändert oder entfernt (Hinweis, keine Störung).

Bei „Reihe veraltet“ und „Ist-Last korrigiert“ sind die Labels nur Quelle bzw. Quelle und
Reihe; Alter, Anzahl und größte Änderung stehen als Zahlen in der Beschreibung. Eine wechselnde
Textspalte würde zum Label und bei jeder Änderung ein neues FIRING samt RESOLVED auslösen. Bei
„Format geändert“ und „Abruf scheitert“ bleibt die Fehlermeldung bewusst Label, weil Grafana
Text nur über Labels in die Mail bringt; ändert sich der Text, kommt dort ein neues Paar. Scheitert eine Abfrage,
bleibt der letzte Zustand stehen (`execErrState: KeepLast`).

SMTP-Zugang und Empfänger in `.env`: `PDB_SMTP_HOST` (mit Port), `PDB_SMTP_USER`,
`PDB_SMTP_PASSWORD`, optional `PDB_SMTP_FROM` und `PDB_SMTP_STARTTLS`, dazu `PDB_ALERT_EMAIL`.
Ohne `PDB_SMTP_HOST` bleibt der Versand aus; die Alarme sind dann nur in Grafana sichtbar.

## Betrieb

```sh
energy-ingest sources                          # aktive Quellen und Datensätze
energy-ingest sync                             # Fenster um heute einmal abgleichen
energy-ingest sync --watch 900                 # Dauerbetrieb (Compose-Dienst energy-ingest)
energy-ingest backfill 2015-01-01 2026-10-01   # Historie gezielt nachladen
energy-ingest --source smard backfill 2024-01-01 2024-02-01 --dataset da_price_de_lu
energy-ingest check --days 14                  # Quellen gegeneinander prüfen (Stundenmittel)
```

Im Dauerbetrieb gleicht der Dienst alle 15 min das Fenster von drei Tagen zurück bis zwei
Tage voraus ab, prüft die Quellen gegeneinander (Warnung `energy.sources_disagree` ab 5 %
Abweichung) und lädt danach einige Blöcke Historie nach, neueste zuerst, reihum je Quelle,
bis `PDB_ENERGY_BACKFILL_FROM` (Vorgabe 2015-01-01) erreicht ist. `meta.energy_fetch` hält
je Block fest, bis wohin er geladen ist; geladen gilt nur, was mindestens sieben Tage alt
ist (`PDB_ENERGY_FINAL_AFTER_DAYS`). Der jüngste Block reicht meist über diese Grenze: Er
wird bis zur Grenze geladen und danach einmal am Tag ab dem bisherigen Stand fortgesetzt,
damit zwischen dem Abgleichfenster und den fertigen Blöcken keine Lücke bleibt. Geladenes
wird nicht erneut abgerufen (`--force` erzwingt es).

Einstellungen (Umgebung bzw. `.env`): `PDB_ALLOW_ENTSO_E`, `PDB_ALLOW_NETZTRANSPARENZ`,
`PDB_ALLOW_EIA_REUTERS`, `PDB_ALLOW_THE`, `PDB_ALLOW_REGELLEISTUNG`, `PDB_EIA_API_KEY`, `PDB_GIE_API_KEY`, `PDB_ENTSOE_TOKEN`, `PDB_NETZTRANSPARENZ_CLIENT_ID`,
`PDB_NETZTRANSPARENZ_CLIENT_SECRET`, `PDB_ENERGY_SOURCES`
(JSON-Liste), `PDB_ENERGY_LOOKBACK_DAYS`, `PDB_ENERGY_HORIZON_DAYS`,
`PDB_ENERGY_BACKFILL_FROM`, `PDB_ENERGY_BACKFILL_CHUNKS_PER_CYCLE`,
`PDB_ENERGY_CHECK_REL_THRESHOLD`.

## Lizenzen der Daten

SMARD: CC BY 4.0, Bundesnetzagentur | SMARD.de. Energy-Charts: CC BY 4.0 mit Quellenangabe
Energy-Charts.info, soweit nicht anders angegeben (API-Dokumentation v2.0); die Preise DE-LU
stammen von SMARD und stehen laut `license_info` unter CC BY 4.0, andere Gebotszonen nicht.
ENTSO-E:
Nutzungsbedingungen der Transparency Platform, frei (CC BY 4.0) nur die „List of Data available
for free re-use“. Netztransparenz und regelleistung.net: keine Lizenz veröffentlicht,
Vervielfältigung nur mit Zustimmung der ÜNB, soweit nicht gesetzlich gestattet (Klasse „nur
Training“). Die Vermerke stehen in `meta.source.license`, die Einordnung in `meta.source.free`
und `meta.source.train`. GIE AGSI+ und ALSI: keine formale
Lizenz, laut Nutzungsregel der API beliebig weiterverwendbar mit Quellenangabe „GIE AGSI+“ bzw.
„GIE ALSI“. EIA Short-Term Energy Outlook: Prognosen gemeinfrei. Eurostat:
CC BY 4.0.
