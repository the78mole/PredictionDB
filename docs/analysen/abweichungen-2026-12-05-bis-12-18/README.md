# Liegt die Preisprognose zu hoch? Abweichungen der Champion-Prognose vom 05. bis 18.12.2026

Einmalige Auswertung vom 19.12.2026, Auftrag in [job.yaml](job.yaml). Frage: Sollte man das
aktuelle Modell nachschärfen, weil es beim Preis zu ängstlich ist und tendenziell zu hoch
ansetzt?

## Ergebnis in Kürze

**Für die letzten zehn Tage stimmt der Eindruck, für das Modell insgesamt nicht.**

1. **Seit 09.12. lag die Prognose D+2 jeden Tag zu hoch, vom 14. bis 18.12. um 74 bis
   123 EUR/MWh.** Über alle 14 Liefertage liegt sie im Mittel 47 EUR/MWh zu hoch (D+3 bis D+7:
   62 bis 66). 60 % der Stunden lagen unter P10, statt 10 %. Werte in
   [tabellen/vorlauf.csv](tabellen/vorlauf.csv) und [tabellen/tageswerte.csv](tabellen/tageswerte.csv).
2. **Die Ursache ist ein Niveausprung im Markt, dem das Modell nicht folgt.** Bei gleicher
   Residuallast kostete Strom ab 09.12. deutlich weniger als im November: bei 40 bis 50 GW im
   Median 197 statt 244 EUR/MWh, bei 50 bis 60 GW 219 statt 317 EUR/MWh (01.–29.11.). Das Modell rechnete
   im selben Zeitraum mit 277 bzw. 354 EUR/MWh, also *mehr* als vorher. Der Grund ist das
   Grenzkostenniveau `gk_niveau` (Median des Preises im oberen Residuallast-Quartil der letzten
   14 Tage), auf das der Champion den Preis skaliert. Die Flaute vom 30.11. bis 08.12. hielt es
   bis zur Ausgabe vom 16.12. bei 347 bis 372 EUR/MWh
   ([tabellen/grenzkosten.csv](tabellen/grenzkosten.csv)). Am 15. und 16.12. kam ein zu
   niedriger Modellwind dazu (Residuallast 12 bis 14 GW zu hoch).
3. **Über zwei Jahre ist der Champion nicht zu hoch, sondern zu tief.** Im Backtest (24 Monate
   bis Ende November) liegt D+2 im Mittel 13 EUR/MWh *unter* dem Ist, in der zweiten Hälfte 2026
   sogar 28 EUR/MWh. Hohe Prognosen sind dabei nicht überzogen: auch in den Stunden mit der
   höchsten P50 relativ zum Preismittel der Vorwochen liegt das Ist im Mittel darüber. Das Modell hinkt dem Preisniveau hinterher. In steigendem Markt liegt es zu
   tief, nach einer Wende wie jetzt zu hoch.
4. **Nachschärfen lohnt sich mit einer Niveaukorrektur aus den eigenen Fehlern.** Alle
   Quantile werden um 75 % des Medians der D+2-Tagesfehler der letzten 14 Tage verschoben.
   Im Backtest sinkt der MAE D+2 damit um 12 % (24 Monate) bzw. 13 % (2024–2025) und um 20 %
   in der zweiten Hälfte 2026. Für D+2 bis D+7 sind es 8 bis 12 %. In 72 % der Monate ist die
   Korrektur besser. Das Ergebnis hängt wenig von Fensterlänge und Anteil ab
   ([tabellen/backtest_korrektur.csv](tabellen/backtest_korrektur.csv)). Gegenprobe außerhalb
   der Stichprobe: Wählt man Fenster und Anteil nur auf 2024, gewinnt 7 Tage / 75 % und senkt den
   MAE D+2 in 2025 bis November 2026 um 12 %; die gewählte Einstellung (14 Tage / 75 %) erreicht
   dort 13 % ([tabellen/backtest_auswahl.csv](tabellen/backtest_auswahl.csv)).
5. **Die letzten 14 Tage hätte sie nur wenig verbessert**, weil sie selbst nachläuft: D+2 MAE 56
   statt 61 EUR/MWh, D+2 bis D+7 76 statt 76. Die Korrektur erreichte erst ab der Ausgabe vom
   14.12. 21 bis 29 EUR/MWh ([tabellen/live_korrektur.csv](tabellen/live_korrektur.csv)).
   Eine schnelle Wende nach einer Knappheitsphase bleibt schwer.

![Tagespreis Ist gegen Prognose D+2, gk_niveau und Residuallastfehler](grafiken/tageswerte.png)

## Kennzahlen

| Quelle | Zeitraum | Vorlauf | MAE roh | MAE korrigiert | Bias roh | Bias korrigiert | Abdeckung roh / korr. | Pinball roh / korr. |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Backtest | 2024–2025 | D+2 | 23,4 | 20,3 | −11,3 | −3,2 | 0,83 / 0,81 | 7,26 / 6,95 |
| Backtest | 12/2024–11/2026 | D+2 | 25,8 | 22,6 | −13,1 | −3,9 | 0,87 / 0,83 | 8,08 / 7,78 |
| Backtest | 12/2024–11/2026 | D+2..7 | 29,3 | 26,8 | −12,3 | −3,1 | 0,86 / 0,83 | 9,29 / 9,09 |
| Backtest | 07–12/2026 | D+2 | 38,4 | 30,8 | −28,3 | −7,4 | 0,86 / 0,84 | 11,57 / 10,47 |
| Live | 05.–18.12.2026 | D+2 | 60,8 | 55,9 | +47,3 | +43,5 | 0,39 / 0,39 | 21,0 / 18,8 |
| Live | 05.–18.12.2026 | D+2..7 | 76,3 | 75,6 | +60,9 | +60,9 | 0,34 / 0,35 | 27,9 / 27,8 |

