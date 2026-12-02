# Donnerstag, 03.12.2026: Warum die Champion-Prognose um 260 EUR/MWh zu tief lag

Einmalige Auswertung vom 02.12.2026, Auftrag in [job.yaml](job.yaml). Frage: Warum lagen wir
für morgen (Donnerstag, 03.12.2026) so sehr daneben, und gibt es Nachrichten, die das erklären?

## Ergebnis in Kürze

**Die Day-Ahead-Auktion ergab für Donnerstag 558,0 EUR/MWh im Tagesmittel, mehr als das
Doppelte des Vortags (237,8).** Die teuerste Stunde (16–17 Uhr) kostet 936,9 EUR/MWh, die
teuerste Viertelstunde 994,2. Unsere Champion-Prognose
(`de_lu_v2-wetter_frei_gk_skaliert_gefs-202611201747-eaf869`, Ausgabe 01.12. 13 UTC, also D+2)
sagte **297,1 EUR/MWh** voraus. Das ist ein Fehler von −261 EUR/MWh, in 15 von 24 Stunden lag
der Preis sogar über dem P90. In den neun Tagen davor lag derselbe Abstand D+2 im Mittel bei
36 EUR/MWh ohne nennenswerten Bias. Der 03.12. ist also ein Ausreißer, kein Dauerfehler.

Zwei Ursachen erklären den Fehler, die zweite wiegt schwerer:

1. **Unser Wind war doppelt so hoch wie der der Netzbetreiber.** Die ÜNB erwarten für Donnerstag
   im Mittel nur 4,6 GW Wind (onshore 3,5, offshore 1,0), am Nachmittag 1,8 GW. Unser Modell
   rechnete aus dem GFS-Lauf vom 01.12. mit 10,1 GW (nachmittags 6,7). Auch der GFS-Lauf vom
   02.12. lag mit 7,9 GW noch deutlich darüber. Damit sah das Modell im Mittel 5,5 GW weniger
   Residuallast (51,4 statt 56,9 GW). Mit dem ÜNB-Wind hätte schon die einfache Preiskurve der
   letzten fünf Wochen **378** statt **325 EUR/MWh** ergeben. Der Windfehler kostet also rund
   50 EUR/MWh.
2. **Die Residuallast lag am Rand dessen, was das Modell je gesehen hat, und dort wird der Preis
   sehr steil.** Am Donnerstag liegen 17 Stunden über 55 GW und fünf über 65 GW, mit bis zu
   68,5 GW. Das ist mehr als jede Stunde in 2026 bisher (64,5 GW) und so viel wie in den
   Spitzen 2021 und 2022. Seit dem 28.10. gab es nur 14 Stunden über 60 GW und keine über
   65 GW. Oberhalb von etwa 58 GW springt der Preis von 350 auf 600 bis 940 EUR/MWh. Ein auf
   Bäumen und Quantilen aufgebautes Modell kann über das Gelernte nicht hinausgehen: unser P90
   reicht am Donnerstag nirgends über 475 EUR/MWh. Dieser Knick erklärt die übrigen rund
   180 EUR/MWh.

**Die Nachrichten bestätigen das Bild:** eine Windflaute bei Frost über Nordwesteuropa. Bloomberg
berichtet, dass der deutsche Wind „von mehr als 20 auf rund 2 Gigawatt“ fällt und die Spitzenlast
am Donnerstag über 70 GW steigen dürfte. Auch Großbritannien erreicht mit 327 GBP/MWh den
höchsten Preis seit 2022. Der Gaspreis war **nicht** der Auslöser: TTF lag am 01./02.12. bei
rund 83 EUR/MWh und fiel eher. Alle Nachbarn im Osten und Norden (DK, NL, PL, CZ, AT) lagen
innerhalb von 26 EUR/MWh beim deutschen Preis. Deutlich billiger waren nur Belgien (463),
Frankreich, die Schweiz, Norditalien, Norwegen und Schweden, und von dort reichten die Leitungen
offenbar nicht.

| Tagesmittel 03.12. | Wert |
|---|---:|
| Day-Ahead Ist | 558,0 EUR/MWh |
| Champion D+2 (P50, Ausgabe 01.12.) | 297,1 EUR/MWh |
| Champion D+3 (P50, Ausgabe 30.11.) | 288,8 EUR/MWh |
| Preiskurve seit 28.10. mit Modellwind | 325,2 EUR/MWh |
| Preiskurve seit 28.10. mit ÜNB-Wind | 378,3 EUR/MWh |
| Wind ÜNB-Prognose / Modell D+2 / Modell D+1 | 4,6 / 10,1 / 7,9 GW |
| Residuallast ÜNB (Mittel / Maximum) | 56,9 / 68,5 GW |

