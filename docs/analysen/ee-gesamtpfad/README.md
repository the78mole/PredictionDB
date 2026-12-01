# Optimaler Ausbaupfad bis 2050 mit allen Flexibilitätsoptionen

Einmalige Auswertung vom 01.12.2026, Auftrag in [job.yaml](job.yaml). Frage: Wie sieht der
kostengünstigste Ausbaupfad bis 2045 bzw. 2050 aus, wenn alle Optionen aus den bisherigen
Analysen ([Speicher](../ee-vollversorgung-speicher/README.md),
[Rohstoffe](../ee-vollversorgung-rohstoffe/README.md), [Ausbaupfad](../ee-ausbaupfad/README.md))
zusammen genutzt werden: keine Gaskraftwerke, Batterien, Biomethan im Gasnetz, reversible
Biogasanlagen, Elektrolyse für die Wasserstoff-Eigenversorgung bei 50 % Import von Ammoniak
und Methanol, flexible Prozesswärme, E-Autos und Wärmepumpen?

## Ergebnis in Kürze

- **Der Zubau ist durch die Baugeschwindigkeit begrenzt, nicht durch die Kosten.** Im
  Kostenoptimum wird PV in jedem Stützjahr mit der Höchstrate von 30 GW je Jahr gebaut. Wind an
  Land erreicht die angenommene Flächengrenze von 200 GW und Wind auf See die 70 GW des
  WindSeeG im Jahr 2045. Wind und PV wachsen von 351 GW (2030) auf 962 GW (2045) und 1.112 GW
  (2050).
- **Der Kohle- und Gasbestand läuft bis 2040 aus, ohne dass Strom fehlt.** Die fossile
  Erzeugung sinkt von 172 TWh (2030) über 88 TWh (2035) auf 48 TWh (2040). Ab 2045 deckt das
  System die Last in jeder Stunde allein aus Wind, PV, Wasser, Biomasse, Batterien und
  Biomethan. Es gibt in keinem Stützjahr ungedeckte Last.
- **Die Flexibilität kommt zuerst aus Biomethan und Prozesswärme, die Batterie erst spät.** Bis
  2040 reichen 0,6 TWh Batterie. 2045 sind es 2,1 TWh, weil dann die 300 GWh Zubau je Jahr voll
  genutzt werden. Reversible Festoxidzellen werden so schnell gebaut, wie die angenommene
  Fertigung erlaubt, und erreichen 45 GW im Jahr 2050. Die BHKW wachsen von 9,6 auf 23,6 GW.
  Flexible Prozesswärme (50 GW) nimmt bis 2040 bis zu 125 TWh Überschuss auf.
- **Die Wasserstoff-Eigenversorgung kommt nicht rechtzeitig.** Elektrolyse lohnt sich erst ab
  2040 (9,7 GW). 2045 sind es 110 GW und 2050 179 GW. Damit werden 193 TWh (2045) und 278 TWh
  (2050) Wasserstoff im Inland erzeugt, das Ziel liegt bei 388 TWh. Es fehlt Strom, weil PV nicht
  schneller gebaut werden kann.
- **Die Jahreskosten steigen von 28 auf 104 Mrd. EUR.** Darin stecken Anlagen, Betrieb der
  fossilen Restanlagen und Biomethan. Der Anstieg kommt vor allem aus der Elektrifizierung von
  Wärme und Verkehr und aus der Wasserstoffproduktion für die Industrie, die heute als Import
  bezahlt wird.
- **Der Park von 2050 hält auch die Wetterjahre 2021 bis 2025 aus.** Mit allen fünf Jahren
  bleibt keine Last ungedeckt. Um das Wasserstoffziel von 388 TWh in jedem Jahr zu erreichen,
  braucht es zusätzlich 158 GW PV und 32 GW Batterieleistung, rund 6,8 Mrd. EUR je Jahr.

## Ausbaupfad

![Leistung je Stützjahr](grafiken/pfad_leistung.png)

