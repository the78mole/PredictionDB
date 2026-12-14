# Abweichungen der Champion-Prognose vom 30.11. bis 13.12.2026: Last, Wind und Preisniveau

Einmalige Auswertung vom 14.12.2026, Auftrag in [job.yaml](job.yaml). Frage: Woher kamen die
starken Last- und Preisabweichungen der letzten 14 Tage, und zwar nicht nur bei den Spitzen,
sondern auch bei den mittleren Tagespreisen?

## Ergebnis in Kürze

**Die zwei Wochen zerfallen in zwei Phasen mit Fehlern in entgegengesetzter Richtung.** Über
alle 14 Tage liegt die Prognose D+2 im Tagesmittel nur 6 EUR/MWh zu tief, aber mit einem
mittleren Tagesfehler von 57 EUR/MWh. Nur 61 % der Stunden lagen zwischen stündlichem P10 und P90 (Soll 80 %), Werte in [tabellen/zusammenfassung.csv](tabellen/zusammenfassung.csv).

| Phase | Tage | Ist | Modell D+2 | Bias | MAE Tagesmittel | Residuallast Modell − Ist |
|---|---:|---:|---:|---:|---:|---:|
| Flaute 30.11.–08.12. | 9 | 322,6 | 289,2 | **−33,5** | 64,7 | −6,3 GW |
| windig 09.12.–13.12. | 5 | 177,6 | 221,8 | **+44,2** | 44,2 | +1,6 GW |
| alle 14 Tage | 14 | 270,8 | 265,1 | −5,7 | 57,4 | −3,5 GW |

Preise in EUR/MWh, Werte in [tabellen/phasen.csv](tabellen/phasen.csv).

1. **Flaute (30.11.–08.12.): Das Modell sah im Mittel 6,3 GW zu wenig Residuallast.** Rund die
   Hälfte davon kommt vom Wind (Modell +3,1 GW zu hoch), ein Drittel von der Last (−2,2 GW zu
   tief) und der Rest von der PV (+1,0 GW, doppelt so viel wie Ist). Der Windfehler ist
   systematisch: **In Stunden mit weniger als 5 GW Ist-Wind rechnet das Modell im Mittel mit
   6,2 GW statt 1,9 GW, also dem 3,3-Fachen** (ÜNB: 2,5 GW). Bei starkem Wind (über 30 GW)
   liegt es dagegen 8 % zu tief. Das Modell zieht den Wind also zur Mitte. Dazu kommt der
   steile Knappheitsrand oberhalb von etwa 55 GW Residuallast am 03., 04. und 07.12., den kein
   Modell aus dem Gelernten treffen kann (siehe [prognosefehler-2026-12-03](../prognosefehler-2026-12-03/README.md)).
2. **Windige Phase (09.–13.12.): Das Modell lag jeden Tag 27 bis 60 EUR/MWh zu hoch, obwohl
   die Residuallast im Mittel fast stimmte.** Ursache ist vor allem das Grenzkostenniveau
   (`gk_niveau`), auf das der Champion den Preis skaliert: der Median des Preises in den
   Stunden hoher Residuallast der letzten 14 Tage. Die Knappheitsstunden vom 03. und 04.12.
   (teuerste Stunde 936,9 EUR/MWh am 03.12. um 16 Uhr) landeten genau in diesem oberen Quartil und hoben das Niveau von 296 auf
   bis zu 372 EUR/MWh (+26 %). Der Markt fiel bei viel Wind aber sofort auf das
   November-Niveau zurück (146 bis 196 EUR/MWh bei 22 bis 37 GW Residuallast, wie Mitte
   November). **Rechnet man die Prognose auf das Niveau ohne die Stunden vom 03./04.12. um,
   schrumpft der Fehler dieser fünf Tage von +44 auf +20 EUR/MWh.**
3. **Die Last war nicht das Hauptproblem.** Das Lastmodell lag im Tagesmittel 2,0 GW daneben
   und damit besser als die ÜNB-Day-Ahead-Prognose (2,8 GW). In der Flaute unterschätzten
   beide die Last (Modell −2,2, ÜNB −3,7 GW), am Wochenende 12./13.12. lag das Modell 2 bis
   2,5 GW zu hoch. Für den Preis wiegt der Windfehler in der Flaute schwerer.

![Tagespreis Ist gegen Prognose D+2 und Residuallastfehler](grafiken/tageswerte.png)

## Tageswerte