EUR/MWh, Stundenwerte. Abdeckung = Anteil der Stunden zwischen P10 und P90 (Soll 0,80), Pinball
gemittelt über P10, P50, P90. Alle Werte, dazu MAE der teuersten und billigsten 5 % der Stunden, in
[tabellen/zusammenfassung.csv](tabellen/zusammenfassung.csv). Die Korrektur senkt den Fehler
in den teuersten 5 % der Stunden deutlich (24 Monate D+2: 62 statt 74) und erhöht ihn in den
billigsten 5 % leicht (24 statt 22).

![Preis je Residuallast in vier Zeiträumen und Modell-P50 je Modell-Residuallast](grafiken/preis_je_residuallast.png)

![Monatsbias D+2 im Backtest, roh und korrigiert](grafiken/backtest_monate.png)

## Vorschlag

1. **Niveaukorrektur als Nachbearbeitung im Prognoselauf** (nach dem Modell, vor der Ablage auf
   Pages): Median der D+2-Tagesfehler der letzten 14 Liefertage mal 0,75 von allen Quantilen
   abziehen. Die Fehler sind aus den eigenen Ausgaben auf GHCR und den SMARD-Preisen bekannt.
   Kein Neutraining nötig. Vor dem Einschalten im echten Backtest-Lauf (`training.yml`) als
   Variante mitrechnen, damit die Promote-Regel entscheidet.
2. **Kein schärferes Modell in Richtung tiefer Preise.** Über zwei Jahre ist der Champion zu
   tief. Ein fester Abschlag würde ihn schlechter machen.
3. Der Bias wächst im Backtest innerhalb jeder Faltung mit dem Alter des Modells (z. B.
   Januar bis Juni 2024 von −20 auf −34). Regelmäßiges Neutrainieren hilft also ebenfalls; die
   Korrektur fängt den Rest dazwischen.

## Daten und Methode

- **Prognose live:** tägliche Champion-Ausgabe (13 UTC) aus dem öffentlichen GHCR-Paket
  `ghcr.io/the78mole/predictiondb-forecasts/de_lu`, Ausgaben 22.11. bis 18.12. Für Liefertag X
  ist die Ausgabe X−2 die letzte echte Preisprognose, weil X−1 schon das Auktionsergebnis
  enthält. Champion ab der Ausgabe vom 04.12. `momisch_gewichtet` (`…-805e0a`), davor
  `gk_skaliert_gefs` (`…-eaf869`). Modell-Residuallast = P50 Last − Wind − PV.
- **Backtest:** `predictions.parquet` aus dem Artefakt `backtest-26d0553d3e6727e1` des
  Laufs 49488344793 (Champion-Variante `wetter_frei_gk_skaliert_gefs_momisch_gewichtet`,
  sechs Halbjahresfaltungen 2024-01 bis 2026-12-11, je Tag eine Ausgabe um 2, 8, 14 oder 20 UTC).
- **Korrektur:** Für Ausgabetag i zählen nur Liefertage bis i−1. Raster: Fenster 3 bis 21 Tage,
  Anteil 25 bis 100 %, Median, Mittel und multiplikativ. Gewählt wurde Median, 14 Tage, 75 %.
  Multiplikativ war in 2024–2025 bei vollem Anteil schlechter (bis +17 % MAE).
- **Live-Korrektur:** Die GHCR-Ausgaben beginnen am 22.11. Für Ausgaben vor dem 08.12. stehen
  deshalb nur 7 bis 13 statt 14 Liefertage im Fenster (mindestens 7).
- **Ist:** SMARD-Stundenwerte Preis DE-LU, Last, Wind on/offshore, PV, Residuallast.
- **Grenzkostenniveau:** wie `ml_train` (`dataset._grenzkosten`), Fenster 14 Tage bis 11 UTC am
  Ausgabetag, SMARD-Residuallast 4359.

## Grenzen

- Die Backtest-Modelle sind je Faltung bis sechs Monate alt. Das Live-Modell wird öfter neu
  trainiert und hat deshalb vermutlich weniger Niveaufehler. Der Nutzen der Korrektur kann live
  kleiner sein als im Backtest.
- Die Korrektur reagiert mit einigen Tagen Verzug. Nach einer Knappheitsphase kann sie das
  Niveau kurz in die falsche Richtung ziehen, wie Anfang Dezember (−4 bis −9 EUR/MWh).
- Warum der Markt ab 09.12. bei gleicher Residuallast billiger wurde (Gaspreis, Importe,
  Feiertagsnähe), habe ich nicht geprüft. Für die Korrektur ist das egal.
- In 72 Prognosestunden (Vorlauf bis D+15) fehlte ein Erzeugungsziel; dort fehlt nur die
  Modell-Residuallast, die Preiskennzahlen sind vollständig (`tabellen/lauf.json`).
- 14 Liefertage sind wenig. Die Aussagen zum Modell stützen sich auf den Backtest.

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
  python docs/analysen/abweichungen-2026-12-05-bis-12-18/auswertung.py \
  --cache /tmp/abw --backtest /tmp/bt/predictions.parquet
```

Laufprotokoll in [tabellen/lauf.json](tabellen/lauf.json).
