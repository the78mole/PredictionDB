# Liegt die Preisprognose zu hoch? Abweichungen der Champion-Prognose vom 05. bis 23.12.2026

Einmalige Auswertung vom 19.12.2026, am 24.12. bis 23.12. verlängert und die Korrektur
nachgeschärft. Auftrag in [job.yaml](job.yaml). Frage: Sollte man das aktuelle Modell
nachschärfen, weil es beim Preis zu ängstlich ist und tendenziell zu hoch ansetzt?

## Ergebnis in Kürze

**Vom 09. bis 18.12. lag die Prognose deutlich zu hoch, seit 19.12. trifft sie wieder. Über
zwei Jahre liegt das Modell eher zu tief. Eine gk-bereinigte Niveaukorrektur hilft in beiden
Lagen.**

1. **09.–18.12.: jeden Tag zu hoch, vom 14. bis 18.12. um 74 bis 123 EUR/MWh.** Der Markt fiel
   bei gleicher Residuallast deutlich (40 bis 50 GW: 197 statt 244 EUR/MWh vom 01. bis
   29.11.), das Modell rechnete mit 277. Ursache war das Grenzkostenniveau `gk_niveau` (Median
   des Preises im oberen Residuallast-Quartil der letzten 14 Tage), das die Flaute vom 30.11.
   bis 08.12. bis zur Ausgabe vom 16.12. bei 347 bis 372 EUR/MWh hielt
   ([tabellen/grenzkosten.csv](tabellen/grenzkosten.csv)).
2. **19.–23.12.: das Modell zog von selbst nach.** `gk_niveau` fiel auf 204 bis 257, der
   Tagesfehler D+2 lag bei −12 bis +21 EUR/MWh, im Mittel +8
   ([tabellen/tageswerte.csv](tabellen/tageswerte.csv)). Über alle 19 Tage bleibt D+2 im
   Mittel 37 EUR/MWh zu hoch ([tabellen/vorlauf.csv](tabellen/vorlauf.csv)).
3. **Über zwei Jahre ist der Champion nicht zu hoch, sondern zu tief.** Im Backtest (24 Monate
   bis Ende November) liegt D+2 im Mittel 13 EUR/MWh *unter* dem Ist, in der zweiten Hälfte 2026
   28 EUR/MWh. Das Modell hinkt dem Preisniveau hinterher, in beide Richtungen. Ein fester
   Abschlag wäre falsch.
4. **Die einfache Niveaukorrektur** (alle Quantile um 75 % des Medians der D+2-Tagesfehler der
   letzten 14 Tage verschieben) senkt den MAE D+2 im Backtest um 12 % (24 Monate), half live
   aber kaum (50 → 49) und zog ab 19.12. doppelt ab: Sie korrigierte noch das alte, zu hohe
   Niveau, als das Modell es selbst schon gesenkt hatte (D+2 19.–23.12.: 29 statt 19).
5. **Nachgeschärft: gk-bereinigte Korrektur.** Vor dem Median wird jede alte Prognose auf das
   heutige `gk_niveau` umgerechnet (P50 × (gk heute / gk damals)^0,5). So zählt nur der
   Niveaufehler, den das Modell nicht schon selbst nachgezogen hat. **Live 05.–23.12. sinkt der
   MAE D+2 damit von 50 auf 40 EUR/MWh (−20 %), D+2 bis D+7 von 65 auf 54 (−17 %); 19.–23.12.
   bleibt er bei 18 statt 19.** Im Backtest ist sie etwas besser als die einfache Korrektur
   (24 Monate D+2: −14 % statt −12 %, Pinball −5 %) und in 75 % der Monate besser als roh.

![Tagespreis Ist gegen Prognose D+2 mit beiden Korrekturen, gk_niveau und Residuallastfehler](grafiken/tageswerte.png)

## Kennzahlen