| Tag | Ist | D+2 | D+2 − Ist | D+3 − Ist | Std. im Band | Last Modell − Ist | Wind Ist / ÜNB / Modell | RL Modell − Ist |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Mo 30.11. | 252,3 | 311,7 | +59,4 | +44,1 | 24 | −2,9 | 13,3 / 13,2 / 12,4 | −2,9 |
| Di 01.12. | 217,6 | 249,1 | +31,5 | +76,3 | 24 | −3,2 | 21,4 / 23,9 / 21,6 | −4,4 |
| Mi 02.12. | 237,8 | 236,2 | −1,7 | −16,6 | 24 | −2,2 | 22,3 / 24,1 / 26,0 | −7,1 |
| Do 03.12. | 558,0 | 297,1 | −260,9 | −269,3 | 9 | −0,9 | 3,6 / 4,6 / 10,1 | −7,9 |
| Fr 04.12. | 491,0 | 397,7 | −93,3 | −193,1 | 5 | −1,1 | 2,2 / 2,8 / 6,3 | −6,8 |
| Sa 05.12. | 272,4 | 292,4 | +19,9 | +79,0 | 19 | −2,6 | 1,3 / 2,3 / 5,0 | −7,5 |
| So 06.12. | 259,2 | 229,7 | −29,5 | +3,3 | 24 | −2,4 | 1,9 / 2,6 / 6,1 | −7,6 |
| Mo 07.12. | 352,6 | 296,1 | −56,5 | −54,9 | 19 | −2,9 | 8,5 / 8,7 / 11,7 | −7,1 |
| Di 08.12. | 262,7 | 292,5 | +29,8 | +14,7 | 1 | −1,5 | 19,4 / 21,4 / 22,6 | −5,1 |
| Mi 09.12. | 195,8 | 231,6 | +35,8 | +56,2 | 1 | −1,9 | 30,2 / 33,4 / 30,1 | −2,1 |
| Do 10.12. | 181,1 | 238,8 | +57,7 | +54,5 | 10 | +1,0 | 37,7 / 34,1 / 31,2 | +6,9 |
| Fr 11.12. | 176,7 | 217,2 | +40,5 | +54,0 | 16 | +0,4 | 35,3 / 34,3 / 35,2 | +0,9 |
| Sa 12.12. | 188,2 | 248,6 | +60,4 | +56,3 | 5 | +2,1 | 24,0 / 21,4 / 21,5 | +4,7 |
| So 13.12. | 146,2 | 172,8 | +26,6 | +79,9 | 24 | +2,5 | 30,9 / 31,1 / 35,8 | −2,6 |

Preise in EUR/MWh, Last, Wind und Residuallast (RL) in GW, Tagesmittel. „Std. im Band“: Stunden mit Ist-Preis zwischen P10 und P90 (von 24). P10 und P90 in der Grafik sind Mittel der stündlichen Quantile, kein Quantil des Tagesmittels. Alle Spalten in
[tabellen/tageswerte.csv](tabellen/tageswerte.csv). Bis 03.12. war `gk_skaliert_gefs`
(`…-eaf869`) Champion, ab der Ausgabe vom 04.12. `momisch_gewichtet` (`…-805e0a`), also ab
Liefertag 06.12. für D+2.

## Wind in der Flaute

Über alle Liefertage seit 25.11. (456 Stunden, Ausgabe D+2):

| Ist-Wind | Stunden | Ist | ÜNB | Modell D+2 | Modell / Ist |
|---|---:|---:|---:|---:|---:|
| 0–5 GW | 102 | 1,9 | 2,5 | 6,2 | 3,3 |
| 5–10 GW | 19 | 8,5 | 8,5 | 12,1 | 1,4 |
| 10–20 GW | 103 | 15,2 | 15,0 | 16,9 | 1,1 |
| 20–30 GW | 142 | 24,4 | 24,3 | 24,3 | 1,0 |
| 30–60 GW | 90 | 36,3 | 35,1 | 33,5 | 0,9 |

Werte in [tabellen/wind_klassen.csv](tabellen/wind_klassen.csv). Im mittleren Bereich trifft das
Modell den Wind so gut wie die ÜNB. An beiden Rändern zieht es zur Mitte, und am unteren Rand
ist das in GW zwar wenig, aber für den Preis teuer, weil dort jedes GW auf eine steile
Angebotskurve trifft. Mögliche Gründe sind ein zu grobes Wetterfeld (GFS 0,25°, GEFS 0,5°), das
schwache Windfelder glättet, und die Mittelung über die Ensemble-Mitglieder, die bei
unsicherem Flautenende den Mittelwert anhebt. Am 03.12. lag auch der jüngere GFS-Lauf noch bei
7,9 GW ([prognosefehler-2026-12-03](../prognosefehler-2026-12-03/README.md)).