Werte in [tabellen/zusammenfassung.csv](tabellen/zusammenfassung.csv),
[tabellen/kontrafaktisch.csv](tabellen/kontrafaktisch.csv) und
[tabellen/eingaenge.csv](tabellen/eingaenge.csv).

![Stundenverlauf 03.12.: Ist, Prognose, Wind und Residuallast](grafiken/stunden_03_12.png)

## Stundenverlauf

Bis 6 Uhr trifft die Prognose gut (Fehler unter 25 EUR/MWh). Ab 7 Uhr steigt die Residuallast
über 60 GW, und der Preis springt auf 600 bis 800 EUR/MWh. Mittags drückt die PV (bis 9,5 GW) die
Residuallast auf 59 GW, der Preis sinkt auf rund 620. Ab 14 Uhr fällt die PV weg, der Wind liegt
nach ÜNB-Prognose bei nur 1,7–3 GW, die Residuallast erreicht 68 GW, der Preis 900 bis
940 EUR/MWh. Das Modell sieht im Tagesgang dieselbe Form, aber mit 300 bis 364 EUR/MWh viel zu
flach ([tabellen/stunden_03_12.csv](tabellen/stunden_03_12.csv)).

Beim Wind lag das Modell die ganze Nacht 4–5 GW über den ÜNB, am Nachmittag sogar 5–8 GW
(Modell 8,6–10,8 GW, ÜNB 1,7–3,3 GW). Die Last selbst war nicht das Problem: Das Lastmodell
erwartete 64,9 GW im Mittel, die ÜNB 63,4 GW. Die Ist-Last (Ziel des Lastmodells) liegt in den
letzten 30 Tagen im Mittel 2,2 GW über der ÜNB-Lastprognose, beides passt also zusammen.

## Preis je Residuallast

![Preis je Residuallast seit 28.10.](grafiken/preis_je_residuallast.png)

Grau sind alle Stunden seit dem 28.10. (gleiches Gasniveau, vgl.
[samstagspreis-2026-11-07](../samstagspreis-2026-11-07/README.md)), rot der Donnerstag mit der
ÜNB-Residuallast, blau die Champion-Prognose mit dem Modellwind. Bis etwa 55 GW liegt der
Donnerstag genau auf der Kurve. Darüber knickt sie ab, und genau dort liegen 17 Stunden des
Donnerstags. Die blauen Punkte liegen dagegen links (zu viel Wind) und zu tief (zu flache
Antwort des Modells).

| Residuallast | Stunden 28.10.–02.12. | Median | P75 | Max | Stunden 03.12. | Median 03.12. |
|---|---:|---:|---:|---:|---:|---:|
| 45–50 GW | 97 | 281 | 315 | 396 | 1 | 260 |
| 50–55 GW | 81 | 313 | 334 | 424 | 1 | 290 |
| 55–60 GW | 36 | 352 | 391 | 560 | 7 | 600 |
| 60–65 GW | 14 | 467 | 491 | 644 | 5 | 779 |
| 65–70 GW | 0 | – | – | – | 5 | 903 |

EUR/MWh, aus [tabellen/preis_je_residuallast.csv](tabellen/preis_je_residuallast.csv).
Stunden mit mindestens 55 GW Residuallast (ÜNB-Prognose) gab es seit 2021 je Jahr 153 bis 565,
2026 waren es bisher 153. Die höchste Residuallast 2026 vor dem Donnerstag lag bei 64,5 GW
([tabellen/hohe_residuallast_jahre.csv](tabellen/hohe_residuallast_jahre.csv)). Dass solche
Stunden selten sind und dann mit sehr hohen Preisen zusammenfallen, lernt ein
Gradient-Boosting-Modell kaum. Es mittelt in seinen Blättern über die wenigen ähnlichen
Stunden und bleibt deshalb unter dem Gelernten.

## Trefferbilanz seit Start der Pages-Prognose

![Trefferbilanz D+2](grafiken/trefferbilanz_d2.png)