Werte aus [pfad.csv](tabellen/pfad.csv), Leistung am Ende des Stützjahres.

| | 2030 | 2035 | 2040 | 2045 | 2050 |
|---|---:|---:|---:|---:|---:|
| Elektrifizierung (Anteil) | 25 % | 50 % | 75 % | 100 % | 100 % |
| Last (TWh) | 538 | 609 | 681 | 753 | 753 |
| PV (GW) | 242 | 392 | 542 | 692 | 842 |
| Wind an Land (GW) | 98 | 148 | 158 | 200 | 200 |
| Wind auf See (GW) | 11,7 | 20 | 45 | 70 | 70 |
| Wind und PV (GW) | 351 | 560 | 745 | 962 | 1.112 |
| Batterie (TWh) | 0 | 0,22 | 0,58 | 2,08 | 2,08 |
| Batterie (GW) | 0 | 30,5 | 66,9 | 85,4 | 94,7 |
| Reversible Festoxidzellen (GW) | 0 | 5 | 15 | 30 | 45 |
| BHKW am Gasnetz (GW) | 9,6 | 9,6 | 9,6 | 23,6 | 23,6 |
| Prozesswärme (GW) | 40,4 | 50 | 50 | 50 | 50 |
| Elektrolyse (GW) | 0 | 0 | 9,7 | 110 | 179 |
| Wasserstoffspeicher (TWh) | 0 | 0 | 6,0 | 66,8 | 92,0 |
| Wasserstoff Ziel (TWh) | 30 | 100 | 220 | 388 | 388 |
| Wasserstoff im Inland (TWh) | 0 | 0 | 35,6 | 193 | 278 |
| Fossile Erzeugung (TWh) | 172 | 88 | 48 | 0 | 0 |
| Fossile Höchstleistung (GW) | 70,7 | 73,6 | 59,0 | 0 | 0 |
| Abregelung (TWh) | 1,3 | 4,3 | 2,1 | 0 | 0 |
| Ungedeckte Last (TWh) | 0 | 0 | 0 | 0 | 0 |
| Jahreskosten (Mrd. EUR) | 28,0 | 35,8 | 49,1 | 88,8 | 103,8 |
| davon Anlagen | 10,2 | 28,9 | 48,2 | 87,1 | 102,0 |
| davon Betrieb abzüglich Erlöse | 16,0 | 5,1 | −0,8 | 0 | 0 |
| davon Biomethan | 1,8 | 1,8 | 1,8 | 1,8 | 1,8 |

Zubau je Jahr im Zeitraum bis zum Stützjahr (ebenfalls in [pfad.csv](tabellen/pfad.csv)):

| | bis 2030 | bis 2035 | bis 2040 | bis 2045 | bis 2050 | Grenze |
|---|---:|---:|---:|---:|---:|---:|
| PV (GW/a) | 30 | 30 | 30 | 30 | 30 | 30 |
| Wind an Land (GW/a) | 6,3 | 10 | 2,0 | 8,4 | 0 | 10 |
| Wind auf See (GW/a) | 0 | 1,7 | 5 | 5 | 0 | 5 |
| Batterie (GWh/a) | 0 | 43 | 72 | 300 | 0 | 300 |
| Elektrolyse (GW/a) | 0 | 0 | 1,9 | 20 | 13,8 | 20 |
| Reversible Festoxidzellen (GW/a) | 0 | 1 | 2 | 3 | 3 | 0,25 bis 3 |

Die PV-Rate ist in jedem Zeitraum ausgeschöpft. Das heißt, ein schnellerer PV-Ausbau würde
die Gesamtkosten senken und den Wasserstoff früher liefern. Wind an Land bleibt zwischen 2035
und 2040 fast stehen, weil die Fläche (200 GW) knapp ist und Offshore in diesem Zeitraum die
billigere Winterenergie liefert. 2040 bis 2045 wird beides an seine Grenze gebaut.

## Energiebilanz

![Energie je Stützjahr](grafiken/pfad_energie.png)