![Wind je Klasse: Ist, ÜNB und Modell](grafiken/wind_klassen.png)

## Grenzkostenniveau nach der Knappheit

Der Champion teilt den Preis durch `gk_niveau` und lernt nur das Verhältnis dazu. Steigt das
Niveau, steigt die ganze Prognose mit. Nachgerechnet wie im Modell (14 Tage, Median des
Preises in den Stunden mit Residuallast im oberen Quartil):

| Liefertag | Ausgabe | gk_niveau | ohne 03./04.12. | Std. 03./04. / oberes Quartil | D+2 | umskaliert | Ist |
|---|---|---:|---:|---:|---:|---:|---:|
| 05.12. | 03.12. | 304,5 | 302,4 | 7 / 78 | 292,4 | 290,4 | 272,4 |
| 06.12. | 04.12. | 329,6 | 307,7 | 28 / 78 | 229,7 | 214,4 | 259,2 |
| 07.12. | 05.12. | 350,8 | 305,1 | 37 / 81 | 296,1 | 257,5 | 352,6 |
| 08.12. | 06.12. | 346,7 | 304,4 | 36 / 84 | 292,5 | 256,8 | 262,7 |
| 09.12. | 07.12. | 359,2 | 320,6 | 34 / 84 | 231,6 | 206,7 | 195,8 |
| 10.12. | 08.12. | 372,5 | 325,5 | 34 / 84 | 238,8 | 208,7 | 181,1 |
| 11.12. | 09.12. | 372,5 | 331,9 | 34 / 84 | 217,2 | 193,6 | 176,7 |
| 12.12. | 10.12. | 372,5 | 331,9 | 34 / 84 | 248,6 | 221,6 | 188,2 |
| 13.12. | 11.12. | 354,3 | 325,5 | 34 / 84 | 172,8 | 158,7 | 146,2 |

Werte in [tabellen/grenzkosten.csv](tabellen/grenzkosten.csv). Ab der Ausgabe vom 05.12. machen die 34 bis 37 Stunden vom 03./04.12. fast die Hälfte der 81 bis 84 Stunden im oberen Quartil aus. Die Gegenrechnung behält die Quartilschwelle des vollen Fensters und nimmt nur diese Stunden heraus. Ein einzelnes
Knappheitsereignis verschiebt damit für zwei Wochen das Bezugsniveau. Das ist das Gegenstück zum
Befund vom 29.10. ([preisabweichung-2026-10-29](../preisabweichung-2026-10-29/README.md)): Damals
fehlte ein Niveauanstieg, jetzt hält das Niveau einen Anstieg fest, der kein Brennstoffeffekt
war, sondern Knappheit. Am 06. und 07.12. half der Anstieg zufällig (ohne ihn wäre der 07.12. um −95 statt −57 EUR/MWh daneben gewesen), danach schadete er.

![Grenzkostenniveau und Fehler mit und ohne die Knappheitsstunden](grafiken/grenzkosten.png)

## Zerlegung des Tagesfehlers

Grobe Zerlegung je Tag in [tabellen/zerlegung.csv](tabellen/zerlegung.csv):

- **Residuallastanteil** = Steigung × Residuallastfehler. Die Steigung kommt aus den
  Tagesmitteln seit 01.11. ohne 03./04.12. (40 Tage): 3,9 EUR/MWh je GW ([tabellen/preis_je_residuallast.csv](tabellen/preis_je_residuallast.csv), [tabellen/zusammenfassung.csv](tabellen/zusammenfassung.csv)).
- **Niveauanteil** = P50 − P50 × gk_ohne / gk.
- **Rest** = alles andere.

| Phase | Bias | Residuallast | Niveau | Rest |
|---|---:|---:|---:|---:|
| Flaute 30.11.–08.12. | −33,5 | −24,5 | +10,2 | −19,2 |
| windig 09.12.–13.12. | +44,2 | +6,0 | +24,0 | +14,2 |

