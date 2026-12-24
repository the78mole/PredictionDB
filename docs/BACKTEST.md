# Backtest: Was er tut und wie man ihn liest

Ein Backtest beantwortet eine Frage: **Wie gut wäre eine Modellvariante gewesen, wenn sie in
der Vergangenheit jeden Tag im Betrieb gelaufen wäre?** Dazu spielt `ml-train backtest` die
Vergangenheit nach. Das Modell wird immer nur mit dem trainiert, was zu einem Zeitpunkt schon
bekannt war, und sagt dann die folgenden Monate vorher. Diese Prognosen werden mit den
Ist-Werten und mit einfachen Vergleichsverfahren verglichen.

Dieses Dokument erklärt den Ablauf Schritt für Schritt am Code in
[`services/ml_train`](../services/ml_train/README.md). Den Überblick über die Modelle selbst gibt
[PROGNOSEMODELLE.md](PROGNOSEMODELLE.md) (Aufbau in Kap. 4, Leakage-Schutz in Kap. 5, Kurzfassung
des Backtests in Kap. 6.3 und 6.4, Freigabe in Kap. 7). Ausgewertete Backtests liegen unter
[`docs/analysen/prognose-de-lu-v1/`](analysen/prognose-de-lu-v1/README.md) und
[`docs/analysen/prognose-de-lu-v2/`](analysen/prognose-de-lu-v2/README.md).

## Inhalt