Werte aus [energiebilanz.csv](tabellen/energiebilanz.csv), in TWh je Jahr.

| | 2030 | 2035 | 2040 | 2045 | 2050 |
|---|---:|---:|---:|---:|---:|
| Wind | 188 | 291 | 376 | 512 | 512 |
| PV | 169 | 274 | 379 | 484 | 589 |
| Wasser und übrige Biomasse | 26,6 | 26,6 | 26,6 | 26,6 | 26,6 |
| BHKW (Biomethan) | 26,3 | 13,1 | 0 | 10,1 | 1,2 |
| Reversible Zellen, Strom | 0 | 25,6 | 51,7 | 40,7 | 46,8 |
| Fossil | 172 | 88 | 48 | 0 | 0 |
| Batterie entladen | 0 | 36,1 | 83,7 | 80,8 | 78,1 |
| Last ohne E-Autos | 509 | 553 | 596 | 640 | 640 |
| E-Autos | 28,2 | 56,5 | 84,8 | 113 | 113 |
| Batterie laden | 0 | 41,9 | 97,4 | 94,0 | 90,8 |
| Elektrolyse | 0 | 0 | 52,3 | 283 | 409 |
| Strom zu Methan | 0 | 2,3 | 6,4 | 23,6 | 0,6 |
| Prozesswärme | 43,3 | 96,6 | 125 | 0,1 | 0 |
| Abregelung | 1,3 | 4,3 | 2,1 | 0 | 0 |

Das Biomethan wird ab 2035 fast nur noch in den reversiblen Zellen verstromt, weil sie mit
74 % fast doppelt so viel Strom aus dem Gas holen wie ein BHKW mit 40 %. Die BHKW bleiben als
Reserve für die dunkelsten Stunden. Die Prozesswärme nimmt bis 2040 den Überschuss auf und
verschwindet danach, weil der Strom ab 2045 für Wasserstoff mehr wert ist (Wert 1.000 EUR/MWh
bis zum Ziel gegen 60 EUR/MWh für Wärme).

## Prüfung des Parks 2050

Der Park von 2050 wurde gegen alle Wetterjahre 2021 bis 2025 gerechnet, mit den Kosten von 2050
und dem Park als Untergrenze. Werte aus [pruefung_2050.csv](tabellen/pruefung_2050.csv).

| | Pfad 2050 | mit allen Wetterjahren | Nachrüstung |
|---|---:|---:|---:|
| PV (GW) | 842 | 1.000 | +158 |
| Wind an Land (GW) | 200 | 200 | 0 |
| Wind auf See (GW) | 70 | 70 | 0 |
| Batterie (GWh) | 2.077 | 2.074 | 0 |
| Batterie (GW) | 94,7 | 126,5 | +31,8 |
| Elektrolyse (GW) | 178,5 | 178,4 | 0 |
| Reversible Festoxidzellen (GW) | 45 | 45 | 0 |
| Ungedeckte Last (TWh je Jahr) | | 0 | |
| Wasserstoff im Inland (TWh je Jahr) | 278 | 388 | |
| Kosten der Nachrüstung (Mrd. EUR je Jahr) | | | 6,8 |

Die Versorgungssicherheit hält auch in den schlechteren Jahren.
Die Nachrüstung kommt vom Wasserstoff: Ohne Zubaugrenze baut das Modell PV bis zur
Flächengrenze von 1.000 GW und erreicht dann die 388 TWh. Der Batteriespeicher bleibt gleich
groß, er bekommt nur mehr Leistung, um die Mittagsspitzen der zusätzlichen PV in die Nacht zu
schieben.

## Daten und Methode

- **Ein gemeinsames lineares Programm über alle Stützjahre** (2030, 2035, 2040, 2045, 2050) mit
  vollständiger Voraussicht. Jedes Stützjahr ist ein stündliches Modell nach
  [../ee-ausbaupfad/modell.py](../ee-ausbaupfad/modell.py) mit 8.760 Stunden. Die Blöcke sind
  über die Leistung gekoppelt: Leistung im Stützjahr = Bestand Ende 2026 + Summe des Zubaus
  seit 2027. Rückbau gibt es nicht. Insgesamt 700.915 Variablen und 615.080 Zeilen, gelöst mit
  HiGHS (Innere-Punkte-Verfahren) in rund 50 Minuten ([lauf.json](tabellen/lauf.json)).