In der Flaute erklärt die Residuallast den größten Teil, der Rest stammt fast ganz vom 03.12.
(−230) und 04./07.12. (−67/−70): Dort ist der Preis viel steiler als die lineare Steigung. Am
30.11. und 01.12. lag das Modell dagegen 59 und 32 EUR/MWh zu hoch, obwohl es zu wenig
Residuallast sah. Das lief noch mit dem alten Champion und lässt sich hier nicht weiter
zuordnen. In der windigen Phase dominiert das Niveau. Am 10. und 12.12. kam zusätzlich ein
Residuallastfehler dazu (Wind 6,5 bzw. 2,5 GW zu tief, Last 1 bis 2 GW zu hoch).

## Was helfen würde

Vorschläge, nicht umgesetzt:

1. **Grenzkostenniveau gegen Knappheit abschirmen:** Stunden mit Residuallast über dem
   Knappheitsrand (etwa 55 GW, oder Marge aus der Merit-Order-Basis) aus `gk_niveau`
   herausnehmen, oder statt des Medians des oberen Quartils ein Quantil der mittleren
   Residuallast (z. B. 40–60 %) nehmen. Danach Backtest gegen `momisch_gewichtet`.
2. **Windkalibrierung am unteren Rand:** Stufe 1 (Wind aus Wetter) je Leistungsklasse
   nachkalibrieren, z. B. isotone Regression Modellwind → Ist-Wind auf den letzten 12 Monaten,
   oder ICON-EU/D2 als zweite Wetterquelle (offener Vorschlag aus #326).
3. **Bandbreite:** Nur 61 % der Stunden im P10–P90-Band. Die bedingte Kalibrierung je
   Residuallastklasse sollte Flautentage breiter machen; das ließe sich mit diesen 14 Tagen als
   Testfall prüfen.

## Daten und Methode

- **Prognose:** tägliche Champion-Ausgabe (13 UTC) aus dem öffentlichen GHCR-Paket
  `ghcr.io/the78mole/predictiondb-forecasts/de_lu`, ein Tag je Ausgabe. Für Liefertag X ist die
  Ausgabe X−2 die letzte echte Preisprognose, weil X−1 schon das Auktionsergebnis enthält. D+3
  als Gegenprobe. Es zählen die P50, für das Band P10 und P90.
- **Ist und ÜNB:** SMARD-Stundenwerte (Preis DE-LU, Last, Wind on/offshore, PV,
  Residuallast und die Day-Ahead-Prognosen der ÜNB). Residuallast hier immer
  Last − Wind − PV.
- **Grenzkostenniveau:** wie `ml_train` (`dataset._grenzkosten`), Fenster 14 Tage bis 11 UTC am Ausgabetag (Ausgabe 13 UTC minus 2 h Verzug der Ist-Werte, wie `dataset._known_until`), SMARD-Ist-Residuallast 4359.

## Grenzen

- Die Umskalierung mit gk_ohne / gk ist eine Näherung. Das Modell sieht `gk_niveau` auch als
  Merkmal (14/28/56 Tage) und im Mischbezug mit dem Vortagesmittel. Ein Neulauf des Champions
  mit geändertem Niveau würde das genauer zeigen.
- Die lineare Steigung (3,9 EUR/MWh je GW) unterschätzt den Residuallastanteil oberhalb von
  etwa 55 GW deutlich. Der Rest an Knappheitstagen ist deshalb zum Teil Residuallast.
- 14 Tage sind wenig. Der Windbefund stützt sich auf 102 Flautenstunden aus zwei
  Flautenperioden.
- Nachrichten zu Gaspreis und Marktlage habe ich nicht ausgewertet. Die Ist-Preise der windigen
  Phase liegen bei gleicher Residuallast auf dem Niveau von Mitte November, ein
  Brennstoffsprung ist darin nicht zu sehen.

## Quellen

- Bundesnetzagentur | SMARD.de, CC BY 4.0: Day-Ahead-Preis DE-LU, Last, Erzeugung, ÜNB-Prognosen.
- PredictionDB (the78mole), CC BY 4.0: tägliche Champion-Prognose, GHCR-Paket
  `predictiondb-forecasts/de_lu`, mit den dort genannten Quellen (u. a. NOAA GFS/GEFS,
  gemeinfrei; Marktstammdatenregister, DL-DE BY 2.0).

## Nachvollziehen

```bash
# aus der Repo-Wurzel
uv run --no-project --with pandas --with matplotlib --with httpx --with pyyaml \
  python docs/analysen/abweichungen-2026-11-30-bis-12-13/auswertung.py --cache /tmp/abw
```

Laufprotokoll in [tabellen/lauf.json](tabellen/lauf.json).