| Quelle | Zeitraum | Vorlauf | MAE roh | einfach | gk-bereinigt | Bias roh | Bias gk-bereinigt | Pinball roh / gk |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Backtest | 2024–2025 | D+2 | 23,4 | 20,3 | 19,9 | −11,3 | −3,5 | 7,26 / 6,86 |
| Backtest | 12/2024–11/2026 | D+2 | 25,8 | 22,6 | 22,2 | −13,1 | −4,4 | 8,08 / 7,65 |
| Backtest | 12/2024–11/2026 | D+2..7 | 29,3 | 26,8 | 26,4 | −12,3 | −3,6 | 9,29 / 8,96 |
| Backtest | 07–12/2026 | D+2 | 38,4 | 30,8 | 30,5 | −28,3 | −9,6 | 11,57 / 10,30 |
| Live | 05.–23.12. | D+2 | 49,7 | 48,7 | 39,6 | +37,0 | +20,8 | 17,5 / 13,1 |
| Live | 05.–23.12. | D+2..7 | 64,6 | 62,7 | 53,6 | +51,3 | +35,3 | 23,6 / 19,0 |
| Live | 05.–18.12. | D+2 | 60,8 | 55,9 | 47,5 | +47,3 | +28,9 | 21,0 / 15,3 |
| Live | 19.–23.12. | D+2 | 18,7 | 28,8 | 17,6 | +8,0 | −2,0 | 7,5 / 6,9 |

EUR/MWh, Stundenwerte. Pinball gemittelt über P10, P50, P90. Alle Werte, dazu Abdeckung und MAE
der teuersten und billigsten 5 % der Stunden, in
[tabellen/zusammenfassung.csv](tabellen/zusammenfassung.csv). Das Raster der einfachen
Korrektur steht in [tabellen/backtest_korrektur.csv](tabellen/backtest_korrektur.csv), die
Gegenprobe außerhalb der Stichprobe (Raster nur auf 2024 wählen, 2025–2026 testen: −12 bis −13 %)
in [tabellen/backtest_auswahl.csv](tabellen/backtest_auswahl.csv), die täglichen Korrekturen in
[tabellen/live_korrektur.csv](tabellen/live_korrektur.csv).

![Preis je Residuallast in fünf Zeiträumen und Modell-P50 je Modell-Residuallast](grafiken/preis_je_residuallast.png)

![Monatsbias D+2 im Backtest, roh und gk-bereinigt korrigiert](grafiken/backtest_monate.png)

## Vorschlag

1. **gk-bereinigte Niveaukorrektur als Nachbearbeitung** in `ml_train`: im Backtest als eigene
   Methode neben der Variante (damit die Promote-Regel entscheidet) und im täglichen
   Prognoselauf hinter einem Schalter. Kein Neutraining nötig.
2. **Kein fester Abschlag.** Über zwei Jahre ist der Champion zu tief.
3. Regelmäßiges Neutrainieren hilft zusätzlich: der Bias wächst im Backtest innerhalb jeder
   Faltung mit dem Alter des Modells.

## Daten und Methode

- **Prognose live:** tägliche Champion-Ausgabe (13 UTC) aus dem öffentlichen GHCR-Paket
  `ghcr.io/the78mole/predictiondb-forecasts/de_lu`, Ausgaben 22.11. bis 21.12. Für Liefertag X
  ist die Ausgabe X−2 die letzte echte Preisprognose, weil X−1 schon das Auktionsergebnis
  enthält. Champion ab der Ausgabe vom 04.12. `momisch_gewichtet` (`…-805e0a`), davor
  `gk_skaliert_gefs` (`…-eaf869`). Modell-Residuallast = P50 Last − Wind − PV.
- **Backtest:** `predictions.parquet` aus dem Artefakt `backtest-26d0553d3e6727e1` des
  Laufs 49488344793 (Champion-Variante `wetter_frei_gk_skaliert_gefs_momisch_gewichtet`,
  sechs Halbjahresfaltungen 2024-01 bis 2026-12-11, je Tag eine Ausgabe um 2, 8, 14 oder 20 UTC).