- **Kosten**: Zubau wird mit den Investitionskosten seines Stützjahres bewertet (Fortschreibung
  in [job.yaml](job.yaml)) und ab dann in jedem späteren Stützjahr mit der Annuität bezahlt.
  Der Betrieb zählt je Stützjahr für die Zahl der Jahre bis zum nächsten (4 bzw. 5). Alles wird
  mit 3 % real auf 2026 abgezinst. Der Bestand Ende 2026 (121,7 GW PV, 72,5 GW Wind an Land,
  11,7 GW auf See, 9,6 GW BHKW) kostet nichts mehr.
- **Zubaugrenzen** je Jahr: PV 30 GW, Wind an Land 10 GW, Wind auf See 5 GW, Batterie 300 GWh,
  Elektrolyse 20 GW, reversible Zellen 0,25 GW bis 2030 und 3 GW ab 2045 (Fertigung).
- **Flächengrenzen** wie in [../ee-ausbaupfad](../ee-ausbaupfad/README.md): PV 1.000 GW, Wind
  an Land 200 GW, auf See 70 GW.
- **Fossiler Bestand** nur bis 2040, als ein Block mit Grenzkosten 108, 124 und 140 EUR/MWh
  und 100, 80 und 60 GW. Kein Neubau, keine Gaskraftwerke, keine Rückverstromung von
  Wasserstoff.
- **Biomethan**: 73 % des Biomassestroms kommen aus Biogas. Das Gas fließt gleichmäßig ins
  Gasnetz (7,5 GW Gas) und wird dort ohne Grenze gespeichert. Verstromt wird es in BHKW (40 %)
  oder in reversiblen Festoxidzellen (74 %). Die Zellen können umgekehrt aus Strom Methan
  machen (60 %), begrenzt durch das CO2 aus dem Biogas.
- **Elektrifizierung** nach Anteil des Stützjahres: Wärmepumpen (bis 174 TWh, Monatsprofil nach
  Gradtagen) und E-Autos (bis 113 TWh, Tagesenergie fest, innerhalb des Tages frei, höchstens
  100 GW).
- **Wasserstoff**: Elektrolyse mit Kavernenspeicher. Wasserstoff bis zum Ziel des Stützjahres
  zählt mit 120 EUR/MWh (bis 2040) bzw. 1.000 EUR/MWh (ab 2045). Der hohe Wert ab 2045 ist kein
  Preis, sondern sagt dem Modell, dass die Inlandsversorgung Vorrang hat. Bis 2040 läge die
  Elektrolyse sonst mit fossilem Strom im Geld.
- **Prozesswärme** bis 50 GW, Wert 60 EUR/MWh.
- **Fehlmengen**: Ungedeckte Last kostet 10.000 EUR/MWh und wird ausgewiesen. Sie ist in
  keinem Stützjahr aufgetreten.
- **Wetter**: Energy-Charts 2025 (stündlich) für jedes Stützjahr, die Profile von Wind und PV
  werden auf die Leistung skaliert. Der Park von 2050 wird danach gegen 2021 bis 2025 geprüft
  (rund 30 Minuten).

## Grenzen

- **Ein Wetterjahr je Stützjahr.** Der Pfad ist auf 2025 ausgelegt. Die Prüfung zeigt, dass der
  Park 2050 auch 2021 bis 2025 hält, für die Zwischenjahre wurde das nicht geprüft.
- **Die Zubaugrenzen sind Annahmen und bestimmen das Ergebnis.** PV ist in jedem Zeitraum an
  der Grenze. Mit einer höheren Rate ändern sich Pfad, Kosten und das Jahr, in dem das
  Wasserstoffziel erreicht wird.
