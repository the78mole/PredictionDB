# Donnerstag, 03.12.2026: Warum die Champion-Prognose um 260 EUR/MWh zu tief lag

Einmalige Auswertung vom 02.12.2026, Auftrag in [job.yaml](job.yaml). Frage: Warum lagen wir
für morgen (Donnerstag, 03.12.2026) so sehr daneben, und gibt es Nachrichten, die das erklären?
Am 04.12.2026 um die Ist-Werte des Liefertags ergänzt (Abschnitt [Nachtrag](#nachtrag-ist-werte)).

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
   02.12. lag mit 7,9 GW noch deutlich darüber. Damit sah das Modell im Mittel 6 GW weniger
   Residuallast (51,4 statt 57,3 GW). Mit dem ÜNB-Wind hätte schon die einfache Preiskurve der
   letzten fünf Wochen **386** statt **325 EUR/MWh** ergeben. Der Windfehler kostet also rund
   60 EUR/MWh. Tatsächlich wehten dann sogar nur **3,6 GW**, nachmittags 1,2 GW.
2. **Die Residuallast lag am Rand dessen, was das Modell je gesehen hat, und dort wird der Preis
   sehr steil.** Am Donnerstag liegen 17 Stunden über 55 GW und fünf über 65 GW, mit bis zu
   68,5 GW. Das ist mehr als jede Stunde in 2026 bisher (64,5 GW) und so viel wie in den
   Spitzen 2021 und 2022. Seit dem 28.10. gab es nur 14 Stunden über 60 GW und keine über
   65 GW. Oberhalb von etwa 58 GW springt der Preis von 350 auf 600 bis 940 EUR/MWh. Ein auf
   Bäumen und Quantilen aufgebautes Modell kann über das Gelernte nicht hinausgehen: unser P90
   reicht am Donnerstag nirgends über 475 EUR/MWh. Dieser Knick erklärt die übrigen rund
   170 EUR/MWh.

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
| Preiskurve seit 28.10. mit ÜNB-Wind | 386,3 EUR/MWh |
| Wind Ist / ÜNB-Prognose / Modell D+2 / Modell D+1 | 3,6 / 4,6 / 10,1 / 7,9 GW |
| Residuallast ÜNB-Prognose (Mittel / Maximum) | 57,3 / 68,5 GW |
| Residuallast Ist (Mittel / Maximum) | 60,7 / 71,5 GW |

Werte in [tabellen/zusammenfassung.csv](tabellen/zusammenfassung.csv),
[tabellen/kontrafaktisch.csv](tabellen/kontrafaktisch.csv) und
[tabellen/eingaenge.csv](tabellen/eingaenge.csv).

**Nachtrag mit Ist-Werten (04.12.):** Der Tag kam noch knapper als von den ÜNB erwartet. Wind
3,6 statt 4,6 GW, Ist-Residuallast 60,7 GW im Mittel und bis 71,5 GW. Gedeckt wurde das vor allem
mit Erdgas (18,3 GW, +2,6 GW gegenüber Mittwoch, Spitze 20,0 GW) und mit Importen: Deutschland
drehte von 0,75 GW Export am Mittwoch auf **9,2 GW Import** (Spitze 12,9 GW), davon 4,2 GW mehr aus
Frankreich, 1,8 GW mehr aus der Schweiz und 1,3 GW mehr aus den Niederlanden. Details im
Abschnitt [Nachtrag: Ist-Werte](#nachtrag-ist-werte).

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
letzten 30 Tagen im Mittel 2,3 GW über der ÜNB-Lastprognose, beides passt also zusammen.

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
| 55–60 GW | 36 | 352 | 391 | 560 | 4 | 372 |
| 60–65 GW | 14 | 467 | 491 | 644 | 8 | 685 |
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

## Nachtrag: Ist-Werte

![Wind und Deckung der Last am 03.12. (Ist)](grafiken/ist_wind_deckung.png)

| Tagesmittel 03.12. | Ist | ÜNB-Prognose | Modell D+2 | Modell D+1 | MAE ÜNB | MAE Modell D+2 |
|---|---:|---:|---:|---:|---:|---:|
| Wind gesamt | 3,63 | 4,57 | 10,11 | 7,91 | 0,94 | 6,48 |
| Wind 13–17 Uhr | 1,16 | 1,77 | 6,66 | 5,01 | 0,62 | 5,50 |
| PV | 1,34 | 1,46 | 1,90 | 1,73 | 0,11 | 0,55 |
| Last | 65,66 | 63,36 | 64,92 | 65,10 | 2,30 | 0,93 |
| Residuallast | 60,68 | 57,33 | 52,91 | 55,46 | 3,35 | 7,77 |

GW, MAE je Stunde, aus [tabellen/ist_vergleich.csv](tabellen/ist_vergleich.csv). Die
Residuallast des Modells ist hier Modell-Last − Modell-Wind − Modell-PV.

- **Wind:** Die ÜNB lagen mit 4,6 GW schon zu hoch, unser Modell mit 10,1 GW (D+2) bzw. 7,9 GW
  (D+1) weit darüber. Der stündliche Fehler des Modells (6,5 GW) ist rund siebenmal so groß wie
  der der ÜNB. Am Nachmittag, als der Preis bei 900 EUR/MWh lag, wehten nur 1,2 GW.
- **Last:** Das Lastmodell traf mit 64,9 GW (D+2) die Ist-Last von 65,7 GW besser als die
  ÜNB-Prognose (63,4 GW; deren Abstand zur Ist-Last liegt im Mittel bei rund 2,3 GW, siehe oben).
  Die Last war also kein Grund für den Fehler.
- **Deckung:** Gegenüber Mittwoch fehlten 18,7 GW Wind. Gedeckt wurde das mit Importen
  (+9,9 GW), Erdgas (+2,6 GW), Pumpspeicher (+1,5 GW), Braun- und Steinkohle (+1,4 GW) und etwas
  Öl und Speicherwasser ([tabellen/deckung.csv](tabellen/deckung.csv)). Kohle lief schon am
  Mittwoch fast voll (Braunkohle 11,3, Steinkohle 6,1 GW), die zusätzliche Nachfrage ging also
  an Gas und Ausland. Die größten Importzuwächse kamen aus Frankreich (+4,2 GW, von Export auf
  2,2 GW Import), der Schweiz (+1,8 GW) und den Niederlanden (+1,3 GW), passend zu den niedrigeren
  Preisen in FR und CH.

| Handelssaldo (+ = Import) | Mi 02.12. | Do 03.12. | Δ |
|---|---:|---:|---:|
| Frankreich | −1,99 | 2,22 | +4,22 |
| Schweiz | 0,06 | 1,86 | +1,79 |
| Niederlande | 2,54 | 3,89 | +1,35 |
| Norwegen | 0,68 | 1,32 | +0,65 |
| Österreich | −2,20 | −1,56 | +0,64 |
| Belgien | 0,26 | 0,86 | +0,59 |
| Tschechien | −1,32 | −0,78 | +0,54 |
| Polen | −0,97 | −0,64 | +0,33 |
| Dänemark | 2,67 | 2,52 | −0,15 |
| **Summe** | **−0,75** | **9,18** | **+9,93** |

GW, Tagesmittel aus [tabellen/deckung.csv](tabellen/deckung.csv) (ohne Luxemburg und Schweden,
Änderung dort unter 0,1 GW).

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
- **Ist und ÜNB-Prognosen:** SMARD (Preis, Residuallast-, Last-, Wind-, PV-Prognose; Ist-Wind,
  -PV, -Last und -Residuallast)
  und für den Liefertag die ÜNB-Day-Ahead-Prognose von Wind und Last über Energy-Charts
  (`/public_power_forecast`). Residuallast = Last − Wind − PV.
- **Preiskurve:** Stundenpreis je 5-GW-Klasse der ÜNB-Residuallastprognose seit 28.10.2026.
  Kontrafaktisch: Median je Klasse, linear interpoliert, einmal mit ÜNB-Wind, einmal mit
  Modellwind und -PV (Last jeweils ÜNB).
- **Nachbarn:** Day-Ahead-Preise je Gebotszone über Energy-Charts, Viertelstunden zu Stunden
  gemittelt.
- **Nachtrag Ist-Werte:** Ist-Wind, -PV, -Last und -Residuallast (SMARD) gegen ÜNB-Prognose und
  Modell D+2/D+1; Ist-Erzeugung je Energieträger (`/public_power`) und Handelssaldo je Land
  (`/cbet`) von Energy-Charts, Tagesmittel Donnerstag gegen Mittwoch. Der Lauf bricht ab, wenn
  eine Stunde des Liefertags fehlt.

## Grenzen

- Preiskurve und kontrafaktische Rechnung nutzen bewusst die ÜNB-Prognose, weil die Auktion am
  Vortag auf Prognosen beruht. Die Ist-Werte stehen nur im Nachtrag.
- Die Erzeugung von Energy-Charts (`/public_power`) ist die öffentliche Nettoerzeugung. Industrie-
  und Eigenerzeugung fehlen, deshalb bleibt in der Grafik eine Lücke von rund 5 GW zur Last.
- Die Preiskurve ist eine einfache Median-Kurve, kein Modell. Über 62,5 GW (letzte Klasse mit
  mindestens 10 Stunden) bleibt sie konstant. Sie zeigt nur, wie viel schon die bekannte
  Residuallast erklärt hätte.
- Das Champion-Modell haben wir nicht neu mit dem ÜNB-Wind gerechnet. Der Anteil des Windfehlers
  (rund 60 EUR/MWh) stammt aus der Kurve, nicht aus dem Modell selbst.
- Kraftwerksverfügbarkeit (REMIT) ist nicht ausgewertet. Die Aussage zu Engpässen stützt sich
  auf Preisabstände und Handelssalden, nicht auf die Kuppelkapazitäten.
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
- Energy-Charts.info (Fraunhofer ISE), CC BY 4.0 (ÜNB-Day-Ahead-Prognose Wind und Last,
  Ist-Erzeugung je Energieträger, Handelssaldo je Land).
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