- **Korrektur:** Für Ausgabetag i zählen nur Liefertage bis i−1. Raster: Fenster 3 bis 21 Tage,
  Anteil 25 bis 100 %, Median, Mittel und multiplikativ. Gewählt wurde Median, 14 Tage, 75 %.
  Multiplikativ war in 2024–2025 bei vollem Anteil schlechter (bis +17 % MAE).
- **gk-bereinigte Korrektur:** wie oben, aber jede alte D+2-Prognose wird vor dem Median auf das
  `gk_niveau` des aktuellen Ausgabetags umgerechnet: P50 × (gk heute / gk damals)^0,5. Der
  Exponent 0,5 trägt dem Rechnung, dass der Champion den Preis nur teilweise über `gk_niveau`
  skaliert (Mischbezug). Fenster 14 Tage und Anteil 75 % blieben; im Raster über 7/14/21 Tage
  und 50/75/100 % lag 14 Tage / 75 % im Backtest und live vorn oder knapp dahinter.
- **Live-Korrektur:** Die GHCR-Ausgaben beginnen am 22.11. Für Ausgaben vor dem 08.12. stehen
  deshalb nur 7 bis 13 statt 14 Liefertage im Fenster (mindestens 7).
- **Ist:** SMARD-Stundenwerte Preis DE-LU, Last, Wind on/offshore, PV, Residuallast.
- **Grenzkostenniveau:** wie `ml_train` (`dataset._grenzkosten`), Fenster 14 Tage bis 11 UTC am
  Ausgabetag, SMARD-Residuallast 4359.

## Grenzen

- Die Backtest-Modelle sind je Faltung bis sechs Monate alt. Das Live-Modell wird öfter neu
  trainiert und hat deshalb vermutlich weniger Niveaufehler. Der Nutzen der Korrektur kann live
  kleiner sein als im Backtest.
- Die Korrektur reagiert mit einigen Tagen Verzug. Die einfache Variante zog nach dem
  Rückgang von `gk_niveau` ab 19.12. doppelt ab (D+2 im Mittel 25 EUR/MWh zu tief). Die
  gk-bereinigte Variante vermeidet das, im Backtest ist der Unterschied aber klein.
- Der Fehler der teuersten 5 % der Stunden steigt live mit der gk-bereinigten Variante (77 statt
  70 EUR/MWh), im Backtest bleibt er gleich.
- Warum der Markt ab 09.12. bei gleicher Residuallast billiger wurde (Gaspreis, Importe,
  Feiertagsnähe), habe ich nicht geprüft. Für die Korrektur ist das egal.
- In 72 Prognosestunden (Vorlauf bis D+15) fehlte ein Erzeugungsziel; dort fehlt nur die
  Modell-Residuallast, die Preiskennzahlen sind vollständig (`tabellen/lauf.json`).
- 19 Liefertage sind wenig. Die Aussagen zum Modell stützen sich auf den Backtest.

## Quellen

- Bundesnetzagentur | SMARD.de, CC BY 4.0: Day-Ahead-Preis DE-LU, Last, Erzeugung, Residuallast.
- PredictionDB (the78mole), CC BY 4.0: tägliche Champion-Prognose (GHCR-Paket
  `predictiondb-forecasts/de_lu`) und Backtest-Vorhersagen, mit den dort genannten Quellen
  (u. a. NOAA GFS/GEFS, gemeinfrei; Marktstammdatenregister, DL-DE BY 2.0).

## Nachvollziehen

```bash
# aus der Repo-Wurzel; das Backtest-Artefakt läuft nach 90 Tagen ab
gh run download 49488344793 -R the78mole/predictiondb -n backtest-26d0553d3e6727e1 -D /tmp/bt
uv run --no-project --with pandas --with pyarrow --with matplotlib --with httpx --with pyyaml \
  python docs/analysen/abweichungen-2026-12-05-bis-12-23/auswertung.py \
  --cache /tmp/abw --backtest /tmp/bt/predictions.parquet
```

Laufprotokoll in [tabellen/lauf.json](tabellen/lauf.json).
