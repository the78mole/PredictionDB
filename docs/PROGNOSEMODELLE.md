# Prognosemodelle: Last DE und Day-Ahead-Preis DE-LU

Dieses Dokument beschreibt die Prognosemodelle von PredictionDB für Anwender, die den Stack
selbst betreiben: was sie vorhersagen, wie sie aufgebaut sind, welche Daten sie zu welchem
Zeitpunkt sehen, wie Training, Bewertung und Freigabe ablaufen und mit welchen Strategien die
Güte verbessert wird. Die Grundsatzentscheidungen stehen in
[ARCHITEKTUR.md](ARCHITEKTUR.md) Kap. 7.1 bis 7.4 und 7.7, der Code in
[`services/ml_train`](../services/ml_train/README.md), die Backtest-Ergebnisse unter
[`docs/analysen/prognose-de-lu-v1/`](analysen/prognose-de-lu-v1/README.md).

## Inhalt

1. [Steckbrief](#1-steckbrief)
2. [Architektur im Überblick](#2-architektur-im-überblick)
3. [Technische Daten](#3-technische-daten)
4. [Interner Aufbau](#4-interner-aufbau)
5. [Wissen zum Ausgabezeitpunkt (Leakage-Schutz)](#5-wissen-zum-ausgabezeitpunkt-leakage-schutz)
6. [Training](#6-training)
7. [Bewertung, Champion/Challenger und Freigabe](#7-bewertung-championchallenger-und-freigabe)
8. [Betrieb: Inferenz, Registry, Dashboard](#8-betrieb-inferenz-registry-dashboard)
9. [Optimierungsstrategien](#9-optimierungsstrategien)
10. [Modellkonfigurationen und Varianten](#10-modellkonfigurationen-und-varianten)
11. [Bekannte Grenzen](#11-bekannte-grenzen)
12. [Referenz der Konfigurationsdatei](#12-referenz-der-konfigurationsdatei)

## 1. Steckbrief

| | |
|---|---|
| Zielgrößen | Netzlast DE (`load_actual`) und Day-Ahead-Preis DE-LU (`da_price_de_lu`) |
| Hilfsziele | Einspeisung Wind an Land, Wind auf See, PV (`gen_wind_onshore`, `gen_wind_offshore`, `gen_solar`) |
| Ausgabe | Quantile P10, P50, P90 je Stunde |
| Horizont | ganze Liefertage D+1 bis D+7 in Ortszeit (je 23, 24 oder 25 Stunden); `de_lu_v2` ab 11/2026 D+0 bis D+15, also 16 Tage (Stunden hinter dem Ende des GFS-Laufs, 384 h nach Laufzeit, fallen weg) |
| Ausgabezeitpunkt | täglich 08 UTC, also vor dem Gebotsschluss der Day-Ahead-Auktion (12 Uhr Ortszeit) |
| Modelltyp | Gradient Boosting (LightGBM) mit Quantil-Verlust, zweistufig |
| Varianten | `de_lu_v1`: `kalender` (ohne Wetter, Maßstab) und `wetter` (mit GFS-Features je Technologie); `de_lu_v2`: zusätzlich freie Reihen als Merkmalsgruppen ([10.2](#102-de_lu_v2)) |
| Konfiguration | [`config/ml/de_lu_v1.yaml`](../config/ml/de_lu_v1.yaml), [`config/ml/de_lu_v2.yaml`](../config/ml/de_lu_v2.yaml) |
| Ergebnis (D+1, 2024 bis 10/2026, ohne Wetter) | Last MAE 1,73 GW (ENTSO-E-Prognose 1,98 GW), Preis MAE 26,3 €/MWh (Vortagespreis 26,1 €/MWh) |

Gradient Boosting ist bewusst das erste Modell: Es trainiert in Minuten auf einer CPU, ist
robust gegen fehlende Werte und setzt den Maßstab, den ein späteres neuronales Netz (TFT, TiDE,
siehe [Abschnitt 9.3](#93-geplant)) schlagen muss.

## 2. Architektur im Überblick

```mermaid
flowchart LR
    subgraph GOLD["Gold (Postgres/TimescaleDB)"]
        EV[("energy.value_best<br/>Last, Erzeugung, Preise")]
        NWP[("feat.nwp_value<br/>GFS-Features je Cluster")]
        CAP[("assets.capacity_daily<br/>Bestand je Technologie")]
    end
    EV & NWP & CAP -- "ml-train snapshot" --> SN["Snapshot<br/>Parquet + manifest.json"]
    SN --> FB["FeatureBuilder<br/>Merkmale je Ausgabe<br/>und Zielstunde"]
    FB --> S1["Stufe 1<br/>Last, Wind an Land,<br/>Wind auf See, PV"]
    S1 -- "P50 + Residuallast" --> S2["Stufe 2<br/>Preis"]
    FB --> S2
    S1 & S2 -- "ml-train backtest" --> BT["Backtest<br/>Expanding Window"]
    S1 & S2 -- "ml-train fit" --> REG[("Registry<br/>s3://ml-artifacts/models")]
    BT --> REG
    REG -- "ml-train predict<br/>(Dienst ml-predict)" --> FC[("fcst.prediction")]
    REG -- "registry sync" --> META[("meta.model_version,<br/>model_metric, model_event")]
    FC & META --> GF["Grafana<br/>Prognose und Energiedaten"]
```

Die Bausteine:

- **Snapshot** (`ml_train.snapshot`): Alle Eingänge eines Trainings als drei Parquet-Dateien
  (`energy`, `weather`, `capacity`) mit `manifest.json` (Zeitraum, Clusterversion, SHA-256 je
  Datei, `snapshot_id`). Training und Backtest lesen nur den Snapshot und brauchen deshalb
  keine Datenbank. Sie laufen auf dem Server, einem Laptop oder einer gemieteten GPU-Instanz.
- **FeatureBuilder** (`ml_train.dataset`): bildet für jeden Ausgabezeitpunkt und jede Zielstunde
  eine Zeile mit genau den Werten, die zum Ausgabezeitpunkt bekannt waren.
- **TwoStageModel** (`ml_train.models`): Stufe 1 und Stufe 2 aus je drei Quantil-Modellen pro
  Zielgröße.
- **Backtest** (`ml_train.backtest`): rollierende Prüfung gegen einfache Verfahren und die
  Prognosen der Übertragungsnetzbetreiber (ÜNB).
- **Registry** (`ml_train.registry`): Ablage der Modellversionen mit Rollen (Champion,
  Challenger, Baseline, Vorgänger) und der Freigaberegel.
- **Inferenz** (`ml_train.predict`, Dienst `ml-predict`): rechnet stündlich alle aktiven
  Versionen und schreibt nach `fcst.prediction`.

## 3. Technische Daten

| Kennwert | `de_lu_v1` |
|---|---|
| Bibliothek | LightGBM 4 (Python-Paket `lightgbm`), Python ab 3.12 (Image: 3.14), Abhängigkeiten über uv |
| Modelle je Version | 15 Booster: 5 Zielgrößen × 3 Quantile (Stufe 1: 4 × 3, Stufe 2: 1 × 3) |
| Zusätzlich im Training | 12 Hilfs-Booster (4 Stufe-1-Ziele × 3 Blöcke, nur P50) für die Out-of-Fold-Eingänge der Stufe 2; werden nicht gespeichert |
| Bäume je Booster | 400 (`n_estimators`), ohne Early Stopping |
| Blätter je Baum | höchstens 63 (`num_leaves`), mindestens 50 Zeilen je Blatt |
| Lernrate | 0,05 |
| Regularisierung | Zeilen-Stichprobe 80 % je Baum, Merkmals-Stichprobe 80 %, L2 = 1,0 |
| Merkmale | Variante `kalender`: rund 50 in Stufe 1, dazu 5 Stufe-1-Eingänge in Stufe 2; Variante `wetter`: rund 30 Wetterspalten mehr |
| Zeile | ein Paar (Ausgabezeitpunkt, Zielstunde); je Ausgabetag rund 168 Zeilen (7 Liefertage × 24 h) |
| Trainingsumfang | Variante `kalender` ab 08.10.2018, jeder zweite Ausgabetag: rund 240 000 Zeilen bis Mitte 2026 |
| Trainingsdauer | 2 bis 3 Minuten je Variante auf einer üblichen Laptop-CPU (Backtest-Testfenster 2024–2026: 126 bis 165 s) |
| Inferenzdauer | Sekunden je Version und Ausgabezeitpunkt |
| Hardware | CPU genügt; im Compose-Profil `ml` begrenzt `ML_TRAIN_CPUS` (Vorgabe 4) den Trainings-Container |
| Ablageformat | LightGBM-Textmodelle je Ziel und Quantil, `model.json` (Merkmalslisten, Normierung), `manifest.json`, `backtest.parquet` |
| Reproduzierbarkeit | fester Seed 42; jede Version trägt Konfig-Hash, Snapshot-ID, Clusterversion und Git-Commit |

## 4. Interner Aufbau

### 4.1 Zeilen: Ausgabezeitpunkt × Zielstunde

Ein Trainingsbeispiel ist das Paar (`issue_time`, `ts`): eine Prognose, ausgegeben zum Zeitpunkt
`issue_time`, für die Stunde ab `ts` (UTC, Intervallbeginn). Für jeden Ausgabetag entstehen
Zeilen für die Liefertage in `issue.lead_days`, jeweils alle Stunden des Tages in Ortszeit
Europe/Berlin. Die Zeitumstellung ergibt daher Tage mit 23 bzw. 25 Zeilen.

Ausgegeben wird im Training einmal je Tag. Ist `issue.hours_utc` gesetzt (in `de_lu_v2`
`[2, 8, 14, 20]`), wechselt die Ausgabestunde reihum von Tag zu Tag (Tag n nimmt
`hours_utc[n mod 4]`). So sieht das Modell alle Tageszeiten, zu denen `ml-predict` im Betrieb
stündlich rechnet, mit dem jeweils dann jüngsten Wetterlauf und Wissensstand, ohne dass die
Zeilenzahl wächst. Ohne `hours_utc` gilt `issue.hour_utc` (in `de_lu_v1` 08 UTC).

Vorlauftag 0 ist der **Rest des Ausgabetags**: nur die Stunden ab `issue_time`. Werte, die zum
Ausgabezeitpunkt schon bekannt sind (der Day-Ahead-Preis von D+0 immer, der von D+1 ab 13 Uhr
Ortszeit), sind keine Trainingsziele. In der Vorhersage ersetzt das Modell sie in allen
Quantilen durch den bekannten Wert, ein Band gibt es dort also nicht.

Ein einziges Modell deckt alle Vorläufe ab. Der Vorlauf steckt als Merkmal (`lead_day`,
`lead_h`) in jeder Zeile, sodass das Modell selbst lernt, wie viel Gewicht es Lags und Wetter
bei langem Vorlauf noch geben kann.

### 4.2 Merkmalsgruppen

| Gruppe | Spalten | Inhalt |
|---|---|---|
| `calendar` | `hour`, `dow`, `weekend`, `month`, `doy_sin`, `doy_cos`, `holiday_share`, `holiday_national`, `bridge_day`, `christmas`, `dst`, `day_len_h`, `lead_day`, `lead_h` | Stunde und Wochentag in Ortszeit, Jahreszeit als Sinus/Kosinus, Feiertagsanteil (Bevölkerungsanteil der Länder, für die der Tag gesetzlicher Feiertag ist, Destatis 2023), bundesweiter Feiertag, Brückentag, Weihnachten bis Neujahr, Sommerzeit, astronomische Tageslänge bei 51° N, Vorlauf |
| `capacity` | `cap_<technologie>`, `cap_pv` | installierte Leistung je Technologie in DE aus dem MaStR (Clusterversion des Snapshots), am Liefertag |
| `lags` | `lag_<reihe>_day`, `_week`, `_mean_day`, `_mean_7d`, `_last` | für alle Zielgrößen und die Residuallast: gleiche Stunde am letzten vollständig bekannten Tag, gleiche Stunde in der jüngsten bekannten Vorwoche, Tagesmittel des letzten vollständigen Tags, 7-Tage-Mittel, letzter bekannter Stundenwert |
| `weather` | `wx_<technologie>_<feature>`, `wx_interp`, `wx_lead_h` | GFS-Features je Technologie, über die MaStR-Cluster zusammengefasst (siehe unten), Kennzeichen für interpolierte Stunden, Vorlauf des Wetterlaufs |
| `gefs` | `wx_en_<region>_<kennzahl>`, `wx_en_lead_h` | nur `de_lu_v2`: GEFS-Ensemble (31 Mitglieder) in den DE-Regionen nach Anlagenbestand, je Größe Mittel, Streuung und P10/P90 über die Mitglieder (siehe unten), Vorlauf des GEFS-Laufs |
| `nwp_version` | `wx_gfs_v` | GFS-Hauptversion des genutzten Wetterlaufs (13 bis 16). Läufe vor dem 22.03.2021 12Z stammen aus NCAR GDEX; der 10-m-Wind hat beim Wechsel auf v16 einen Bias-Sprung ([analysen/gfs-v15-v16](analysen/gfs-v15-v16/README.md)). Nur nötig, wenn das Training Läufe mehrerer Versionen enthält; derzeit in keiner Variante |
| `stage1` | `s1_load_actual`, `s1_gen_*`, `s1_residual_load` | nur Stufe 2: P50 der Stufe 1 und daraus Residuallast = Last − Wind an Land − Wind auf See − PV |

Dazu kommen ab `de_lu_v2` Reihengruppen aus der Konfiguration (`series_groups`, [10.2](#102-de_lu_v2)).

**Lags über die Zeitumstellung.** `_day` und `_week` greifen standardmäßig k·24 h zurück. Für
Reihen in `lag_local_time` (in `de_lu_v1`/`v2`: die Last) nehmen sie stattdessen dieselbe
Uhrzeit in Ortszeit, die doppelte Stunde im Oktober gemittelt. Sonst liegt der Morgenanstieg
der Last nach einer Umstellung eine Woche lang eine Stunde daneben. PV folgt dem Sonnenstand und
bleibt deshalb bei k·24 h; Preis und Residuallast sind in beiden Varianten gleich gut. Befund in
[analysen/zeitumstellung](analysen/zeitumstellung/README.md).

**Wetter-Features.** `wx-process` rechnet jeden GFS-Lauf auf die Anlagen-Cluster aus dem MaStR
um (ARCHITEKTUR.md 7.5). Je Technologie stehen bereit:

| Technologie | Features |
|---|---|
| `wind_on`, `wind_off` | `t2m`, `wind_speed_10m`, `wind_speed_100m`, `wind_speed_hub` (Höhenprofil auf Nabenhöhe), `wind_cf` (generische Leistungskurve), `wind_power` (MW), `gust` |
| `pv_ground`, `pv_roof` | `t2m`, `ghi`, `pv_cf` (Strahlung mit Temperaturkorrektur, Performance Ratio 0,85), `pv_power` (MW), `cloud_cover`, `snow_fraction` |
| `hydro` | `t2m`, `precip`, `snow_fraction` |
| `biomass` | `t2m` |

Der Snapshot fasst die Cluster einer Technologie zusammen: Leistungsgrößen (`*_power`) als Summe,
alle anderen mit der installierten Leistung gewichtet gemittelt. Wetter liegt im Snapshot in
den nativen GFS-Schritten (stündlich bis 120 h, danach dreistündlich). Erst die Merkmalsbildung
füllt auf Stunden auf (Interpolation beim Lesen): Momentanwerte linear, Intervallgrößen wie
Strahlung oder Niederschlag gelten für das ganze Intervall bis zum Schritt. Auf die
Energiestunde `[ts, ts+1h)` passen der Intervallwert mit Gültigkeit `ts+1h` und das Mittel der
Momentanwerte bei `ts` und `ts+1h`.

**GEFS-Ensemble (Gruppe `gefs`).** `wx-exchange` verdichtet jeden GEFS-Lauf (nur 00Z,
6-stündlich bis 384 h) je Region zu Mittel, Streuung und P10/P90 über die 31 Mitglieder
([WETTERDATEN.md](WETTERDATEN.md) Kap. 3). `de_lu_v2` nutzt die vier DE-Regionen aus
`regions_v2` (`ensemble_weather` in der Konfiguration):

| Region | Kennzahlen |
|---|---|
| `DE:wind_on` (Wind an Land nach Bestand, Nabenhöhe 120 m) | `wind_cf_mean`, `wind_cf_std`, `wind_cf_p10`, `wind_cf_p90` |
| `DE:wind_off` (Wind auf See) | `wind_cf_mean`, `wind_cf_std` |
| `DE:pv` (PV nach Bestand) | `pv_cf_mean`, `pv_cf_std`, `pv_cf_p10`, `pv_cf_p90` |
| `DE:area` (Fläche DE) | `t2m_mean`, `t2m_std` |

Der GEFS-Lauf wird unabhängig vom GFS-Lauf gewählt: der jüngste 00Z-Lauf mit
`run_time + ensemble_weather.delay_h` (8 h) vor dem Ausgabezeitpunkt. Bei Ausgabe 08 UTC ist das
der Lauf desselben Tags, bei 02 UTC der vom Vortag. Die 6-h-Schritte werden wie GFS auf Stunden
aufgefüllt; `pv_cf` ist ein Mittel über die 6 h vor dem Schritt und gilt für dieses Intervall.

### 4.3 Stufe 1: Last, Wind und PV

Je Zielgröße drei LightGBM-Booster (P10, P50, P90) mit den Gruppen der Variante ohne `stage1`.

- **Last** wird direkt in MW gelernt.
- **Wind und PV** werden als **Kapazitätsfaktor** gelernt: Ziel geteilt durch die installierte
  Leistung (`normalize_by`), die Prognose wird danach wieder mit der Leistung am Liefertag
  multipliziert. Die Spalten `cap_*` sind für diese Ziele kein Merkmal (Begründung in
  [9.1](#91-umgesetzt)).

### 4.4 Stufe 2: Preis

Der Preis bekommt alle Merkmale der Stufe 1 und zusätzlich deren P50-Prognosen sowie die daraus
gerechnete Residuallast. Die Residuallast ist der wichtigste Preistreiber: Je weniger Wind und
PV die Last decken, desto teurere Kraftwerke setzen den Preis.

Der Preis wird **relativ zum Tagesmittel des letzten bekannten Liefertags** gelernt
(`center: lag_da_price_de_lu_mean_day`). Das Modell lernt also Abweichungen vom aktuellen
Preisniveau, nicht absolute Preise.

Varianten mit `scale` teilen diese Abweichung zusätzlich durch eine Niveauspalte, in `de_lu_v2`
durch den Grenzkostenindex `gk_niveau` (`scale: {da_price_de_lu: gk_niveau}`). Gelernt wird dann
`(Preis − Tagesmittel) / gk_niveau`, die Prognose wird mit dem Niveau zum Ausgabezeitpunkt
zurückgerechnet. So skalieren die Ausschläge mit dem Brennstoff- und CO₂-Niveau, auch über das
Niveau der Trainingszeit hinaus, das Bäume sonst nicht erreichen.

**Merit-Order-Basis und Knappheit** (`merit_order`, `scarcity_weight`, `calibrate_residual_gw`
je Variante, [`merit_order.py`](../services/ml_train/src/ml_train/merit_order.py)). Bäume bleiben
in Lagen, die selten oder nie im Training vorkamen, unter dem Gelernten. Am 03.12.2026 lag die
Residuallast bei bis zu 68,5 GW, der Preis bei 558 statt der prognostizierten 297 €/MWh
([Analyse](analysen/prognosefehler-2026-12-03/README.md)). Deshalb passt das Training eine glatte
Angebotskurve an, Preis durch `gk_niveau` über der Ist-Residuallast R in GW:
`z(R) = a + b·R + c·max(0, R − k)²`, Knick k zwischen 46 und 66 GW, gewichteter Median über
die Lieferstunden ab 25 GW, das jüngste Jahr fünffach (der Knick wandert mit dem Kraftwerkspark).
Stufe 2 bekommt daraus bei der prognostizierten Residuallast `mo_preis` (Kurvenpreis), `mo_preis_ens`
(Erwartungswert über die GEFS-Streuung der Residuallast; oberhalb des Knicks höher, weil die Kurve
dort konvex ist) und `mo_preis_hoch` (Kurve beim P90 der Residuallast). Mit `merit_order: basis`
ersetzt `mo_preis` das Tagesmittel als Bezug: gelernt wird `(Preis − mo_preis) / gk_niveau`; mit `misch` ist der Bezug `mo_misch`, das Mittel aus Kurvenpreis und Tagesmittel, gelernt wird `(Preis − mo_misch) / gk_niveau`. Die
Kurve trägt die Prognose auch dorthin, wo das Training kaum Stunden hatte. `scarcity_weight` w
gewichtet Preiszeilen mit `1 + w · min(2, max(0, (R − 50 GW) / 10 GW))`, und
`calibrate_residual_gw` verschiebt P10/P90 nach der Kalibrierung je Vorlauftag zusätzlich je
Klasse der prognostizierten Residuallast ([BACKTEST.md Kap. 6](BACKTEST.md)).

**Out-of-Fold-Eingänge.** Würde Stufe 2 im Training mit Stufe-1-Prognosen lernen, die auf
denselben Zeilen trainiert wurden, wären diese Eingänge zu gut, und Stufe 2 würde ihnen im
Betrieb zu sehr vertrauen. Deshalb teilt das Training die Ausgabetage in drei zeitlich
zusammenhängende Blöcke (`oof_folds`), trainiert je Block ein P50-Modell auf den beiden anderen
und nutzt dessen Prognose für den ausgelassenen Block. Im Betrieb kommen die Eingänge aus den
regulären Stufe-1-Modellen.

**Korrektur des Medians der Stufe 1** (`calibrate_median` je Variante, Liste von Stufe-1-Zielen).
Die Out-of-Fold-Prognosen zeigen auch, wo ein Stufe-1-Median systematisch daneben liegt. Wind lag
im Backtest bei D+1–2 und prognostizierten 3–7,5 GW im Mittel 1,0–1,3 GW über dem Ist, im
Winter 2026 in Flauten noch deutlich mehr ([Analyse](analysen/abweichungen-2026-11-30-bis-12-13/README.md)).
Je Vorlauftag werden die Out-of-Fold-Zeilen nach ihrer Prognose (im Lernraum, also als
Kapazitätsfaktor) in bis zu 20 gleich große Klassen mit mindestens `calibration.min_rows` Zeilen
geteilt. Je Klasse gilt der Median der Ist-Werte als korrigierter Wert, nach oben monoton gemacht;
dazwischen wird linear gerechnet, außerhalb gilt die Korrektur der Randklasse. Die Korrektur
verschiebt alle Quantile des Ziels gleich und gilt schon für die Out-of-Fold-Eingänge, mit denen
Stufe 2 lernt. Die Kalibrierung der äußeren Quantile (unten) setzt danach an.

```mermaid
flowchart TB
    subgraph TR["Training"]
        D["Trainingszeilen"] --> B1["Block A"] & B2["Block B"] & B3["Block C"]
        B2 & B3 -- "P50-Modell" --> O1["OOF-Prognose für A"]
        B1 & B3 -- "P50-Modell" --> O2["OOF-Prognose für B"]
        B1 & B2 -- "P50-Modell" --> O3["OOF-Prognose für C"]
        O1 & O2 & O3 --> S2T["Stufe 2 lernt mit<br/>realistischem Stufe-1-Fehler"]
    end
    subgraph BE["Betrieb"]
        S1B["Stufe 1 (alle Zeilen trainiert)"] -- "P50" --> S2B["Stufe 2"]
    end
```

### 4.5 Quantile

Jedes Quantil ist ein eigener Booster mit Pinball-Verlust (LightGBM-Ziel `quantile`, `alpha` =
0,1, 0,5 bzw. 0,9). Weil die drei Booster unabhängig lernen, können sich ihre Werte in
einzelnen Stunden kreuzen. Die Vorhersage lässt P50 deshalb unverändert und begrenzt P10 nach
oben und P90 nach unten auf P50, sodass immer P10 ≤ P50 ≤ P90 gilt. Bis 11/2026 wurden die drei
Werte stattdessen sortiert; schob die Kalibrierung P90 unter P50, wurde so das verschobene P90
zum Median (Befund in [`analysen/champion-schwaechen-d15`](analysen/champion-schwaechen-d15/README.md)).

**Kalibrierung je Vorlauftag** (Block `calibration`, in `de_lu_v2` 12 Monate): Ungekalibriert
enthielt das Band P10–P90 nur 55–70 % statt 80 % der Ist-Werte. Vor dem eigentlichen Training
lernt das Modell deshalb einmal ohne die letzten `months` Monate und sagt diese voraus
(konformale Quantilkalibrierung). Je Ziel, Vorlauftag und Quantil (außer P50) wird die
Verschiebung bestimmt, mit der der Anteil der Ist-Werte unter dem Quantil genau dem Soll
entspricht. Gerechnet wird im Modellraum, also nach Kapazitäts- und Niveaunormierung, damit die
Verschiebung mit Bestand und Preisniveau mitwächst. Vorlauftage mit weniger als `min_rows`
Zeilen bleiben unverändert. Danach wird auf allen Daten trainiert; die Verschiebungen werden mit
dem Modell gespeichert und vor dem Begrenzen der Quantile addiert. Für Stufe 2 nutzt die
Kalibrierung Stufe-1-Werte des Kalibriermodells, wie im Betrieb. Kosten: etwa doppelte
Trainingszeit. Im Backtest wird jedes Testfenster genauso kalibriert, die Abdeckung dort ist also
ehrlich.

### 4.6 Vergleichsverfahren

Im Backtest laufen auf denselben Zeilen mit:

| Verfahren | Methode im Ergebnis | Inhalt |
|---|---|---|
| Letzter bekannter Tag | `naive_day` | gleiche Stunde am letzten vollständig bekannten Tag (beim Preis meist der Liefertag D selbst) |
| Vorwoche | `naive_week` | gleiche Stunde in der jüngsten bekannten Vorwoche |
| ÜNB/ENTSO-E | `bench_<reihe>` | Day-Ahead-Prognosen der ÜNB für Last, Wind und PV, nur für D+1 (so werden sie veröffentlicht) |

Die ÜNB-Prognosen sind in `de_lu_v1` nur Vergleich, nie Merkmal. In `de_lu_v2` ist die
Lastprognose der ÜNB zusätzlich Merkmal (Gruppe `lastprognose`, nur D+1 und erst ab 10 Uhr am
Vortag), bleibt aber auch Vergleichsverfahren.

## 5. Wissen zum Ausgabezeitpunkt (Leakage-Schutz)

Ein Modell, das im Training Werte sieht, die zum Ausgabezeitpunkt noch gar nicht veröffentlicht
waren, sieht im Backtest besser aus, als es im Betrieb ist. Jede Merkmalsspalte wird deshalb
mit dem Wissensstand von `issue_time` gebildet:

| Daten | bekannt ab | Parameter |
|---|---|---|
| Ist-Werte (Last, Erzeugung, Residuallast) | Intervallende + 2 h | `issue.actual_delay_h` |
| Day-Ahead-Preis eines Liefertags | 13 Uhr Ortszeit am Vortag | `issue.price_known_local_hour` |
| GFS-Lauf | `run_time` + 6 h (vollständig verarbeitet) | `issue.nwp_delay_h` |
| GEFS-Lauf (nur 00Z) | `run_time` + 8 h (Gold verarbeitet, im Betrieb ca. 7 h) | `ensemble_weather.delay_h` |
| installierte Leistung | Stand des MaStR-Snapshots, auf Tage zurückgerechnet | – |
| Prognosen Dritter | v1 nur Vergleich; v2 Lastprognose der ÜNB ab 10 Uhr am Vortag | `series_groups.*.known_local_hour` |
| Monats- und Wochenwerte (Brennstoffe, Marktwerte, STEO) | Zeitpunkt `published` der Reihe | Modi `asof`, `outlook` |
| Grenzkostenindex | nur Stunden, deren Preis und Residuallast zum Ausgabezeitpunkt bekannt sind | Modus `grenzkosten` |

Bei Ausgabe um 08 UTC heißt das: Wetter kommt aus dem 00Z-Lauf desselben Tags, der Preis ist
bis einschließlich des laufenden Liefertags D bekannt, Last und Erzeugung bis etwa 05 UTC.
„Letzter vollständiger Tag“ ist für Last und Erzeugung deshalb der Vortag, für den Preis der
Tag D.

```mermaid
sequenceDiagram
    participant G as GFS 00Z
    participant E as Ist-Werte
    participant B as Börse (SDAC)
    participant M as Modell
    Note over G: run_time 00 UTC
    G->>M: verarbeitet ab ca. 06 UTC
    E->>M: Stunden bis ca. 05 UTC (Ende + 2 h)
    Note over M: issue_time 08 UTC:<br/>Prognose D+1 bis D+7
    Note over B: Gebotsschluss 12 Uhr Ortszeit
    B->>E: Preise D+1 ab 13 Uhr Ortszeit<br/>(für die Ausgabe am Folgetag)
```

Im Backtest gilt zusätzlich: Ziele, deren Stunde nach dem Trainingsende eines Testfensters liegt, sind
zum Beginn des Testfensters noch nicht bekannt und fallen aus dem Training (siehe 6.2).

## 6. Training

### 6.1 Ablauf

```bash
# 1. Snapshot aus der Datenbank (PDB_DATABASE_URL)
uv run ml-train snapshot --out .ml-data/snap --from 2015-01-01 --weather-from 2021-03-22

# 2. Backtest aller Varianten (Expanding Window)
uv run ml-train backtest --snapshot .ml-data/snap --out .ml-data/bt

# 3. Endgültiges Modell auf allen Daten trainieren und registrieren
uv run ml-train fit --snapshot .ml-data/snap --variant kalender --backtest .ml-data/bt \
    --role challenger

# 4. Gegen den Champion prüfen und ggf. freigeben
uv run ml-train registry evaluate <version>
uv run ml-train registry promote <version>
```

Im Compose-Stack laufen dieselben Befehle mit `docker compose --profile ml run --rm ml-train …`
(Arbeitsordner `/data` im Volume `ml-data`, Registry in `s3://ml-artifacts/models`). Ohne
Datenbankzugang, etwa auf einem Laptop oder einer Miet-GPU, genügt ein kopierter Snapshot. Die
Registry kann dann auch ein lokaler Ordner sein (`--registry` bzw. `PDB_ML_REGISTRY`).

### 6.2 Trainingsdaten

- **Beginn:** `train_from` der Variante, für `kalender` der Start der Gebotszone DE-LU am
  08.10.2018, für `wetter` der Beginn der GFS-Historie (23.03.2021). Ältere Preise gehören zur
  Gebotszone DE-AT-LU und sind nicht vergleichbar.
- **Ende:** letzter Ausgabetag mit Ist-Werten aller Zielgrößen minus `gap_days` (8 Tage). Damit
  liegen alle Zielstunden des Trainings vor dem ersten Ausgabetag, der geprüft wird.
- **Stride:** Nur jeder zweite Ausgabetag geht ins Training (`train_issue_stride: 2`).
  Aufeinanderfolgende Ausgaben überlappen zu sechs Siebteln in ihren Zielstunden. Jeder zweite
  Tag halbiert die Trainingszeit bei kaum weniger Information.
- **Wetter:** Die Variante `wetter` nutzt nur Ausgabezeitpunkte, zu denen ein verarbeiteter
  Wetterlauf vorlag (`requires_weather`).
- **Fehlende Ziele:** Zeilen ohne Ist-Wert (Datenlücken) fallen je Ziel aus dem Training.
  Fehlende Merkmale bleiben leer, LightGBM behandelt sie als eigenen Zweig.

### 6.3 Backtest (Expanding Window)

Ausführlich mit Diagrammen zu Testfenstergrenze, Kalibrierung, Kennzahlen, `backtest.parquet`
und Champion/Challenger: [BACKTEST.md](BACKTEST.md).

```mermaid
gantt
    dateFormat YYYY-MM-DD
    axisFormat %Y
    section Testfenster 0
    Training           :2018-10-08, 2023-12-24
    Test               :2024-01-01, 2024-06-30
    section Testfenster 1
    Training           :2018-10-08, 2024-06-23
    Test               :2024-07-01, 2024-12-31
    section Testfenster 2
    Training           :2018-10-08, 2024-12-24
    Test               :2025-01-01, 2025-06-30
    section Testfenster 5
    Training           :2018-10-08, 2026-06-23
    Test               :2026-07-01, 2026-10-21
```

Ab `backtest.test_from` wird der Zeitraum in Testfenstern zu `fold_months` Monaten geteilt. Je
Testfenster trainiert jede Variante neu mit allen Ausgabetagen bis 8 Tage vor Beginn des Testfensters und
wird auf allen Ausgabetagen des Testfensters (jeder Tag, kein Stride) geprüft. So entsteht für den
gesamten Testzeitraum eine Prognose, wie sie im Betrieb entstanden wäre, und das Modell wird
in jeder Jahreszeit mit unterschiedlich viel Historie geprüft.

Für einen kurzen Zeitraum, etwa solange die Wetterhistorie noch dünn ist, lassen sich
Testbeginn, Testfensterlänge und Stride überschreiben:

```bash
uv run ml-train backtest --snapshot .ml-data/snap --out .ml-data/bt-wx \
    --variant kalender --variant wetter --test-from 2026-09-15 --fold-months 1 --stride 1
```

Ergebnis im Ausgabeordner: `predictions.parquet` (alle Verfahren in Langform), `metrics.csv`
und `lauf.json` (Snapshot-ID, Konfig-Hash, Testfenster, Laufzeiten, Git-Commit).

### 6.4 Kennzahlen

| Kennzahl | Zweck |
|---|---|
| MAE, RMSE, Bias des P50 | Punktgüte, Ausreißer, systematischer Versatz |
| Pinball-Verlust, gemittelt über P10/P50/P90 | Güte der ganzen Verteilung, Hauptmaß für die Freigabe |
| Abdeckung P10–P90 | Anteil der Ist-Werte im Band; Soll 80 % |
| Fehler je Vorlauftag gegen Vorwoche (Dashboard) | ab welchem Vorlauf trägt ein Modell nichts mehr bei? |
| Rangkorrelation der Stunden je Liefertag (Spearman) | trifft der Preis die Reihenfolge günstiger und teurer Stunden? Wichtig für Lastverschiebung und Speicher |

Alle Kennzahlen werden je Verfahren, Ziel und Vorlauftag berechnet, zusätzlich nach
Jahreszeit und Jahr. Das Mittel über alle Vorläufe steht in `meta.model_metric` mit
`lead_day = -1`, weil 0 seit `hours_utc` der Rest des Ausgabetags ist (Migration 0021).
Vergleiche zwischen Verfahren laufen nur auf gemeinsamen Zeilen, also Stunden, für die alle
verglichenen Verfahren eine Prognose haben.

## 7. Bewertung, Champion/Challenger und Freigabe

Jede neue Version kommt als **Challenger** in die Registry (oder als `champion` bzw. `baseline`,
wenn ausdrücklich gewünscht). `registry promote` macht einen Challenger nur dann zum Champion,
wenn in jeder Horizontklasse („kurz“ D+0 bis D+7, „lang“ ab D+8) auf den gemeinsamen
Backtest-Zeilen gilt:

1. Gemittelt über alle Zielgrößen ist der relative Gewinn im Pinball-Verlust mindestens
   `min_gain` (Vorgabe 0). Die Zeilen zählen dabei nach Jahr gewichtet: das jüngste Jahr mit
   `recent_weight` (5), jedes davor eins weniger, mindestens 1. Ein einzelnes Ziel darf also
   schlechter sein, wenn die anderen das ausgleichen.
2. Nur wenn `max_group_loss` gesetzt ist (Vorgabe: nicht gesetzt): In keiner Gruppe aus
   Zielgröße, Vorlauftag und Jahreszeit mit mindestens `min_group_n` (200) Werten ist der
   Challenger mehr als `max_group_loss` schlechter.

Deckt der Champion eine Klasse nicht ab (etwa ein Modell bis D+7 gegen einen Challenger bis
D+15), muss der Challenger dort die Vorwochenprognose schlagen: den Ist-Wert vor so vielen
Wochen, wie zur Ausgabe schon bekannt war (verglichen über den Median, `pinball50`). Deckt der
Challenger eine Klasse des Champions nicht ab, wird er nicht Champion, sonst fielen Vorlauftage
aus dem Betrieb weg. Es bleibt bei einem Champion je Registry-Linie.

Bis 11/2026 musste der Challenger jedes Ziel schlagen und durfte in keiner Gruppe mehr als 5 %
verlieren. Das war zu streng: Ein Modell, das den Preis um 7 % verbesserte und die Last um
1 % verschlechterte, kam nicht durch. `registry evaluate` zeigt die Gründe vorab, `--force`
übergeht die Regel und wird im Verlauf vermerkt.

Rollen in der Registry:

| Rolle | Bedeutung | wird inferiert |
|---|---|---|
| `champion` | Produktionsmodell | ja |
| `challengers` | laufen im Schatten mit | ja |
| `baseline` | LightGBM ohne Wetter als fester Maßstab | ja |
| `previous` | frühere Champions, als Rückfall | der jüngste |

### Veröffentlichung und Tags (geplant)

Wird ein Modell veröffentlicht, spiegeln sich die Rollen als Tags in GHCR
(`ghcr.io/the78mole/predictiondb-models/de_lu`, Lizenz CC BY 4.0). Details in
[ARCHITEKTUR.md, 7.11.3 und 7.11.4](ARCHITEKTUR.md#7113-tags-challenger-champion-ehrenplatz):

| Ereignis in der Registry | Tag in GHCR |
|---|---|
| neue Version als Challenger | `challenger-JJJJ-MM-TT` (bei mehreren am Tag mit Zusatz `-<konfiguration>-<variante>`) |
| `registry promote` | `champion` wandert, dazu bleibend `champion-JJJJ-MM-TT` |
| abgelöster Champion (Rolle `previous`) | `honor-JJJJ-MM-TT` |
| Challenger scheidet aus, ohne Champion gewesen zu sein | `retired-JJJJ-MM-TT` |
| Ex-Champion wird erneut Champion | weiterer `champion-JJJJ-MM-TT` |

Die Kennzahlen (MAE Preis und Last D+1/D+2, Vergleich zum Vortagespreis, Trainingszeitraum,
Quellen mit Lizenz) stehen als Annotation am Artefakt, die Modellkarte liegt im Artefakt, und
die Champion-Zeitleiste des Marktes liegt als eigenes Artefakt unter `…/de_lu:history`.
Eingerichtet wird das erst, wenn mindestens drei Jahre GFS-Trainingsdaten vorliegen.

## 8. Betrieb: Inferenz, Registry, Dashboard

- **Inferenz:** Der Dienst `ml-predict` (Compose-Profil `ml`) ruft stündlich `ml-train predict`
  auf. Er liest einen kleinen Live-Snapshot um den Ausgabezeitpunkt (Energie der letzten
  45 Tage, Wetterläufe der letzten 2 Tage, Bestand), bildet die Merkmale wie im Training und
  rechnet alle aktiven Versionen. Jede Konfiguration (`de_lu_v1`, `de_lu_v2`) ist eine eigene
  Registry-Linie mit eigenem Champion und Challenger; der Dienst rechnet beide Linien
  (`--also-config config/ml/de_lu_v2.yaml`). Jede Version schreibt unter eigenem `model_version` nach
  `fcst.prediction` (Ziel, Ausgabezeitpunkt, Gültigkeitszeit, Quantil, Wert). Ein erneuter Lauf
  zum selben Ausgabezeitpunkt überschreibt. Eine Wetter-Variante wird übersprungen, wenn kein
  passender Lauf vorliegt. Der Dienst weckt jede volle Stunde (plus eine Minute) und holt
  verpasste Stunden bis 24 h zurück nach (`--catch-up 24`, auch nach einem Neustart), damit
  jeder Ausgabezeitpunkt vorliegt. Nachholen ist leakage-sicher, weil die Merkmale nur Werte
  nutzen, die zum Ausgabezeitpunkt veröffentlicht waren.
- **Neue Versionen sofort im Vergleich:** Kommt eine aktive Version hinzu (neu registrierter
  Challenger, neue Linie), rechnet sie rückwirkend die Ausgabezeitpunkte der letzten 408 h nach,
  die ihr fehlen (`--fill-new 408`), und zwar nur die, die die Vergleichsgrafiken zeigen: 08 UTC
  (Prognosefehler D+1, Tabelle) und 10 Uhr Ortszeit (eigene Modelle gegen ÜNB und
  Day-Ahead-Preis, gestriger Tag mit D+1 bis D+15), also etwa 34 je Version. Siebzehn Tage reichen,
  damit für gestern auch D+15 vorliegt (Lauf sechzehn Tage vorher um 10 Uhr). Sie erscheint damit
  sofort in den Panels unter „Prognosemodelle“ und „Modellversionen“ neben Champion und
  Challengern, statt erst ab dem nächsten Liefertag. Die Eingänge sind dieselben wie
  bei den übrigen Versionen: dieselbe Merkmalsbildung zum Ausgabezeitpunkt, nur mit Werten, die
  damals veröffentlicht waren. Abweichen kann nur, was nachträglich in der Datenbank korrigiert
  wurde (z. B. eine überschriebene Energiereihe). Geprüft wird beim Start des Dienstes für alle
  aktiven Versionen (füllt so auch Lücken) und danach für jede neu hinzukommende Version einmal,
  jeweils nach dem regulären Lauf der Stunde.
- **Wetter im Live-Snapshot:** Der Snapshot liest Wetterläufe nur bis zum Ausgabezeitpunkt
  (spätere nutzt die Merkmalsbildung nicht) und nur, wenn eine der gerechneten Versionen eine
  Wetter-Variante ist. Die Wetterabfrage über `feat.nwp_value` ist der teuerste Teil.
- **Vergleich mit der ÜNB-Prognose:** Die Übertragungsnetzbetreiber veröffentlichen ihre
  Day-Ahead-Lastprognose bis 10:00 Ortszeit am Vortag (VO 543/2013 Art. 6.1 b). Die Panels
  „Lastprognose: eigene Modelle gegen ÜNB“ und „Preisprognose: eigene Modelle gegen
  Day-Ahead-Preis“ im Dashboard „Prognose und Energiedaten“ zeigen deshalb je Liefertag die P50-Prognose des Laufs
  vom Vortag 10:00 Ortszeit. Hinweis: `de_lu_v2` nutzt die ÜNB-Prognose selbst als Merkmal,
  sofern sie zum Ausgabezeitpunkt schon veröffentlicht war.
- **Gestriger Tag mit allen Vorlauftagen:** Die Panels „Gestern: Last mit D+1 bis D+15 …“ und „Gestern: Preis mit D+1 bis D+15 …“
  zeigen den gestrigen Liefertag mit Ist, ÜNB-Prognose (nur Last) und den P50-Prognosen D+1 bis
  D+15 (ab D+8 in Grautönen), je vom Lauf um 10:00 Ortszeit n Tage vor dem Liefertag. Eine Zeile für den aktuellen
  Champion, eine für den Challenger, den die Variable „Challenger“ oben im Dashboard auswählt
  (Vorgabe: jüngster). So sieht man, wie sich die Vorhersage mit kürzer werdendem Vorlauf dem
  Ist annähert.
- **Preis heute und morgen mit allen Vorlauftagen:** Darunter dieselbe Vierergruppe für den
  Preis, links heute, rechts morgen (oben Champion, unten der gewählte Challenger). Für morgen
  erscheint D+1 erst nach dem Lauf um 10:00 und der Day-Ahead-Preis erst nach der Auktion (etwa
  13 Uhr). Zeitbereich je Panel `timeFrom: now/d` mit `timeShift: 0d/d` (heute) bzw. `0d+1d/d`
  (morgen): Grafana rechnet die Verschiebung als `now/d-0d+1d/d` und rundet beide Grenzen auf
  ganze Tage in Ortszeit, auch bei 23 oder 25 Stunden. Negative Verschiebungen verwirft Grafana.
  Modelle mit `lead_day` 0 zeigen zusätzlich D+0 (Rest des Tags, Lauf um 10:00 am selben Tag).
- **Fehler je Vorlauftag im Betrieb:** Zwei Balkendiagramme (Preis, Last) mit dem MAE der
  Läufe um 10:00 Ortszeit der letzten 28 Tage je Vorlauftag für Champion und Challenger, daneben
  „Vorwoche (gleiche Stunde)“ als Klimatologie-ähnlicher Vergleich: der Ist-Wert der jüngsten
  Woche, die zum Ausgabezeitpunkt schon bekannt war. Liegt ein Modell bei einem Vorlauf nicht
  mehr unter der Vorwoche, trägt es dort nichts mehr bei.
- **Registry:** Verzeichnisbaum lokal oder in Garage:

  ```text
  <root>/<konfiguration>/registry.json               Rollen und Verlauf
  <root>/<konfiguration>/<version>/model.json        Merkmalslisten, Normierung, Variante
  <root>/<konfiguration>/<version>/<ziel>_q10.txt …  LightGBM-Modelle
  <root>/<konfiguration>/<version>/manifest.json     Konfig-Hash, Snapshot, Commit, Kennzahlen
  <root>/<konfiguration>/<version>/backtest.parquet  Backtest-Prognosen für den Vergleich
  ```

  Versionsnamen haben die Form `<konfiguration>-<variante>-<JJJJMMTThhmm>-<snapshot>`, z. B.
  `de_lu_v1-kalender-202610221030-566fdb`.
- **Spiegel für Grafana:** `ml-train registry sync` überträgt Versionen, Rollen, Trainingsdauer
  und Backtest-Kennzahlen nach `meta.model_version`, `meta.model_metric` und `meta.model_event`.
  `fit`, `promote` und jeder `predict`-Lauf gleichen selbst ab. Die Sicht
  `fcst.prediction_error` stellt jede gespeicherte P50-Prognose dem Ist-Wert gegenüber; daraus
  zeigt das Dashboard „Prognose und Energiedaten“ den Prognosefehler im Betrieb.

- **Fortschritt laufender Jobs:** `snapshot`, `backtest` und `fit` tragen sich beim Start in
  `meta.ml_job` ein und melden jeden Schritt (je Testfenster und Variante bzw. je Stufe und Ziel)
  mit Zählerstand und einem Lebenszeichen je Minute. Das Panel „Laufende Trainings und
  Backtests“ zeigt laufende und in den letzten 24 Stunden beendete Jobs mit Fortschritt und
  geschätztem Ende. Ohne Datenbank (Laptop, Miet-GPU) läuft alles ohne Protokoll.
- **Backtest nachreichen:** `ml-train registry attach-backtest <version> --backtest <ordner>`
  hängt die Prognosen eines Backtests derselben Konfiguration und Variante an eine schon
  registrierte Version; der nächste Abgleich füllt `meta.model_metric`.

- **Wichtigkeit der Merkmale:** `ml-train importance <version>` zeigt den Gain je Ziel und
  Merkmalsgruppe, `--by feature` je Spalte, ohne Datenbank und ohne Backtest. Das ist ein schneller
  Hinweis, worauf ein Modell im Training baut, kein Ersatz für den Backtest: Ähnliche Spalten
  teilen sich den Gain, und Gain im Training ist noch keine bessere Prognose.

- **Prognosepaket für den schlanken Stack:** `ml-train bundle <version> --out <ordner>` legt
  eine Version mit Konfiguration, Bestand aus dem MaStR und bei Wetter-Varianten den
  Gitter-Gewichten der Cluster als Ordner ab (ohne Backtest-Prognosen). Der Stack
  [`predict/`](../predict/README.md) rechnet damit ohne Datenbank und holt die Eingänge selbst
  bei den freien Quellen; später lädt er dasselbe Paket als ORAS-Artefakt aus GHCR.

| Umgebungsvariable | Vorgabe |
|---|---|
| `PDB_ML_CONFIG` | `config/ml/de_lu_v1.yaml` |
| `PDB_ML_REGISTRY` | `s3://ml-artifacts/models` (oder ein lokaler Ordner) |
| `PDB_ML_CACHE` | `/tmp/ml-train-cache` (geladene Modelle) |
| `ML_TRAIN_CPUS` | 4 (CPU-Grenze des Trainings-Containers, setzt auch `OMP_NUM_THREADS`; ohne diese Kopplung startet LightGBM einen Thread je Host-Kern und wird um ein Vielfaches langsamer) |
| `ML_PREDICT_THREADS` | 2 (OpenMP-Threads der stündlichen Inferenz `ml-predict`) |

## 9. Optimierungsstrategien

### 9.1 Umgesetzt

| Strategie | Problem, das sie löst | Wirkung im Backtest |
|---|---|---|
| **Zweistufiger Aufbau** (Preis nach Last/Wind/PV) | Der Preis hängt vor allem an der Residuallast; ein Modell, das sie nicht kennt, muss sie implizit mitlernen | Fehler lassen sich der Stufe zuordnen; Wind- und PV-Güte wirken direkt auf den Preis |
| **Out-of-Fold-Eingänge für Stufe 2** | Stufe 2 würde perfekten Stufe-1-Werten vertrauen | realistische Gewichtung der Residuallast |
| **Kapazitätsfaktor statt MW für Wind und PV** | Bäume extrapolieren nicht: Ein Zubau über den Trainingsbestand hinaus wäre unerreichbar | Prognosen wachsen mit dem Bestand mit |
| **Bestand nicht als Merkmal für Wind und PV** | Die stetig steigende Leistung wirkte wie ein Zeitindex; außerhalb der Trainingsspanne landete jede Prognose im Blatt der letzten Monate | im ersten Lauf Wind an Land 2024 um +6 GW zu hoch, danach behoben |
| **Preis relativ zum letzten bekannten Liefertag** | Preisniveaus wie 2022 würden als feste Werte gelernt | MAE D+1 21,4 statt 22,3 €/MWh gegenüber dem 7-Tage-Mittel (Halbjahr 07–12/2025) |
| **Training ab 2018 statt nur jüngere Jahre** | Kurze Historie kennt seltene Lagen nicht | Training ab 2023 war schlechter (24,9 statt 21,4 €/MWh) |
| **Ein Modell für alle Vorläufe mit Vorlauf als Merkmal** | sieben getrennte Modelle hätten je ein Siebtel der Daten | gemeinsame Muster (Kalender, Saison) über alle Vorläufe |
| **Lags nach Wissensstand** (letzter vollständiger Tag, jüngste bekannte Vorwoche) | Lags „gestern“ wären für Last und Preis unterschiedlich weit veröffentlicht | kein Leakage, gleiches Verhalten in Backtest und Betrieb |
| **Feiertage als Bevölkerungsanteil, Brückentage** | Landesfeiertage senken die Last nur anteilig | genauere Last an regionalen Feiertagen |
| **Stride 2 im Training** | stark überlappende Zeilen kosten Zeit ohne Information | etwa halbe Trainingszeit |
| **Regularisierung** (Bagging 80 %, Feature-Fraction 80 %, L2, mindestens 50 Zeilen je Blatt) | Überanpassung an einzelne Tage | stabile Ergebnisse über Testfenster |
| **Sortierte Quantile** | sich kreuzende Quantil-Booster | stets P10 ≤ P50 ≤ P90 |
| **Ablation über Varianten** | Was bringt eine Merkmalsgruppe wirklich? | jede Gruppe wird als eigene Variante auf denselben Zeilen geprüft |
| **Konformale Kalibrierung je Vorlauftag** | Band P10–P90 zu schmal (55–70 % statt 80 %) | Ergebnis nach dem ersten Backtest mit Kalibrierung, siehe 10.2 |
| **Rotierende Ausgabestunden, Resttag D+0, bekannte Preise übernehmen** | Training nur zu 08 UTC, Betrieb stündlich | Modell kennt alle Tageszeiten; nach 13 Uhr wird der bekannte Preis D+1 nicht mehr geschätzt |
| **Champion/Challenger mit Gruppenregel** | Verbesserung im Mittel bei Verschlechterung in einer Lage | Freigabe nur ohne Einbruch in Ziel × Vorlauf × Jahreszeit |

### 9.2 Bewusst noch nicht umgesetzt

- **Keine Hyperparameter-Suche:** Die LightGBM-Parameter sind feste, übliche Werte. Bisher
  kamen die großen Verbesserungen aus Zielnormierung und Merkmalen; eine Suche lohnt sich erst,
  wenn die Merkmale feststehen.
- **Kein Early Stopping:** Die Baumzahl ist fest (400), damit Backtest und endgültiges Modell
  gleich trainiert werden und kein Validierungsabschnitt aus dem Training fehlt.
- **Keine Gewichtung jüngerer Daten:** Das Expanding Window gewichtet alle Jahre gleich. Die
  Zentrierung des Preises fängt Niveauänderungen auf.

### 9.3 Geplant

| Vorhaben | Ziel |
|---|---|
| **GEFS-Ensemble weiter ausbauen** (Gruppe `gefs` steht, Varianten `wetter_gefs`, `wetter_frei_gefs`; offen: Nachbarzonen je Gebotszone, Streuung für die Bänder, schlanker Stack) | `de_lu_v2` reicht seit 11/2026 bis D+15; das Ensemble soll dort Niveau und Unsicherheit verbessern |
| **Wetter-Variante bewerten**, sobald die GFS-Historie als Gold-Features in `feat.nwp_value` liegt (Silber ab 2021 aus dem AWS-Archiv, davor aus NCAR GDEX, beides als Import aus GHCR, ARCHITEKTUR.md 5.5) | Wind und PV sind ohne Wetter nur Klimatologie (Wind an Land MAE 7,4 GW gegen 1,2 GW bei den ÜNB) |
| **Grenzkostenindex und STEO im Backtest bewerten** (Varianten `frei_gk`, `frei_gk_skaliert`, `steo`, `frei_steo`; `wetter_frei_gk_skaliert` läuft bereits als Challenger) | Preisniveau bei Brennstoff- und CO₂-Sprüngen, die die Lags erst Tage später zeigen |
| **Lastniveau über Wochen** (28-Tage-Mittel von Last und Residuallast) | In v2 verbessern Preisniveau und Brennstoffe die Last 2026 um bis zu 10 %, ein Hinweis auf ein fehlendes Lastniveau |
| **Schulferien, bevölkerungsgewichtete Temperatur** | Last in Ferien und bei Hitze/Kälte |
| **Trend im PV-Kapazitätsfaktor** | PV liegt im Mittel 1 GW zu hoch (Eigenverbrauch, Abregelung wachsen mit dem Bestand) |
| **Hyperparameter-Suche** (z. B. Optuna) auf GPU oder nachts auf CPU | Feinabstimmung nach Abschluss der Merkmalsarbeit |
| **Fine-Tuning statt Neutraining** (LightGBM `init_model`, später Warm-Start beim NN) | wöchentliche Nachführung ohne Volltraining, ARCHITEKTUR.md 7.7 |
| **Neuronales Netz** (TFT, TiDE oder N-HiTS mit bekannten Zukunftskovariaten) | muss den LightGBM-Champion im selben Backtest schlagen |
| **Streuung der aktiven Versionen** (`fcst.model_spread`) und gewichtetes Ensemble | Unsicherheitssignal und mögliche Kombination der Versionen |
| **Inferenz bei `NOTIFY features_ready`** statt stündlich, zusätzliche Ausgabe nach dem 06Z-Lauf | frischere Wetterdaten vor Gebotsschluss |
| **MLflow** für Backtests und Fits, Registry als Spiegel ([MLFLOW.md](MLFLOW.md)) | Läufe, Kennzahlen und Versionen in einer Oberfläche vergleichen |

## 10. Modellkonfigurationen und Varianten

Eine Konfigurationsdatei unter `config/ml/` beschreibt ein Modell vollständig: Ausgabezeitpunkt,
Zielgrößen beider Stufen, Merkmalsgruppen je Variante, LightGBM-Parameter, Backtest und
Freigaberegel. Ihr SHA-256 geht in jede Version ein. Eine Änderung am Modell ist deshalb immer
eine neue oder geänderte Datei, und jede Version lässt sich genau einer Konfiguration zuordnen.

### 10.1 `de_lu_v1`

| Variante | Gruppen | Training ab | Rolle |
|---|---|---|---|
| `kalender` | `calendar`, `lags`, `capacity`, `stage1` | 08.10.2018 | Champion und Baseline |
| `wetter` | zusätzlich `weather` | 23.03.2021 | Challenger, sobald die Wetterhistorie reicht |

Ergebnisse im Backtest 2024 bis 10/2026 (D+1, gleiche Stunden):

| | MAE | RMSE | Bias | P10–P90 enthält Ist |
|---|---|---|---|---|
| Last: Modell ohne Wetter | 1 726 MW | 2 228 MW | −43 MW | 65 % |
| Last: ENTSO-E Day-Ahead | 1 985 MW | 2 563 MW | +119 MW | – |
| Preis: Modell ohne Wetter | 26,3 €/MWh | 36,0 €/MWh | −9,4 €/MWh | 62 % |
| Preis: letzter bekannter Tag | 26,1 €/MWh | 38,6 €/MWh | −0,1 €/MWh | – |

Für D+2 bis D+7 liegt der Preis-MAE bei 29–30 €/MWh gegenüber 31,6–36,6 €/MWh der einfachen
Verfahren; die Rangkorrelation der Stunden eines Tags bei 0,875 gegenüber 0,79 (Vortag).
Einzelheiten und Grafiken: [`docs/analysen/prognose-de-lu-v1/`](analysen/prognose-de-lu-v1/README.md).

### 10.2 `de_lu_v2`

`de_lu_v2` übernimmt `de_lu_v1` unverändert und ergänzt **Reihengruppen** (`series_groups`):
weitere Reihen aus `energy.value_best` als eigene Merkmalsgruppen. Eingebunden werden nur Reihen
aus Quellen, deren Bedingungen eine freie Veröffentlichung des Modells erlauben. Drei Modi legen
fest, wann ein Wert als bekannt gilt:

| Modus | Merkmale | bekannt ab |
|---|---|---|
| `lags` | wie die Lags der Ziele (`lag_<reihe>_day`, `_mean_day`, `_mean_7d` …) | Day-Ahead-Preise (`da_price_*`) wie der Preis DE-LU, alle anderen wie Ist-Werte |
| `forecast` | Prognose Dritter für die Zielstunde selbst (`fc_<reihe>`) | `known_local_hour` am Vortag des Liefertags, sonst leer |
| `asof` | letzter veröffentlichter Wert (`asof_<reihe>`) und Änderung über `change_days` (`_chg`) | Zeitpunkt `published` der Reihe |
| `outlook` | erwartete Änderung aus der jüngsten Ausgabe einer Monatsprognose: `ol_<stamm>_h<k>` = log(Prognose Vorlauf k / Prognose laufender Monat) für jedes k in `horizons` | wenn alle Werte der Ausgabe veröffentlicht sind |
| `grenzkosten` | Median des Preises über die letzten `windows` Tage in Stunden hoher Residuallast (`gk_hoch_<w>d`, oberes Quartil, Gas oder Steinkohle preissetzend) und in Braunkohle-Stunden (`gk_braunkohle_<w>d`, folgt dem CO₂-Preis); dazu `gk_niveau` (kürzestes Fenster mit Wert, mindestens `floor`) und `gk_vortag_rel` (letztes Tagesmittel relativ dazu) | Stunden, deren Preis und Residuallast bekannt sind |

| Gruppe | Modus | Reihen |
|---|---|---|
| `nachbarn` | `lags` | Day-Ahead-Preise von 14 Nachbar- und Kopplungszonen (AT, BE, CH, CZ, DK1, DK2, FR, HU, IT-Nord, NL, NO2, PL, SE4, SI) |
| `lastprognose` | `forecast` | Day-Ahead-Lastprognose der ÜNB, ab 10 Uhr am Vortag |
| `brennstoffe` | `asof` | Wechselkurs USD/EUR, Diesel und Heizöl, Erdgas EU, LNG Japan, Henry Hub, Kohle, Brent |
| `marktwerte` | `asof` | Monats- und Jahresmarktwerte nach EEG (Base, Wind an Land, Wind auf See, Solar), selbst aus SMARD berechnet |
| `steo` | `outlook` | erwartete Änderung von Brent und Henry Hub 1 bis 3 Monate voraus aus dem jüngsten EIA Short-Term Energy Outlook (Quelle `eia_steo`, gemeinfrei) |
| `grenzkosten` | `grenzkosten` | Grenzkostenindex aus SMARD (Preis, Residuallast, Erzeugung Braunkohle, Steinkohle, Gas) über 14, 28 und 56 Tage: tägliches, freies Ersatzmaß für Gas- und CO₂-Preis ([analysen/eua-rueckrechnung](analysen/eua-rueckrechnung/README.md), [analysen/preisabweichung-2026-10-29](analysen/preisabweichung-2026-10-29/README.md)) |

Damit wird die Lastprognose der ÜNB erstmals Merkmal, allerdings nur für D+1 und nur, wenn sie
zum Ausgabezeitpunkt veröffentlicht war. Als Gegenprobe gibt es die Gruppe `preisniveau` (Modus
`lags`, 28-Tage-Mittel des eigenen Preises DE-LU, keine neue Quelle). Varianten:

| Variante | Gruppen über `kalender` hinaus |
|---|---|
| `kalender` | keine (wie v1) |
| `nachbarn`, `lastprognose`, `brennstoffe`, `marktwerte`, `preisniveau` | je eine Gruppe (Ablation) |
| `frei` | `nachbarn`, `lastprognose`, `brennstoffe`, `marktwerte` |
| `frei_niveau` | wie `frei`, dazu `preisniveau` |
| `steo` | `preisniveau`, `steo` |
| `frei_steo` | wie `frei_niveau`, dazu `steo` |
| `frei_gk` | wie `frei`, dazu `grenzkosten` |
| `frei_gk_skaliert` | wie `frei_gk`, Preis zusätzlich relativ zu `gk_niveau` gelernt ([4.4](#44-stufe-2-preis)) |
| `wetter` | `weather` (ab 23.03.2021, nur mit Wetterlauf) |
| `wetter_frei` | `weather` und die Gruppen von `frei` |
| `wetter_frei_gk_skaliert` | `weather` und die Gruppen von `frei_gk`, skaliert wie `frei_gk_skaliert` |
| `wetter_gefs`, `wetter_frei_gefs`, `wetter_frei_gk_skaliert_gefs` | wie `wetter`, `wetter_frei` bzw. `wetter_frei_gk_skaliert`, dazu `gefs` (GEFS-Ensemble, [4.2](#42-merkmalsgruppen)); noch nicht im schlanken Stack (`ml-train bundle` lehnt sie ab) |
| `wetter_frei_gk_skaliert_gefs_mo`, `…_mobasis`, `…_mobasis_gewichtet`, `…_mobasis_kal`, `…_mobasis_gewichtet_kal` | wie `wetter_frei_gk_skaliert_gefs`, dazu die Merit-Order-Kurve als Merkmal (`mo`) bzw. als Bezug (`mobasis`), knappe Stunden gewichtet (`gewichtet`, w = 1) und P10/P90 je Residuallastklasse unter 50, 50–58 und ab 58 GW kalibriert (`kal`) ([4.4](#44-stufe-2-preis)) |

Ergebnisse der Ablation (Backtest 01/2025 bis 10/2026, alle Varianten auf denselben Stunden,
Analyse in [`docs/analysen/prognose-de-lu-v2/`](analysen/prognose-de-lu-v2/README.md)):

| Variante | Preis MAE | Last MAE | Preis D+1 | Last D+1 |
|---|---|---|---|---|
| `kalender` (wie v1) | 31,0 €/MWh | 1 893 MW | 28,3 €/MWh | 1 833 MW |
| `frei` | 29,4 €/MWh (−5,2 %) | 1 822 MW (−3,7 %) | 26,4 €/MWh | 1 757 MW |
| `preisniveau` | 29,9 €/MWh (−3,6 %) | 1 827 MW (−3,5 %) | 26,9 €/MWh | 1 778 MW |
| `frei_niveau` | 30,4 €/MWh (−2,0 %) | 1 776 MW (−6,2 %) | 27,1 €/MWh | 1 719 MW |
| Vergleich D+1 | | | Vortag 28,7 €/MWh | ÜNB 1 981 MW |

- Mit allen freien Reihen schlägt das Modell beim Preis für D+1 erstmals den Vortagespreis.
- Brennstoffe, Marktwerte und Nachbarpreise bringen beim Preis je 4–5 %, zusammen kaum mehr. Der
  Großteil davon ist ein längeres Preisgedächtnis: Das 28-Tage-Mittel des eigenen Preises allein
  bringt 3,6 %. 2026 schrumpft der Vorsprung von `frei` auf 2,1 %.
- Die Lastprognose der ÜNB als Merkmal bringt nur für D+1 etwas (−1,8 % bei Ausgabe 09 UTC).
- Unterschiede unter etwa 3 % sind kein Befund: Jede neue Spalte ändert die zufällige
  Merkmalsauswahl je Baum, das verschiebt den Fehler auch dort, wo das neue Merkmal leer ist.
- Wetter ist noch nicht bewertbar, weil `feat.nwp_value` erst ab 06.01.2026 Werte hat.

Empfehlung: `frei` als Challenger neben `de_lu_v1/kalender`. Die Champion/Challenger-Regel
entscheidet dann im Betrieb. Umgesetzt: `frei` läuft seit 25.10.2026 als Challenger der Linie
`de_lu_v2` und wird stündlich mitgerechnet, ebenso `wetter_frei` und seit 28.10.2026
`wetter_frei_gk_skaliert`. Die Varianten mit `steo` und `grenzkosten` sind neuer als diese
Ablation; ihre Ergebnisse stehen noch aus.

## 11. Bekannte Grenzen

- **Quantilbänder** waren ungekalibriert zu schmal (55–70 % statt 80 % Abdeckung). Modelle ohne
  `calibration` (alle `de_lu_v1`-Versionen und vor dem 29.10.2026 trainierte `de_lu_v2`-Versionen)
  sind weiter so zu lesen: P10 und P90 als Untergrenze der Unsicherheit.
- **Preis-Bias** von −9 €/MWh im Mittel, vor allem 2024 und im Frühling. Ohne Brennstoffpreise
  kennt `de_lu_v1` das Preisniveau nur aus den Lags.
- **Ohne Wetter** folgen Wind und PV nur der Klimatologie; der Preis bekommt damit eine grobe
  Residuallast. Die Variante `wetter` braucht eine mehrjährige GFS-Historie, bevor sie
  belastbar bewertet werden kann.
- **MaStR-Rückrechnung:** Der Bestand je Tag stammt aus dem aktuellen MaStR-Snapshot.
  Nachgemeldete Anlagen erscheinen damit auch an früheren Tagen (leichter Vorgriff, betrifft nur
  die Normierung von Wind und PV).
- **Benchmarks** sind die zuletzt veröffentlichten ÜNB-Stände; spätere Revisionen begünstigen
  sie leicht.
- **Stündliche Auflösung:** Ziele sind Stundenmittel. Viertelstündliche Preise (seit der
  Umstellung der Day-Ahead-Auktion) werden gemittelt.

## 12. Referenz der Konfigurationsdatei

| Schlüssel | Bedeutung |
|---|---|
| `name`, `title` | Name der Konfiguration (Präfix der Versionen) und Beschreibung |
| `quantiles` | zu lernende Quantile, Vorgabe `[0.1, 0.5, 0.9]` |
| `issue.hour_utc` | Ausgabestunde (UTC) |
| `issue.hours_utc` | Ausgabestunden im Training, reihum je Tag; leer = `hour_utc` |
| `issue.lead_days` | Liefertage nach dem Ausgabetag, 0 = Rest des Ausgabetags |
| `issue.actual_delay_h` | Verzug, ab dem Ist-Werte bekannt sind |
| `issue.price_known_local_hour` | Stunde (Ortszeit) am Vortag, ab der die Day-Ahead-Preise bekannt sind |
| `issue.nwp_delay_h` | Verzug, ab dem ein Wetterlauf verarbeitet vorliegt |
| `stage1[]`, `stage2[]` | Zielgrößen: `code`, `role` (`load`, `generation`, `price`, `other`), `benchmarks`, `normalize_by`, `center` |
| `lag_series` | weitere Reihen mit Lags (z. B. `residual_load`) |
| `lag_local_time` | Reihen, deren Lags `_day`/`_week` dieselbe Ortsuhrzeit statt k·24 h nehmen (z. B. `load_actual`) |
| `weather_features` | Auswahl der Wetter-Features, leer = alle |
| `series_groups` | ab `de_lu_v2`: Reihengruppen mit `mode` (`lags`, `forecast`, `asof`, `outlook`, `grenzkosten`), `codes`, `lags` (`day`, `week`, `mean_day`, `mean_7d`, `mean_28d`, `last`), `known_local_hour`, `change_days`, `horizons` (`outlook`), `windows`, `floor`, `residual`, `lignite`, `hard_coal`, `gas` (`grenzkosten`) |
| `ensemble_weather` | ab `de_lu_v2`: GEFS-Ensemble für die Gruppe `gefs`: `source` (`gefs_0p5`), `run_hours` (`[0]`), `delay_h` (Verzug bis zur Verarbeitung, Vorgabe 8), `regions` (Region ohne Präfix → Kennzahlen, z. B. `DE:wind_on: [wind_cf_mean, wind_cf_std]`) |
| `variants[]` | `name`, `groups`, `requires_weather`, `train_from`, `scale` (Ziel-Code → Niveauspalte, durch die die Abweichung geteilt wird) |
| `lgbm` | `num_leaves`, `learning_rate`, `n_estimators`, `min_child_samples`, `subsample`, `subsample_freq`, `colsample_bytree`, `reg_lambda`, `n_jobs` (0 = alle Kerne) |
| `calibration` | `months` (Kalibriermenge am Ende des Trainings, 0 = aus), `min_rows` je Vorlauftag |
| `backtest` | `test_from`, `test_to`, `fold_months`, `gap_days`, `oof_folds`, `train_issue_stride` |
| `compare` | festes Vergleichsfenster: `name` (Kleinbuchstaben, Ziffern, `_`), `start`, `end` (Ausgabetage, einschließlich); Kennzahlen im Fenster sind zwischen Läufen vergleichbar ([BACKTEST.md](BACKTEST.md) Kap. 7) |
| `compare_rolling` | mitlaufendes Vergleichsfenster: `months` (Länge), `until` (`month` = bis Ende Vormonat, `season` = bis Ende der letzten vollen Jahreszeit); `ml-train backtest --rolling` rechnet genau diesen Zeitraum |
| `promotion` | `min_gain`, `recent_weight`, optional `max_group_loss` und `min_group_n` |