Seit dem 24.11. (erster Liefertag mit D+2-Ausgabe) lag die Champion-Prognose D+2 im Tagesmittel
um 36 EUR/MWh daneben (9 Tage, Bias +3). Der Modellwind traf bis auf den 29.11. (−7,4 GW) auf
±3 GW. Am 03.12. bricht der Wind von 24 GW (Mittwoch) auf 4,6 GW ein, und genau diesen
Absturz unterschätzt das GFS-basierte Windmodell. Die Ausgabe vom 02.12. erwartet für Freitag,
04.12., 397,7 EUR/MWh bei 6,3 GW Wind. Hält die Flaute an, wie Bloomberg meldet, ist auch das
eher zu tief ([tabellen/trefferbilanz_d2.csv](tabellen/trefferbilanz_d2.csv)).

## Nachbarländer

| Zone | 01.12. | 02.12. | 03.12. | Max 03.12. | Abstand zu DE |
|---|---:|---:|---:|---:|---:|
| DE-LU | 218 | 238 | 558 | 937 | 0 |
| DK1 / DK2 | 183 / 176 | 231 / 216 | 553 / 554 | 946 / 934 | −5 / −4 |
| NL | 202 | 230 | 532 | 901 | −26 |
| AT | 248 | 296 | 537 | 854 | −21 |
| CZ | 246 | 297 | 535 | 884 | −23 |
| PL | 248 | 263 | 535 | 892 | −23 |
| BE | 216 | 235 | 463 | 813 | −95 |
| FR | 230 | 251 | 368 | 771 | −190 |
| CH | 247 | 255 | 365 | 577 | −193 |
| IT-North | 245 | 263 | 328 | 442 | −230 |
| SE4 | 148 | 201 | 272 | 354 | −286 |
| NO2 | 191 | 218 | 238 | 274 | −320 |

Tagesmittel EUR/MWh aus [tabellen/nachbarpreise.csv](tabellen/nachbarpreise.csv). Der ganze
Block von Dänemark über die Niederlande bis Polen und Österreich hat dieselbe Knappheit, weil
die Flaute alle Windregionen der Nordsee und Ostsee trifft. Belgien lag 95 EUR/MWh darunter, die
günstigeren Zonen im Norden und Süden waren an ihren Grenzen ausgelastet (Abstände von 190 bis
320 EUR/MWh).

## Nachrichten

Von Hand übernommen am 02.12.2026, je Aussage mit Quelle; die Zahlen mit Quelle je Wert stehen in
[tabellen/nachrichten.csv](tabellen/nachrichten.csv) (Eingabe: [manuell/nachrichten.csv](manuell/nachrichten.csv)):