1. [Der Ablauf im Überblick](#1-der-ablauf-im-überblick)
2. [Eine Zeile: Ausgabezeitpunkt × Zielstunde](#2-eine-zeile-ausgabezeitpunkt--zielstunde)
3. [Testfenster und Trainingsfenster](#3-testfenster-und-trainingsfenster)
4. [Was in einem Testfenster passiert](#4-was-in-einem-testfenster-passiert)
5. [Varianten und Vergleichsverfahren](#5-varianten-und-vergleichsverfahren)
6. [Kalibrierung der Quantile im Backtest](#6-kalibrierung-der-quantile-im-backtest)
7. [Kennzahlen](#7-kennzahlen)
8. [Ergebnisdateien](#8-ergebnisdateien)
9. [Vom Backtest in die Registry: `backtest.parquet` und `meta.model_metric`](#9-vom-backtest-in-die-registry-backtestparquet-und-metamodel_metric)
10. [Champion/Challenger auf Basis des Backtests](#10-championchallenger-auf-basis-des-backtests)
11. [Aufruf und Parameter](#11-aufruf-und-parameter)
12. [Was der Backtest zeigt und was nicht](#12-was-der-backtest-zeigt-und-was-nicht)

## 1. Der Ablauf im Überblick

```mermaid
flowchart TD
    S[("Snapshot<br/>ml-train snapshot")] --> F["Merkmale für alle Ausgabetage bilden<br/>FeatureBuilder.build"]
    F --> L{{"je Testfenster"}}
    L --> B["Vergleichsverfahren auf den Testzeilen<br/>naive_day, naive_week, bench_*"]
    L --> V{{"je Variante"}}
    V --> T["Trainingszeilen wählen<br/>train_frame: bis train_to, Stride"]
    T --> M["TwoStageModel.fit<br/>Stufe 1, Out-of-Fold, Stufe 2, Kalibrierung"]
    M --> P["Testzeilen des Testfensters vorhersagen<br/>P10 / P50 / P90"]
    B --> R
    P --> R["Prognosen in Langform sammeln"]
    R --> O[/"Ausgabeordner<br/>predictions.parquet, metrics*.csv,<br/>rank_corr.csv, lauf.json"/]
    O -->|"ml-train fit --backtest<br/>oder registry attach-backtest"| G[("Registry<br/>&lt;version&gt;/backtest.parquet")]
    G -->|"registry sync"| D[("meta.model_metric")]
    D --> GR["Grafana: Champion und Challenger im Backtest (MAE)"]
    G -->|"registry evaluate / promote"| C{"Champion/Challenger-Regel"}
```

Der Code dazu steht fast vollständig in
[`backtest.py`](../services/ml_train/src/ml_train/backtest.py) (`run_backtest`), die Kennzahlen in
[`metrics.py`](../services/ml_train/src/ml_train/metrics.py), das Schreiben der Ergebnisse in
[`cli.py`](../services/ml_train/src/ml_train/cli.py) (`write_backtest`), der Vergleich zweier
Versionen in [`registry.py`](../services/ml_train/src/ml_train/registry.py) (`compare`) und der
Spiegel in die Datenbank in [`dbsync.py`](../services/ml_train/src/ml_train/dbsync.py).

## 2. Eine Zeile: Ausgabezeitpunkt × Zielstunde

Geprüft wird nicht „eine Stunde“, sondern eine **Prognose für eine Stunde, ausgegeben zu einem
bestimmten Zeitpunkt**. Eine Zeile ist das Paar (`issue_time`, `ts`):

- `issue_time`: wann die Prognose ausgegeben wird. Je Ausgabetag gibt es genau einen Zeitpunkt,
  `issue.hour_utc` (08 UTC) oder mit `issue.hours_utc` reihum eine von mehreren Stunden
  (`de_lu_v2`: 02, 08, 14, 20 UTC; welche, entscheidet das Datum, `FeatureBuilder.issues`).
- `ts`: die Zielstunde (UTC, Intervallbeginn), für alle Stunden der Liefertage
  `issue.lead_days` in Ortszeit. Vorlauftag 1 ist der Folgetag, 0 der Rest des Ausgabetags.
- `lead_day`: der Vorlauftag. Ein Ausgabetag mit D+1 bis D+7 ergibt also etwa 7 × 24 Zeilen je
  Zielgröße, mit D+0 bis D+15 (`de_lu_v2`) etwa 16 × 24.

Alle Merkmale einer Zeile sind mit dem Wissensstand von `issue_time` gebildet (Ist-Werte erst
2 h nach Intervallende, Preise des Folgetags ab 13 Uhr, GFS-Lauf erst 6 h nach Laufzeit, siehe
[PROGNOSEMODELLE.md, Kap. 5](PROGNOSEMODELLE.md#5-wissen-zum-ausgabezeitpunkt-leakage-schutz)).
Das gilt im Backtest genauso wie im Betrieb, weil beide denselben `FeatureBuilder` benutzen.

Werte, die zum Ausgabezeitpunkt schon feststehen, zum Beispiel der Day-Ahead-Preis von D+1 bei
einer Ausgabe nach 13 Uhr, sind kein Lernziel. Sie haben im Backtest keinen Ist-Wert in der
Spalte `actual` und zählen in keiner Kennzahl. Das Modell bekäme dort sonst geschenkte Punkte.

## 3. Testfenster und Trainingsfenster

Der Backtest ist ein **Expanding Window**: Der Testzeitraum ab `backtest.test_from` wird in
Testfenster von je `fold_months` Monaten geteilt (`make_folds`). Für jedes Testfenster wird jede
Variante neu trainiert, mit **allen** Daten von ihrem Beginn bis kurz vor dem Testfenster. Das
Trainingsfenster wächst also von Testfenster zu Testfenster, der Anfang bleibt fest.

Mit den Werten aus [`config/ml/de_lu_v2.yaml`](../config/ml/de_lu_v2.yaml) (`test_from:
2024-01-01`, `fold_months: 6`, `gap_days: 8`) und Daten bis Ende Oktober 2026:

```mermaid
gantt
    dateFormat YYYY-MM-DD
    todayMarker off
    axisFormat %Y
    section Testfenster 0
    Training           :2018-10-08, 2023-12-24
    Test               :crit, 2024-01-01, 2024-06-30
    section Testfenster 1
    Training           :2018-10-08, 2024-06-23
    Test               :crit, 2024-07-01, 2024-12-31
    section Testfenster 2
    Training           :2018-10-08, 2024-12-24
    Test               :crit, 2025-01-01, 2025-06-30
    section Testfenster 3
    Training           :2018-10-08, 2025-06-23
    Test               :crit, 2025-07-01, 2025-12-31
    section Testfenster 4
    Training           :2018-10-08, 2025-12-24
    Test               :crit, 2026-01-01, 2026-06-30
    section Testfenster 5
    Training           :2018-10-08, 2026-06-23
    Test               :crit, 2026-07-01, 2026-10-27
```

Das letzte Testfenster ist kürzer: Es endet am letzten Ausgabetag, für den es Ist-Werte aller
Zielgrößen gibt (`data_days`: letzte Stunde mit Ist-Werten minus einen Tag). Mit `test_to` lässt
sich das Ende auch früher legen.

Aneinandergereiht ergeben die Testzeiträume aller Testfenster eine lückenlose Folge von Prognosen
über den ganzen Testzeitraum, und jede davon stammt von einem Modell, das diese Zeit nicht
gesehen hat.

### Die Testfenstergrenze im Detail

Drei Regeln aus `make_folds` und `train_frame` legen fest, welche Zeilen in das Training eines
Testfensters dürfen:

1. **Ausgabetage bis `train_to`**, wobei `train_to = test_from − gap_days`.
2. **Nur jeder `train_issue_stride`-te Ausgabetag** (Vorgabe 2). Aufeinanderfolgende Ausgaben
   überlappen zu sechs Siebteln in ihren Zielstunden, jeder zweite Tag halbiert die Rechenzeit
   bei kaum weniger Information. Getestet wird dagegen **jeder** Ausgabetag.
3. **Nur Zielstunden bis einschließlich Tag `train_to`**. Eine Ausgabe vom Tag −10 hat
   Liefertage bis Tag −3. Der Backtest setzt aber `train_to` als Stichtag für alles, was das
   Testfenstermodell als Ist-Wert kennen darf, deshalb fallen die Liefertage −7 bis −3 aus dem
   Training. Die Ausgabe vom Tag `train_to` selbst trägt so gar keine Zielstunde mehr bei.

![Testfenstergrenze: Training, verworfene Zielstunden, Lücke und Test](grafiken/backtest-testfenstergrenze.svg)

Die Lücke von `gap_days` (8 Tage) ist so gewählt, dass auch die längste Prognose (D+7) einer
Trainingsausgabe vor dem ersten Testtag liegt und Training und Test sich in keiner Zielstunde
berühren. Der Preis dafür: Das Modell eines Testfensters kennt die letzte Woche vor dem Test nicht.
Im Betrieb ist das ähnlich, denn auch dort trainiert `ml-train fit` nur bis `gap_days` vor dem
letzten Datentag.

Bei längeren Horizonten (`de_lu_v2` bis D+15) bleibt `gap_days` bei 8: Regel 3 schneidet die
Zielstunden ohnehin am Tag `train_to` ab, Training und Test berühren sich also auch mit D+15 in
keiner Zielstunde. Eine größere Lücke würde dem Modell nur weitere Tage vor dem Test nehmen.

Der Beginn des Trainings ist je Variante `train_from` (für die meisten Varianten der Start der
Gebotszone DE-LU am 08.10.2018, für Wettervarianten der Beginn der GFS-Historie am 23.03.2021),
frühestens aber acht Tage nach der ersten Stunde mit Ist-Werten im Snapshot (damit die
Wochen-Lags gefüllt sind).

## 4. Was in einem Testfenster passiert

```mermaid
sequenceDiagram
    autonumber
    participant BT as run_backtest
    participant FB as FeatureFrame (alle Tage)
    participant BL as baselines()
    participant TS as TwoStageModel
    BT->>FB: Testzeilen: Ausgabetage test_from … test_to (jeder Tag)
    BT->>BL: Testzeilen
    BL-->>BT: P50 naive_day, naive_week, bench_* (nur D+1)
    loop je Variante
        BT->>FB: train_frame(train_to, Stride, requires_weather)
        alt weniger als 1000 Zeilen
            BT->>BT: Variante in diesem Testfenster überspringen
        else
            BT->>TS: fit(Trainingszeilen)
            Note over TS: Kalibriermodell ohne die letzten 12 Monate,<br/>Stufe 1 mit Out-of-Fold, Stufe 2
            BT->>TS: predict(Testzeilen, bei Wetter nur mit Wetterlauf)
            TS-->>BT: P10 / P50 / P90 je Ziel
        end
    end
    BT->>BT: Langform: issue_time, ts, lead_day, q10, q50, q90,<br/>actual, method, target, fold
```

Wichtig ist, was **nicht** passiert: Merkmale werden einmal für alle Ausgabetage gebildet und
nicht je Testfenster neu. Das ist zulässig, weil jede Merkmalsspalte nur vom Wissensstand ihres
eigenen `issue_time` abhängt und nichts aus der Zukunft des Testfensters enthält. Was das Testfenster
trennt, ist allein die Auswahl der Trainingszeilen.

Das Training eines Testfensters ist dasselbe `TwoStageModel.fit` wie beim endgültigen Modell:

- **Stufe 1** (Last, Wind onshore/offshore, PV) wird trainiert.
- Für das Training von **Stufe 2** (Preis) bekommt das Modell Stufe-1-Prognosen
  **Out-of-Fold**: Die Trainingsausgaben werden in `oof_folds` (3) zeitlich zusammenhängende
  Blöcke geteilt, und jeder Block wird von einem Stufe-1-Modell der beiden anderen Blöcke
  vorhergesagt. Sonst lernte der Preis mit zu guten Last- und Erzeugungswerten.
- **Stufe 2** lernt den Preis mit diesen Prognosen und der daraus berechneten Residuallast.
- Im Test bekommt Stufe 2 die echten Stufe-1-Prognosen des Testfenstermodells, wie im Betrieb.

Varianten mit Wetter (`requires_weather`) trainieren und testen nur auf Ausgabezeitpunkten, zu
denen ein verarbeiteter GFS-Lauf vorlag. Ihre Kennzahlen beruhen deshalb auf weniger Zeilen als
die der übrigen Varianten. Vergleiche müssen auf gemeinsamen Zeilen laufen (Kap. 7).
Die Gruppe `gefs` verlangt dagegen keinen GEFS-Lauf: Fehlt er (oder reicht er nicht bis zur
Zielstunde), bleiben ihre Spalten leer, und LightGBM behandelt sie als fehlend. Der GEFS-Lauf
wird je Ausgabezeitpunkt eigens gewählt (00Z, `run_time` + `ensemble_weather.delay_h`).

## 5. Varianten und Vergleichsverfahren

Eine Konfiguration enthält mehrere **Varianten**, die sich in ihren Merkmalsgruppen
unterscheiden (in `de_lu_v2` etwa `kalender`, `frei`, `preisniveau`, `wetter`,
siehe [PROGNOSEMODELLE.md, Kap. 10](PROGNOSEMODELLE.md#10-modellkonfigurationen-und-varianten)).
Ohne `--variant` prüft der Backtest alle, mit `--variant` nur die genannten. Alle Varianten
sehen dieselben Testfenster, dieselben Testzeilen und dieselben Vergleichsverfahren. Damit ist der
Backtest zugleich ein **Ablationsversuch**: Der Unterschied zwischen `kalender` und
`kalender + Gruppe` ist der Beitrag dieser Gruppe.

Neben den Varianten laufen in jedem Testfenster **Vergleichsverfahren** auf denselben Testzeilen
(`models.baselines`):

| Methode im Ergebnis | Prognose | für |
|---|---|---|
| `naive_day` | gleiche Stunde am letzten vollständig bekannten Tag | alle Ziele, alle Vorläufe |
| `naive_week` | gleiche Stunde in der jüngsten bekannten Vorwoche | alle Ziele, alle Vorläufe |
| `bench_<reihe>` | Day-Ahead-Prognose der ÜNB (ENTSO-E/SMARD) | Last, Wind, PV, nur D+1 |

Die Vergleichsverfahren haben nur einen P50, keine Quantile. Sie brauchen kein Training und sind
daher die Messlatte, die jede Variante schlagen muss. Ein Modell, das den Vortagespreis nicht
schlägt, lohnt den Aufwand nicht.

**Niveaukorrektur.** Trägt eine Variante `level_correction`, gibt der Backtest nach dem
Zusammensetzen zusätzlich das Verfahren `<Variante>_niveau` aus (`backtest.level_corrected`). Je
Ausgabe werden alle Preisquantile um `share` mal den Median der Tagesfehler (P50 − Ist) der
Liefertage im Fenster vor dem Ausgabetag verschoben, aus den Prognosen mit Vorlauf `lead_day`.
Jede alte Prognose wird vorher mit `(gk_niveau heute / gk_niveau damals)^gk_exponent`
umgerechnet, damit nur der Niveaufehler zählt, den das Modell nicht schon selbst nachgezogen hat.
Die Korrektur reicht über Testfenstergrenzen, wie im Betrieb beim Modellwechsel. Die tägliche
Prognose rechnet sie genauso aus ihren eigenen alten Ausgaben (ARCHITEKTUR.md 7.11.6). Hintergrund in
[docs/analysen/abweichungen-2026-12-05-bis-12-23](analysen/abweichungen-2026-12-05-bis-12-23/README.md).

## 6. Kalibrierung der Quantile im Backtest

Quantil-Bäume sind auf ihren eigenen Trainingsdaten zu sicher. Ohne Korrektur enthielt das Band
P10–P90 im Backtest nur 55 bis 70 % statt 80 % der Ist-Werte. Ist `calibration.months` gesetzt
(`de_lu_v2`: 12), korrigiert `TwoStageModel.fit` das in **jedem Testfenster** mit:

```mermaid
gantt
    dateFormat YYYY-MM-DD
    todayMarker off
    axisFormat %Y
    title Testfenster 4 (Test ab 01.01.2026), calibration.months = 12
    section Kalibriermodell
    Training ohne letzte 12 Monate     :2018-10-08, 2024-12-24
    Vorhersage = Kalibrierzeitraum     :active, 2024-12-25, 2025-12-24
    section Testfenstermodell
    Training auf allem                 :2018-10-08, 2025-12-24
    section Test
    Prognose mit Verschiebung          :crit, 2026-01-01, 2026-06-30
```

1. Ein **Kalibriermodell** wird nur mit den Trainingszeilen vor den letzten 12 Monaten trainiert
   (auch die Zielstunden enden davor).
2. Es sagt die letzten 12 Monate vorher, die es nicht gesehen hat.
3. Je Ziel, Vorlauftag und äußerem Quantil wird eine **Verschiebung** bestimmt, sodass P10 dort
   wirklich 10 % und P90 wirklich 90 % der Ist-Werte unterschreitet. Die Quantilstufe wird dabei
   wie bei konformaler Vorhersage für die endliche Stichprobe leicht nach außen gesetzt. Es
   braucht mindestens `calibration.min_rows` (200) Zeilen je Vorlauftag, sonst bleibt dieser
   Vorlauftag unverschoben.
4. Mit `calibrate_residual_gw` (Variante, z. B. `[50, 58]`) folgt für den Preis eine zweite
   Verschiebung je **Klasse der prognostizierten Residuallast** (unter 50, 50–58, ab 58 GW),
   über alle Vorlauftage einer Klasse gerechnet und nach der je Vorlauftag. So wird das Band dort
   breiter, wo der Preis steil auf die Residuallast reagiert, ohne die ruhigen Stunden zu
   verbreitern. Klassen unter `min_rows` Zeilen bleiben ohne eigene Verschiebung.
5. Das eigentliche **Testfenstermodell** wird auf allen Trainingszeilen trainiert und bekommt diese
   Verschiebungen. Der Median bleibt unverändert, MAE und RMSE ändern sich durch die
   Kalibrierung also nicht.

Weil auch die Kalibrierung nur Daten vor `train_to` nutzt, ist die Abdeckung im Test eine
ehrliche Messung. Ob die Kalibrierung trägt, zeigt die Kennzahl `coverage80`.

## 7. Kennzahlen

Alle Kennzahlen berechnet `metrics.score` aus den Spalten `actual` und `q50` (sowie `q10`,
`q90`). Zeilen ohne Ist-Wert zählen nicht.

| Spalte | Formel | Bedeutung |
|---|---|---|
| `n` | Zahl der Zeilen | Wie belastbar ist die Gruppe? |
| `mae` | Mittel von \|P50 − Ist\| | mittlerer Fehler in MW bzw. €/MWh, Hauptmaß für die Punktgüte |
| `rmse` | Wurzel aus dem Mittel von (P50 − Ist)² | wie MAE, große Fehler zählen stärker |
| `bias` | Mittel von (P50 − Ist) | positiv = Modell schätzt im Mittel zu hoch |
| `pinball` | Mittel des Pinball-Verlusts über P10, P50, P90 | Güte der ganzen Verteilung, Maß für die Freigabe |
| `pinball50` | MAE / 2 | Pinball nur über den Median, auch für Vergleichsverfahren ohne Quantile definiert |
| `coverage80` | Anteil der Ist-Werte zwischen P10 und P90 | Soll 80 %; darunter ist das Band zu schmal |
| `rank_corr_day` | Spearman-Rangkorrelation der Stunden je Liefertag, gemittelt | trifft die Prognose die Reihenfolge billiger und teurer Stunden? (`daily_rank_corr`, mindestens 12 Stunden je Tag) |
| `n_spitze`, `mae_spitze`, `bias_spitze`, `pinball_spitze`, `pinball50_spitze` | wie oben, nur über die **Spitzenstunden**: Ist-Wert unter den obersten 10 % seines Ziels im selben Monat (Ortszeit, `metrics.peak_rows`) | Glättet das Modell Preisspitzen? Monatsweise, damit Spitzen in jedem Preisniveau zählen |
| `ueber_p90_spitze` | Anteil der Spitzenstunden mit Ist-Wert über P90 | Reicht das obere Band in Knappheit weit genug? Am 03.12.2026 waren es 15 von 24 Stunden |
| `tagesfehler_p95` | 95-%-Quantil von \|Mittel(P50 − Ist)\| je Ausgabe und Liefertag | große Tagesfehler wie am 03.12.2026 (−261 €/MWh), die im Stundenmittel untergehen |

Der **Pinball-Verlust** eines Quantils q bestraft Unter- und Überschätzung ungleich:
`max(q · (Ist − Prognose), (q − 1) · (Ist − Prognose))`. Liegt der Ist-Wert über P90, kostet das
0,9 je Einheit Abstand, liegt er darunter, nur 0,1. Ein zu schmales Band wird so ebenso bestraft
wie ein zu breites.

```mermaid
flowchart LR
    P[("predictions.parquet<br/>alle Verfahren, alle Zeilen")] --> A["add_context<br/>Jahreszeit, Jahr, Liefertag (Ortszeit)"]
    A --> S1["score je Verfahren, Ziel"]
    A --> S2["… je Vorlauftag"]
    A --> S3["… je Vorlauftag und Jahreszeit"]
    A --> S4["… je Jahr"]
    A --> RC["daily_rank_corr"]
    P --> CR["common_rows<br/>nur Zeilen, für die alle Verfahren<br/>eine Prognose haben"] --> S5["score je Vorlauftag<br/>(fairer Vergleich)"]
```

**Gemeinsame Zeilen.** Die Verfahren decken unterschiedlich viele Zeilen ab: ÜNB-Prognosen nur
D+1, Wettervarianten nur Zeiten mit Wetterlauf, eine Variante kann in einem frühen Testfenster
übersprungen sein. Ein MAE über verschiedene Zeilen vergleicht dann auch verschiedene Wetterlagen
und Jahreszeiten. `metrics_common` (Datei `metrics_common_lead.csv`) und der
Champion/Challenger-Vergleich rechnen deshalb nur auf Zeilen (Ziel, `issue_time`, `ts`), für die
alle verglichenen Verfahren eine Prognose haben. Für Aussagen der Art „Variante A ist x % besser
als B“ ist das die richtige Grundlage.

**Festes Vergleichsfenster.** Gemeinsame Zeilen helfen nur innerhalb eines Laufs. Zwischen
Läufen unterscheiden sich Testzeitraum (`--test-from`, `--test-to`, `--fold-months`) und
Snapshot; ein Lauf nur über Sommermonate sieht beim Preis besser aus als einer mit Winter. Die
Konfiguration nennt deshalb ein festes Fenster von Ausgabetagen:

```yaml
compare:
  name: w2024_2025      # Kennung in Dateien und meta.model_metric.scope
  start: 2024-01-01     # erster Ausgabetag (UTC-Datum von issue_time)
  end: 2025-12-31       # letzter Ausgabetag, einschließlich
```

Jeder Backtest rechnet die Kennzahlen dann zusätzlich nur auf den Ausgabetagen im Fenster
(`BacktestResult.metrics_window`) und vermerkt je Verfahren, ob seine Prognosen das Fenster vom
ersten bis zum letzten Tag abdecken (`window_methods`, Spalte `complete`). Nur Verfahren mit
`complete = true` sind über Läufe hinweg vergleichbar; ein Kurzlauf mit spätem `--test-from`
deckt das Fenster nicht ab. Lücken innerhalb (fehlende Wetterläufe) zählen nicht, nur die
Ränder. Der Snapshot unterscheidet sich zwischen Läufen auch im Fenster leicht (nachträgliche
Korrekturen, `snapshot_id` in `lauf.json`). Das Fenster wird nur bewusst verschoben, dann mit
neuem Namen; die Kennzahlen im alten Fenster bleiben in der Datenbank stehen. Die Freigabe
(Kap. 10) bleibt beim Vergleich auf gemeinsamen Zeilen.

**Mitlaufendes Vergleichsfenster.** Das feste Fenster hängt an Kalenderjahren und altert. Daneben
gibt es ein Fenster, das der Zeit folgt:

```yaml
compare_rolling:
  months: 24        # Länge
  until: month      # Ende: letzter voller Monat (month) oder letzte volle Jahreszeit (season)
```

Zum Stichtag (Tag des Backtests bzw. des Registry-Abgleichs, UTC) ergibt das am 05.11.2026 mit
`until: month` den 01.11.2024 bis 31.10.2026, mit `until: season` den 01.09.2024 bis 31.08.2026
(Ende der letzten vollen Jahreszeit; Winter endet im Februar, Frühling im Mai, Sommer im August,
Herbst im November). Der laufende Monat gehört nie dazu. Der Name enthält Länge und Grenzen, z. B.
`roll_24m_202411_202610`; zwei Läufe sind im mitlaufenden Fenster vergleichbar, wenn der Name
gleich ist. Der Backtest wertet es wie das feste Fenster aus (`metrics_rolling*.csv`,
`vergleich_jahreszeit_rolling.csv`, `lauf.json` → `compare_rolling`).

`ml-train backtest --rolling` setzt den Testzeitraum auf genau dieses Fenster (`test_from`,
`test_to`); die Testfenster beginnen an seinem ersten Tag. `--rolling-months 12` und
`--rolling-until season` ändern Länge und Ende für diesen Aufruf. Wer am Monatsersten rechnet,
hat oft den Vortag noch nicht als Ausgabetag im Snapshot; das Fenster gilt dann als nicht
abgedeckt.

**Verfahren je Jahreszeit.** `BacktestResult.season_comparison` stellt die Verfahren je Ziel und
Jahreszeit (Ortszeit des Liefertags) gegeneinander, über alle Vorlauftage zusammen und auf den
gemeinsamen Zeilen der Verfahren. Spalten `rank` (1 = kleinster MAE in Ziel und Jahreszeit) und
`vs_best` (MAE relativ zum besten Verfahren, 0,05 = 5 % schlechter), dazu je Verfahren eine Zeile
`season = all`. Die ÜNB-Prognosen (`bench_*`) bleiben außen vor, weil es sie nur für D+1 gibt und
sie die gemeinsamen Zeilen auf den Folgetag beschränken würden. Mit Vergleichsfenster rechnet
dieselbe Tabelle nur im Fenster und nur mit den Verfahren, die es abdecken. `ml-train backtest`
gibt sie am Ende aus, im Fenster, sonst über alle Testtage.

## 8. Ergebnisdateien

`ml-train backtest --out <ordner>` schreibt:

| Datei | Inhalt |
|---|---|
| `predictions.parquet` | alle Prognosen aller Verfahren in Langform, eine Zeile je Verfahren, Ziel, Ausgabe und Stunde |
| `metrics.csv` | Kennzahlen je Verfahren und Ziel über den ganzen Testzeitraum |
| `metrics_lead.csv` | … je Verfahren, Ziel und Vorlauftag |
| `metrics_season.csv` | … je Verfahren, Ziel, Vorlauftag und Jahreszeit |
| `metrics_year.csv` | … je Verfahren, Ziel und Jahr |
| `metrics_common_lead.csv` | wie `metrics_lead.csv`, aber nur auf gemeinsamen Zeilen aller Verfahren |
| `vergleich_jahreszeit.csv` | Verfahren gegeneinander je Ziel und Jahreszeit auf gemeinsamen Zeilen, mit `rank` und `vs_best` (Kap. 7) |
| `vergleich_jahreszeit_fenster.csv` | dasselbe nur im Vergleichsfenster und nur für Verfahren, die es abdecken |
| `metrics_rolling.csv`, `metrics_rolling_lead.csv`, `vergleich_jahreszeit_rolling.csv` | dasselbe im mitlaufenden Fenster (`compare_rolling`) |
| `metrics_window.csv` | Kennzahlen je Verfahren und Ziel nur im Vergleichsfenster (Kap. 7), mit Spalten `window` und `complete` |
| `metrics_window_lead.csv` | … je Verfahren, Ziel und Vorlauftag |
| `rank_corr.csv` | mittlere Rangkorrelation je Liefertag, je Verfahren, Ziel und Vorlauftag |
| `lauf.json` | Snapshot-ID, Konfig-Hash, Zahl der übernommenen Zwischenstände (`reused_parts`), Vergleichsfenster (`compare`: Name, Grenzen, Verfahren mit und ohne vollständige Abdeckung), Testfenster mit `test_from`, `test_to`, `train_to`, Laufzeiten je Testfenster und Variante, Zeilenzahl, Git-Commit, Ende des Laufs |

Spalten von `predictions.parquet`:

| Spalte | Inhalt |
|---|---|
| `issue_time` | Ausgabezeitpunkt (UTC) |
| `ts` | Zielstunde (UTC, Intervallbeginn) |
| `lead_day` | Vorlauftag in Ortszeit |
| `q10`, `q50`, `q90` | Quantile; Vergleichsverfahren haben nur `q50` |
| `actual` | Ist-Wert; leer, wenn der Wert zum Ausgabezeitpunkt schon bekannt war oder fehlt |
| `method` | Variante (`kalender`, `frei`, …) oder Vergleichsverfahren (`naive_day`, `bench_load_da_forecast`, …) |
| `target` | Zielgröße (`load_actual`, `da_price_de_lu`, `gen_wind_onshore`, …) |
| `fold` | Nummer des Testfensters |

Damit lässt sich jede Auswertung nachrechnen, die die CSV-Dateien nicht enthalten, etwa Fehler
je Stunde des Tages oder an einzelnen Tagen. Die Auswertungsskripte unter `docs/analysen/*/`
tun genau das.

## 9. Vom Backtest in die Registry: `backtest.parquet` und `meta.model_metric`

```mermaid
flowchart LR
    subgraph Backtest-Ordner
        PP["predictions.parquet<br/>alle Verfahren"]
        LJ["lauf.json"]
        MC["metrics.csv"]
    end
    subgraph "Registry: &lt;konfiguration&gt;/&lt;version&gt;/"
        BP["backtest.parquet<br/>nur method = Variante der Version"]
        MF["manifest.json<br/>backtest_seconds, backtest_metrics"]
    end
    PP -->|"fit --backtest<br/>registry attach-backtest"| BP
    LJ -->|"Summe der Laufzeiten"| MF
    MC -->|"Zeilen der Variante"| MF
    BP -->|"registry sync<br/>einmal je Version"| MM[("meta.model_metric<br/>version, target, lead_day,<br/>n, mae, rmse, bias,<br/>pinball, coverage80")]
    MM --> GF["Grafana-Panel<br/>Champion und Challenger im Backtest (MAE)"]
```

`ml-train fit --variant <v> --backtest <ordner>` trainiert das endgültige Modell auf allen
Daten und legt dazu aus dem Backtest-Ordner **die Prognosen derselben Variante** als
`backtest.parquet` in die Registry (`cli.backtest_for`). Ins Manifest kommen die Laufzeit des
Backtests (`backtest_seconds`) und die Gesamtkennzahlen der Variante (`backtest_metrics`). Wurde
eine Version ohne `--backtest` trainiert, reicht `ml-train registry attach-backtest <version>
--backtest <ordner>` die Prognosen nach; der Backtest muss dieselbe Konfiguration und dieselbe
Variante enthalten.

Zu beachten: `backtest.parquet` enthält die Prognosen der **Testfenstermodelle** dieser Variante,
nicht des registrierten Modells selbst. Das endgültige Modell hat alle Daten gesehen und lässt
sich deshalb gar nicht ehrlich auf der Vergangenheit prüfen. Der Backtest bewertet das
**Rezept** (Konfiguration und Variante), das registrierte Modell ist dessen jüngste Anwendung.

`ml-train registry sync` (läuft nach `fit`, `promote` und jedem `ml-predict`-Lauf automatisch)
spiegelt die Registry nach `meta.model_version`, `meta.model_event` und `meta.model_metric`.
Die Kennzahlen entstehen dabei **einmal je Version** aus `backtest.parquet`
(`dbsync.metric_rows`), denn eine Version ändert sich nach dem Ablegen nicht mehr:

- je Ziel und Vorlauftag eine Zeile (`lead_day` 0 bis 7),
- je Ziel eine Zeile über alle Vorläufe mit `lead_day = -1` (0 ist seit `hours_utc` der Rest des
  Ausgabetags),
- Spalten `n`, `mae`, `rmse`, `bias`, `pinball`, `coverage80`,
- Spalte `season`: `all` über alle Jahreszeiten, sonst `Winter`, `Frühling`, `Sommer`, `Herbst`
  (Ortszeit des Liefertags), je Vorlauftag und über alle Vorlauftage,
- Spalte `scope`: `all` über alle Zeilen der Version; deckt ihr Backtest das Vergleichsfenster
  der Konfiguration ab (Kap. 7), zusätzlich dieselben Zeilen nur im Fenster unter dem Namen des
  Fensters (z. B. `w2024_2025`), ebenso für das mitlaufende Fenster (z. B.
  `roll_24m_202411_202610`). Dessen Name wechselt jeden Monat bzw. jede Jahreszeit; der nächste
  Abgleich rechnet die neue Sicht dann einmal für alle Versionen nach, ältere Sichten bleiben
  stehen. Die Panels zeigen nur das jeweils jüngste mitlaufende Fenster.

`meta.model_metric_scope` hält je Version und Sicht fest, ob sie geprüft wurde und ob das Fenster
abgedeckt ist (`covered`). So liest `registry sync` `backtest.parquet` je Version und Sicht nur
einmal, auch wenn das Fenster nicht abgedeckt ist. Ein neues Fenster (neuer `compare.name`) wird
beim nächsten Abgleich für alle Versionen nachgerechnet.

Die Kennzahlen mit `scope = 'all'` laufen über **alle** Zeilen der Version, nicht über die
gemeinsamen Zeilen mit anderen Versionen. Haben zwei Versionen Backtests über verschiedene
Zeiträume, ist ihr Vergleich nur ein Anhaltspunkt. Vergleichbar sind die Zeilen im Fenster; das
Panel „Champion und Challenger im Backtest“ zeigt beide Sichten (Spalte „Zeitraum“), die Zeilen
im Fenster zuerst. Es gruppiert die Versionen nach Prognosetiefe (Spalte „Tiefe“, längste zuerst)
und zeigt „Ø D+1–7“ und „Ø D+8–15“ getrennt, passend zu den Horizontklassen der Freigabe
(Kap. 10). Das Panel „Backtest je Jahreszeit im Vergleichsfenster“ zeigt je aktiver
Version den MAE je Jahreszeit im Fenster und daneben den Abstand zum Champion derselben
Konfiguration (negativ = besser). Entscheidend für die Freigabe bleibt der Vergleich in Kap. 10. Versionen ohne
`backtest.parquet` erscheinen im Panel ohne Kennzahlen.

Die Prognosefehler **im Betrieb** (Sicht `fcst.prediction_error`, P50 der laufenden Prognosen
gegen Ist) sind davon getrennt. Sie messen dieselbe Größe, aber erst ab der Registrierung und auf
echten Läufen von `ml-predict`.

## 10. Champion/Challenger auf Basis des Backtests

Ob ein Challenger Champion wird, entscheidet `registry evaluate` bzw. `registry promote` allein
aus den `backtest.parquet` beider Versionen (`registry.compare`). Geprüft wird je
**Horizontklasse** getrennt: „kurz“ (D+0 bis D+7) und „lang“ (ab D+8). Ein Challenger muss in
jeder Klasse bestehen, die er abdeckt:

- Hat der Champion Zeilen in der Klasse, ist er der Gegner (Ablauf unten).
- Hat er keine (Champion bis D+7, Challenger bis D+15), ist der Gegner die **Vorwochenprognose**
  aus den Ist-Werten des Challenger-Backtests: Wert vor k Wochen mit dem kleinsten k, der zur
  Ausgabezeit schon bekannt war (für D+8 bis D+13 also meist zwei Wochen). Sie hat keine
  Quantile, verglichen wird deshalb über `pinball50`.
- Deckt der Challenger eine Klasse des Champions nicht ab, wird er nicht Champion.

`registry evaluate` gibt die Tabelle je Klasse mit Spalte `reference` (`champion` oder
`vorwoche`) aus. Ablauf je Klasse:

```mermaid
flowchart TD
    A["backtest.parquet Champion<br/>(oder Vorwoche)<br/>backtest.parquet Challenger<br/>je Horizontklasse"] --> B["common_rows:<br/>nur Zeilen, die beide haben"]
    B -->|keine| X1["nein: keine gemeinsamen Backtest-Zeilen"]
    B --> C{"q10 überall vorhanden?"}
    C -->|ja| M1["Maß: pinball"]
    C -->|nein| M2["Maß: pinball50"]
    M1 --> D
    M2 --> W["Zeilen nach Jahr gewichten:<br/>jüngstes Jahr recent_weight (5),<br/>jedes davor 1 weniger, mindestens 1"]
    W --> D["je Ziel: Gewinn = 1 − Challenger / Champion"]
    D --> E{"Mittel der Gewinne<br/>über alle Ziele ≥ min_gain?"}
    E -->|nein| X2["nein: im gewichteten Mittel nicht besser"]
    E -->|ja| F{"max_group_loss gesetzt?"}
    F -->|nein| OK
    F -->|ja| G{"je Ziel × Vorlauftag × Jahreszeit<br/>mit n ≥ min_group_n:<br/>Verlust ≤ max_group_loss?"}
    G -->|nein| X3["nein: z. B. Preis Tag 1 Winter +7 % schlechter"]
    G -->|ja| OK["ja: Challenger wird Champion,<br/>alter Champion wird previous"]
```

Jede Zeile zählt mit dem Gewicht des Jahres (Ortszeit) ihrer Zielstunde. Das jüngste Jahr im
Vergleich bekommt `recent_weight`, das davor eins weniger usw., mindestens 1. Ein einzelnes Ziel
darf also schlechter sein, wenn die übrigen das im Mittel mehr als ausgleichen. Die Gewinne je
Ziel stehen trotzdem in der Ausgabe von `registry evaluate`.

**Spitzenstunden** zählen mit `spike_weight` w zusätzlich: Je Ziel wird
`(1 − w) · Verlust + w · Verlust der Spitzenstunden` verglichen (`pinball_spitze` bzw.
`pinball50_spitze`, gleiche Jahresgewichtung). Ein Challenger, der im Normalbereich etwas besser
ist, aber Preisspitzen glättet, gewinnt so nicht mehr allein über die vielen ruhigen Stunden.

Vorgaben in beiden Konfigurationen: `min_gain: 0.0`, `recent_weight: 5`, keine Grenze je
Gruppe; in `de_lu_v2` dazu `spike_weight: 0.25` (seit dem Prognosefehler vom 03.12.2026,
[Analyse](analysen/prognosefehler-2026-12-03/README.md)). Mit `max_group_loss` (z. B. `0.05`) und `min_group_n` (Vorgabe 200) lässt sich die
frühere Sperre gegen deutliche Verluste in einzelnen Gruppen wieder einschalten. Gibt es noch keinen Champion, wird jeder Challenger angenommen; fehlt einer
der beiden Versionen `backtest.parquet`, wird keiner. `--force` übergeht die Regel und wird im
Verlauf als „erzwungen“ vermerkt.

Damit der Vergleich fair ist, sollten beide Backtests aus **einem** Lauf stammen oder zumindest
denselben Testzeitraum abdecken. Der Vergleich schneidet sie zwar auf gemeinsame Zeilen zu,
überlappen sie aber nur wenige Monate, entscheidet eine einzelne Jahreszeit. Verglichen wird
außerdem nur innerhalb einer Registry-Linie: Jede Konfiguration (`de_lu_v1`, `de_lu_v2`) hat
ihren eigenen Champion. Ein Vergleich über Linien hinweg ist nicht implementiert.

## 11. Aufruf und Parameter

```bash
# Alle Varianten, Zeitfenster aus der Konfiguration
uv run ml-train --config config/ml/de_lu_v2.yaml backtest \
    --snapshot .ml-data/snap --out .ml-data/bt

# Nur zwei Varianten, kurzer Zeitraum mit Testfenstern zu je einem Monat und ohne Stride
uv run ml-train --config config/ml/de_lu_v2.yaml backtest \
    --snapshot .ml-data/snap --out .ml-data/bt-wx \
    --variant kalender --variant wetter --test-from 2026-09-15 --fold-months 1 --stride 1

# Endgültiges Modell mit den Backtest-Prognosen registrieren
uv run ml-train --config config/ml/de_lu_v2.yaml fit \
    --snapshot .ml-data/snap --variant frei --backtest .ml-data/bt --role challenger
```

| Parameter (YAML `backtest:`) | CLI | Vorgabe | Wirkung |
|---|---|---|---|
| `test_from` | `--test-from` | Pflicht | erster Testtag, Beginn von Testfenster 0 |
| `test_to` | `--test-to` | letzter Datentag | letzter Testtag |
| `fold_months` | `--fold-months` | 6 | Länge eines Testfensters; kürzer = häufiger neu trainiert, genauer, aber teurer |
| `gap_days` | – | 8 | Abstand von `train_to` zum Beginn des Testfensters |
| `oof_folds` | – | 3 | Blöcke für die Out-of-Fold-Prognosen der Stufe 1 |
| `train_issue_stride` | `--stride` | 2 | nur jeder n-te Ausgabetag im Training |
| `issue.hour_utc` | `--issue-hour` | 8 | eine feste Ausgabestunde statt `hours_utc` reihum |
| `calibration.months` | – | 0 (v2: 12) | Kalibrierung der Quantile je Testfenster, kostet je Testfenster ein zweites Training |

**Abbruch und Fortsetzen.** Der Backtest legt die Prognosen jedes Testfensters und jedes Verfahrens
sofort unter `<out>/teile/` ab (`backtest.Checkpoint`, eine Parquet-Datei je Testfenster und
Variante bzw. für die Vergleichsverfahren eines Testfensters). Bricht ein Lauf ab (Container beendet,
Speicher voll), setzt derselbe Aufruf mit demselben `--out` dort wieder an: Fertige Teile werden
übernommen, im Fortschritt erscheinen sie als eigener Schritt ohne Rechenzeit, nur die fehlenden
werden gerechnet. Ein Teil gilt nur, wenn Snapshot, die gemeinsamen Teile der Konfiguration,
die Definition seiner Variante und die Grenzen seines Testfensters gleich sind; das steckt im
Schlüssel im Dateinamen. Wer eine Variante ändert oder einen neuen Snapshot nimmt, rechnet also
genau die betroffenen Teile neu. Die Merkmale werden bei jedem Start neu gebildet. Nach dem
Schreiben der Ergebnisse wird `teile/` gelöscht; `lauf.json` vermerkt unter `reused_parts`, wie
viele Teile übernommen wurden.

**Zeitfenster.** Mit `--stop-at 08:00` (Ortszeit `PDB_LOCAL_TZ`, Vorgabe Europe/Berlin, oder
eine ISO-Zeit mit Zeitzone) beginnt der Backtest keinen Teil mehr, der nach der längsten
bisher gemessenen Dauer eines Teils über die Frist liefe. Er hält dann mit Rückgabewert 75 an,
`meta.ml_job` zeigt den Lauf als `aborted` mit dem Grund. Derselbe Aufruf setzt später an den
Zwischenständen fort. Die Dauer kennt er erst nach dem ersten fertigen Teil; der erste Teil
einer Nacht startet deshalb immer, wenn noch keiner gemessen ist. `--active` beschränkt den
Lauf auf die Varianten der aktiven Registry-Versionen (Champion, Challenger, Baseline, Vorgänger).

**Monatlicher Lauf.** `scripts/backtest-monatlich.sh` rechnet jeden Monat für jede
Konfiguration (`PDB_BT_CONFIGS`, Vorgabe `de_lu_v1 de_lu_v2`) einen Backtest der aktiven
Varianten im mitlaufenden Fenster (`--rolling --active`). Ein systemd-Timer startet ihn
werktags um 03:00, der Lauf hält vor 08:00 an (`PDB_BT_STOP`); am Wochenende ruht er. Je Monat
und Konfiguration entsteht unter `/data/monatlich/<JJJJMM>/` im Volume `ml-data` einmal ein
Snapshot `snap-<konfiguration>/` und der Backtest `<konfiguration>/`. Weil Snapshot und Fenster
im ganzen Monat gleich bleiben, passen die Zwischenstände der Vornacht; ist alles fertig, tut
das Skript bis zum Monatswechsel nichts mehr. Drei Monate bleiben liegen (`PDB_BT_KEEP`).
Grob gerechnet braucht eine Variante mit vier Testfenstern knapp 4 Stunden und ein Snapshot
1,5 Stunden; bei fünf Nachtstunden schaffen vier bis fünf aktive Varianten je Konfiguration
ihren Lauf in der ersten Woche. Alle Varianten (`PDB_BT_VARIANTS=all`, de_lu_v2 hat 17) passen
nicht in einen Monat.

```sh
sudo cp deploy/systemd/predictiondb-backtest@.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now predictiondb-backtest@<benutzer>.timer
journalctl -u 'predictiondb-backtest@*'        # Protokoll der Nächte
```

**Rechenaufwand.** Je Testfenster und Variante wird ein vollständiges `TwoStageModel` trainiert,
mit Kalibrierung zwei. Bei 6 Testfenstern und 15 Varianten sind das 90 bzw. 180 Trainings. Der
Fortschritt erscheint in `meta.ml_job` und im Grafana-Panel „Laufende Trainings und Backtests“,
mit einem Schritt je Testfenster und Variante (`Testfenster 3/6 · frei · 07/2025`). Für erste Versuche
helfen wenige Varianten (`--variant`), ein später `--test-from` oder längere Testfenster.

## 12. Was der Backtest zeigt und was nicht

**Er zeigt**, wie sich ein Rezept über mehrere Jahre, alle Jahreszeiten und mit wachsender
Historie geschlagen hätte, gemessen an denselben Stunden wie die Vergleichsverfahren und mit
dem Wissensstand des jeweiligen Ausgabezeitpunkts. Die Wettermerkmale stammen aus den damals
tatsächlich gerechneten GFS-Läufen, nicht aus einer Reanalyse, und sind daher so ungenau wie im
Betrieb.

**Er zeigt nicht**

- die Güte genau des registrierten Modells (siehe Kap. 9). Es hat mehr Daten gesehen als das
  Modell des letzten Testfensters; wie gut es tatsächlich ist, misst erst `fcst.prediction_error`.
- Ausfälle im Betrieb: fehlende Wetterläufe, verspätete Daten, Lücken in den Quellen. Der
  Snapshot enthält die Daten so, wie sie heute in der Datenbank stehen, also auch nachträglich
  ergänzte oder korrigierte Werte.
- Strukturbrüche nach dem Testzeitraum. Ein Modell, das 2024 bis 2026 gut war, kann bei neuen
  Preisniveaus, mehr Speichern oder einem anderen Marktdesign schlechter werden. Dafür laufen
  Challenger im Schatten mit, und `fcst.prediction_error` misst die Güte im Betrieb.
- kleine Unterschiede sicher. Unterschiede unter etwa 3 % zwischen ähnlichen Varianten lagen in
  den bisherigen Auswertungen im Rauschen der Merkmalsauswahl
  ([`prognose-de-lu-v2`](analysen/prognose-de-lu-v2/README.md)). Belastbar ist, was über
  Vorläufe, Jahreszeiten und Jahre in dieselbe Richtung zeigt.