- **Kupferplatte**: kein Stromnetz, keine Engpässe zwischen Nord und Süd, keine Nachbarländer.
  Netzausbau, Redispatch und Austausch mit dem Ausland fehlen in den Kosten.
- **Vollständige Voraussicht**: Das Modell kennt Kosten und Wetter aller Stützjahre im Voraus.
- **Bestand ohne Ersatz**: Alte Anlagen laufen bis 2050 weiter und kosten nichts. Repowering
  und Ersatz am Ende der Lebensdauer sind nicht gerechnet, die Kosten nach 2045 sind dadurch zu
  niedrig.
- **Reversible Festoxidzellen** beruhen auf Herstellerangaben (Wirkungsgrad, Fertigung). Die
  Kosten je kW sind eine eigene Annahme. In [../ee-ausbaupfad](../ee-ausbaupfad/README.md)
  verschiebt die Spanne 1.500 bis 4.000 EUR/kW die Stromkosten um fast 30 EUR/MWh.
- **Fossiler Bestand** als ein Block mit einem Preis je Stützjahr, ohne Mindestlast,
  Anfahrkosten oder Wärmeauskopplung.
- **Wasserstoffbedarf** und Elektrifizierungsanteile sind gesetzte Werte, keine Prognose.

## Quellen

- **Energy-Charts** (Fraunhofer ISE), öffentliche Nettostromerzeugung, Last und installierte
  Leistung, [energy-charts.info](https://www.energy-charts.info), CC BY 4.0.
- **Fraunhofer ISE**, [Stromgestehungskosten Erneuerbare Energien, Juli
  2024](https://www.ise.fraunhofer.de/de/veroeffentlichungen/studien/studie-stromgestehungskosten-erneuerbare-energien.html):
  Investitionskosten 2024 und Ausblick 2045 (PV-Freifläche bestenfalls unter 460 EUR/kW),
  Lebensdauer, Kapitalkosten, Betriebskosten. Wiedergabe mit Quellenangabe. Die Fortschreibung
  auf die Stützjahre ist eigen.
- **EEG 2023 § 4 und WindSeeG § 1**, [gesetze-im-internet.de](https://www.gesetze-im-internet.de)
  (amtliches Werk, gemeinfrei): Ausbauziele, 70 GW auf See bis 2045.
- **IEA**, [Global Hydrogen Review 2025](https://www.iea.org/reports/global-hydrogen-review-2025),
  CC BY 4.0: Kosten der Elektrolyse.
- **Reverion**: [CORDIS-Projekt 190141008](https://cordis.europa.eu/project/id/190141008),
  [ESG Today zur Finanzierung
  2025](https://www.esgtoday.com/reverion-raises-175-million-to-scale-production-of-carbon-negative-capable-power-plants/)
  (74,2 %, Fabrik 250 MW je Jahr). Herstellerangaben, nicht unabhängig geprüft.
- Biomethan, BHKW, Batterie, Wasserstoffspeicher und Wasserstoffbedarf: Quellen je Wert in
  [../ee-ausbaupfad/README.md](../ee-ausbaupfad/README.md#quellen) (DVGW-EBI, FAU, DBFZ, EWI,
  GTAI, Fraunhofer ISI, AG Energiebilanzen).

## Nachvollziehen

Die Zeitreihen kommen aus demselben Cache wie
[../ee-vollversorgung-speicher](../ee-vollversorgung-speicher/README.md) (dort `abruf.py`).
Aus dem Wurzelverzeichnis des Repositories:

```bash
uv run --no-project --with pandas --with numpy --with scipy --with highspy \
    --with matplotlib --with pyyaml \
    python docs/analysen/ee-gesamtpfad/auswertung.py --cache /tmp/eev
```

Der Lauf braucht rund 80 Minuten (Pfad rund 50 Minuten,
Prüfung 2050 rund 30 Minuten). Mit `--ohne-pruefung` entfällt die Prüfung.