- Bloomberg (Eva Brendel, Eamon Akil Farhat) über Energy Connects, 02.12.2026,
  [„Europe Power Prices Surge to 2022 High as Wind Output Collapses“](https://www.energyconnects.com/news/gas-lng/2026/december/europe-power-prices-surge-to-2022-high-as-wind-output-collapses/):
  Day-Ahead Deutschland für Donnerstag „more than doubled to €558“, Großbritannien 327 GBP/MWh,
  jeweils höchster Wert seit der Krise 2022. Deutscher Wind soll in den nächsten Tagen „from more
  than 20 gigawatts to around 2 gigawatts“ fallen, in Großbritannien am Donnerstagnachmittag auf
  4,5 GW. Frost treibt die Nachfrage, Spitzenlast Donnerstag über 70 GW in Deutschland.
  TransnetBW gab am Dienstagabend die erste orange Warnung 2026 aus (Bitte um weniger Verbrauch
  19–22 Uhr), weil Erneuerbare im Südwesten unter 1 GW bei rund 9 GW Verbrauch lagen. Der
  deutsche Novembermittelpreis lag über dem der Energiekrise 2022.
- The Private Banker, 02.12.2026,
  [„UK and German Power Prices Hit Highest Since 2022 as Wind Output Collapses in a Cold Snap“](https://leprivatebanker.com/2026/12/02/uk-and-german-power-prices-hit-highest-since-2022-as-wind-output-collapses-in-a-cold-snap/):
  TTF Frontmonat am 01./02.12. bei rund 83 EUR/MWh, unter der Spitze von über 100 EUR/MWh Ende
  Oktober; der Gaspreis „was easing even as power surged“, liegt aber rund dreimal so hoch wie
  vor einem Jahr (rund 30 EUR/MWh).

Zu Kraftwerksausfällen in Deutschland oder zur französischen Kernkraft für den 03.12. fanden
sich keine Meldungen. Frankreich lag mit 368 EUR/MWh weit unter Deutschland, ein Engpass dort
war also nicht der Treiber.

## Daten und Methode

- **Prognose:** die täglich auf GitHub Pages veröffentlichte Champion-Prognose
  ([prognose/de_lu](https://the78mole.github.io/PredictionDB/prognose/de_lu/)). Die Ausgabe
  um 13 UTC enthält für den Folgetag bereits das Auktionsergebnis (P10 = P50 = P90). Die
  letzte echte Prognose für den 03.12. ist deshalb die Ausgabe vom 01.12. (D+2, GFS 01.12. 00Z).
  Wind, PV und Last nehmen wir zusätzlich aus der Ausgabe vom 02.12. (D+1), weil diese Reihen
  dort noch Prognosen sind.
- **Ist und ÜNB-Prognosen:** SMARD (Preis, Residuallast-, Last-, Wind-, PV-Prognose, Ist-Wind)
  und für den Liefertag die ÜNB-Day-Ahead-Prognose von Wind und Last über Energy-Charts
  (`/public_power_forecast`). Residuallast = Last − Wind − PV.
- **Preiskurve:** Stundenpreis je 5-GW-Klasse der ÜNB-Residuallastprognose seit 28.10.2026.
  Kontrafaktisch: Median je Klasse, linear interpoliert, einmal mit ÜNB-Wind, einmal mit
  Modellwind und -PV (Last jeweils ÜNB).
- **Nachbarn:** Day-Ahead-Preise je Gebotszone über Energy-Charts, Viertelstunden zu Stunden
  gemittelt.

## Grenzen

- Ist-Wind und Ist-Last des 03.12. lagen beim Lauf noch nicht vor. Wir vergleichen deshalb mit
  der ÜNB-Prognose, auf der auch die Auktion beruht. Die PV-Prognose der ÜNB für den 03.12.
  fehlte ebenfalls; ersatzweise steht dort die PV des Modells (Tagesmittel 1,9 GW, siehe
  [tabellen/lauf.json](tabellen/lauf.json)).
- Die Preiskurve ist eine einfache Median-Kurve, kein Modell. Über 62,5 GW (letzte Klasse mit
  mindestens 10 Stunden) bleibt sie konstant. Sie zeigt nur, wie viel schon die bekannte
  Residuallast erklärt hätte.
- Das Champion-Modell haben wir nicht neu mit dem ÜNB-Wind gerechnet. Der Anteil des Windfehlers
  (rund 50 EUR/MWh) stammt aus der Kurve, nicht aus dem Modell selbst.
- Handelsflüsse und Kraftwerksverfügbarkeit (REMIT) sind nicht ausgewertet. Die Aussage zu
  Engpässen stützt sich nur auf die Preisabstände.
- Gas- und CO2-Preise stehen nur aus den Nachrichten im Bericht, nicht als freie Tagesreihe.

## Was daraus folgen könnte

Nicht umgesetzt, zur Entscheidung:

- **Zweite Wetterquelle für D+1/D+2:** ICON-EU/ICON-D2 vom DWD (Open Data, Quellenvermerk) ist
  in [ARCHITEKTUR.md](../../ARCHITEKTUR.md) schon als bessere Quelle für die ersten Tage
  vorgesehen. GFS unterschätzte hier den Einbruch des Windes noch einen Tag vorher.
- **Knappheitsrand abbilden:** ein Merkmal für Residuallast über etwa 55 GW (z. B. stückweise
  linear) oder ein eigener Aufschlag für das obere Quantil, damit P90 bei solchen Lagen über
  500 EUR/MWh gehen kann.
- **Warnhinweis auf Pages:** wenn die Residuallast aus Modellwind oder GEFS-Streuung über 55 GW
  steigt, die Prognose als unsicher kennzeichnen.

## Quellen

- Bundesnetzagentur | SMARD.de, CC BY 4.0 (Preise, Last, Erzeugung, Prognosen; auch die
  Nachbarpreise über Energy-Charts laut `license_info`).
- Energy-Charts.info (Fraunhofer ISE), CC BY 4.0 (ÜNB-Day-Ahead-Prognose Wind und Last).
- PredictionDB, tägliche Champion-Prognose auf GitHub Pages, CC BY 4.0.
- Nachrichten: siehe Abschnitt „Nachrichten“, nur zitiert, keine Daten übernommen außer den
  dort genannten Einzelwerten.

## Nachvollziehen

```bash
# aus der Repo-Wurzel
uv run --no-project --with pandas --with matplotlib --with httpx --with pyyaml \
  python docs/analysen/prognosefehler-2026-12-03/auswertung.py --cache /tmp/prognosefehler
```

Laufprotokoll in [tabellen/lauf.json](tabellen/lauf.json).
