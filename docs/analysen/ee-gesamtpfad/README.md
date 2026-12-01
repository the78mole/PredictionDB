# Optimaler Ausbaupfad bis 2050 mit allen Flexibilitätsoptionen

Einmalige Auswertung vom 01.12.2026, Auftrag in [job.yaml](job.yaml). Frage: Wie sieht der
kostengünstigste Ausbaupfad bis 2045 bzw. 2050 aus, wenn alle Optionen aus den bisherigen
Analysen ([Speicher](../ee-vollversorgung-speicher/README.md),
[Rohstoffe](../ee-vollversorgung-rohstoffe/README.md), [Ausbaupfad](../ee-ausbaupfad/README.md))
zusammen genutzt werden: keine Gaskraftwerke, Batterien, Biomethan im Gasnetz, reversible
Biogasanlagen, Elektrolyse für die Wasserstoff-Eigenversorgung bei 50 % Import von Ammoniak
und Methanol, flexible Prozesswärme, E-Autos und Wärmepumpen?

Nachtrag vom selben Tag auf Rückfrage: Die Kosten werden Jahr für Jahr einer fossilen Referenz
gegenübergestellt, mit den Importpreisen für grünes Ammoniak und Methanol (Abschnitt
[Kosten Jahr für Jahr](#kosten-jahr-für-jahr-gegen-fossile-referenz-und-import)).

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
- **Die Jahreskosten des Modells steigen von 28 auf 104 Mrd. EUR.** Das sind die Annuitäten
  der ab 2027 gebauten Anlagen, der Brennstoff der fossilen Restanlagen und das Biomethan. Der
  Anstieg kommt aus der Elektrifizierung von Wärme und Verkehr und aus der
  Wasserstoffproduktion für die Industrie. Dafür entfallen Erdgas, Benzin, Diesel und grauer
  Wasserstoff.
- **Mit CO2-Preis ist der Pfad in jedem Jahr günstiger als die fossile Referenz.** Bei
  Brennstoffpreisen von 2025 und 120 bis 200 EUR je Tonne CO2 kostet der Pfad 2027 bis 2050
  zusammen 1.944 Mrd. EUR (mit grünem Import für den Rest des Wasserstoffs zu 120 EUR/MWh),
  die fossile Referenz 2.718 Mrd. EUR. 2050 sind es 138 gegen 180 Mrd. EUR im Jahr. Ohne
  CO2-Preis und mit den billigen Preisen von 2025 ist der fossile Weg billiger (1.460 Mrd.
  EUR). Mit den Preisen von 2026 ohne CO2-Preis liegen beide 2050 gleichauf (138 gegen 137
  Mrd. EUR), mit denen von 2022 kostet der Pfad 2050 fast die Hälfte weniger.
- **Ein Teil des Wasserstoffs ist als Import günstiger.** Die ersten 210 TWh Wasserstoff aus
  heimischem Überschuss kosten rund 90 EUR/MWh, die nächsten 123 TWh bis zum Ziel von 388 TWh
  rund 162 EUR/MWh. Grünes Ammoniak und Methanol kosten frei Grenze nach Studien für 2030 etwa
  80 bis 180 EUR je MWh Wasserstoff. Mehr Import von Ammoniak und Methanol als 50 % lohnt sich,
  sobald der Import unter rund 160 EUR/MWh liegt.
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

## Kosten Jahr für Jahr gegen fossile Referenz und Import

Nachtrag auf Rückfrage, gerechnet von [kosten.py](kosten.py) aus den Tabellen des Pfads, ohne
neues LP. Werte aus [kosten_jahr.csv](tabellen/kosten_jahr.csv) (jedes Jahr, jedes Szenario),
[kosten_summe.csv](tabellen/kosten_summe.csv) und
[wasserstoff_preise.csv](tabellen/wasserstoff_preise.csv).

**Was verglichen wird.** Beide Seiten liefern dieselben Energiedienstleistungen: Strom für die
heutige Last (466 TWh), Wärme und Pkw-Verkehr im Umfang des Elektrifizierungsanteils des Jahres
und Wasserstoff-Äquivalent für Ammoniak, Methanol, Stahl, Kraftstoffe und Chemie (565 TWh im
Endausbau, Hochlauf wie das Wasserstoffziel des Pfads).

- **EE-Pfad**: Annuitäten der ab 2027 gebauten Anlagen, Biomethan, Brennstoff der fossilen
  Restkraftwerke bis 2040 (mit den Preisen des Szenarios neu bewertet), abzüglich des Erdgases,
  das die Prozesswärme ersetzt. Das Wasserstoff-Äquivalent, das nicht im Inland entsteht (2050:
  565 − 278 = 287 TWh), wird als grünes Ammoniak oder Methanol importiert.
- **Fossile Referenz**: kein Zubau nach 2026. Der Bestand an Wind, PV, Wasser und Biogas
  erzeugt 286 TWh, die restlichen 180 TWh Strom kommen aus Gaskraftwerken (50 %). Wärme mit
  Erdgas im Kessel (522 TWh Brennstoff im Endausbau), Pkw mit Benzin und Diesel (389 TWh,
  0,69 kWh je km), Wasserstoff grau aus Erdgas (Dampfreformer 76 % plus 10 EUR/MWh Kapital).

Preise real und über die Jahre konstant:

| Szenario | Erdgas (EUR/MWh) | Benzin/Diesel ohne Steuern (EUR/MWh) | grauer Wasserstoff ohne / mit 200 EUR/t CO2 (EUR/MWh) |
|---|---:|---:|---:|
| Preise 2025 | 36,1 | 75,7 | 58 / 111 |
| Preise 2026 (Januar bis Oktober bzw. November) | 53,3 | 114,0 | 80 / 133 |
| Preise 2022 (Gaskrise) | 130,7 | 119,3 | 182 / 235 |

CO2-Preis: ohne, oder 120 EUR/t bis 2030, 160 EUR/t 2035 und 200 EUR/t ab 2040 (wie
[../ee-ausbaupfad](../ee-ausbaupfad/README.md)), dazwischen linear.

![Kosten je Jahr](grafiken/kosten_jahr.png)

![Aufteilung der Kosten](grafiken/kosten_jahr_aufteilung.png)

Summe 2027 bis 2050 und Barwert (3 % real auf 2026), Import zu 120 EUR/MWh, in Mrd. EUR:

| Preise | CO2-Preis | Pfad Summe | fossil Summe | Pfad Barwert | fossil Barwert | Pfad 2050 | fossil 2050 | Pfad günstiger (Jahre von 24) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2025 | ohne | 1.894 | 1.460 | 1.191 | 939 | 138 | 94 | 0 |
| 2025 | mit | 1.944 | 2.718 | 1.236 | 1.732 | 138 | 180 | 24 |
| 2026 | ohne | 1.928 | 2.135 | 1.222 | 1.374 | 138 | 137 | 22 |
| 2026 | mit | 1.978 | 3.394 | 1.267 | 2.167 | 138 | 223 | 24 |
| 2022 | ohne | 2.082 | 4.174 | 1.362 | 2.697 | 138 | 265 | 24 |
| 2022 | mit | 2.132 | 5.433 | 1.407 | 3.490 | 138 | 351 | 24 |

Mit Import zu 80 EUR/MWh sinken die Kosten des Pfads 2050 auf 127 Mrd. EUR, mit 180 EUR/MWh
steigen sie auf 155 Mrd. EUR. Bei Preisen von 2025 ohne CO2-Preis ist der Pfad mit Import zu
80 EUR/MWh in 9 Jahren günstiger, sonst in keinem.

**Was das heißt.** Der Pfad ist vor allem eine Absicherung gegen Brennstoffpreise. Seine Kosten
hängen fast nur an Anlagen und Importpreisen und sind ab 2045 in allen drei Preisszenarien
gleich. Die
fossile Referenz schwankt dagegen 2050 zwischen 94 und 351 Mrd. EUR im Jahr. Schon die Preise
von 2026 machen den Pfad ohne jeden CO2-Preis in 22 von 24 Jahren billiger.

**Inland oder Import.** Grenzkosten des Wasserstoffs aus dem Inland aus den Stufen in
[../ee-ausbaupfad](../ee-ausbaupfad/README.md) (fünf Wetterjahre, voll elektrifiziert):

| Option | EUR je MWh H2 | EUR je kg H2 |
|---|---:|---:|
| Inland, 55 bis 265 TWh | 90 | 3,00 |
| Inland, 265 bis 388 TWh | 162 | 5,40 |
| grau, Preise 2025, ohne / mit 200 EUR/t CO2 | 58 / 111 | 1,93 / 3,70 |
| grau, Preise 2026, ohne / mit 200 EUR/t CO2 | 80 / 133 | 2,67 / 4,43 |
| Import grün, günstig / mittel / teuer | 80 / 120 / 180 | 2,67 / 4,00 / 6,00 |

![Wasserstoffpreise](grafiken/wasserstoff_preise.png)

Die Importpreise sind eine Spanne aus Studien für 2030, umgerechnet auf die MWh Wasserstoff, die
im Produkt steckt (5,93 MWh je t Ammoniak, 6,29 MWh je t Methanol):

- Ammoniak aus Australien frei deutschem Hafen 567 EUR/t, also rund 96 EUR/MWh (Runge u. a.).
- Ammoniak frei europäischer Grenze 50 bis 204 EUR je MWh Ammoniak aus 30 Studien, also rund
  44 bis 178 EUR je MWh Wasserstoff (Genge u. a.).
- E-Methanol aus Chile 592 bis 921 EUR/t, aus Marokko 631 bis 1.161 EUR/t, also rund 94 bis
  185 EUR je MWh Wasserstoff (Galimova u. a.).

Damit ist der erste Teil des heimischen Wasserstoffs aus Überschussstrom (90 EUR/MWh)
konkurrenzfähig. Der letzte Teil bis zum Ziel (162 EUR/MWh) ist teurer als ein mittlerer Import.
Würden diese 123 TWh als Ammoniak oder Methanol zu 120 EUR/MWh eingeführt statt im Inland
erzeugt, sparte das rund 5 Mrd. EUR im Jahr (123 TWh × 42 EUR/MWh) und etwa die PV, die in der
Prüfung 2050 für das volle Ziel nachgerüstet werden müsste.

**Dünger.** Für Dünger spricht noch mehr für die Herstellung am Ort des billigen Wasserstoffs.
Ammoniak lässt sich gut verschiffen, und Harnstoff braucht zusätzlich CO2 (rund 0,73 t je t
Harnstoff), das in Deutschland knapp ist: Das Biogas liefert nach
[../ee-ausbaupfad](../ee-ausbaupfad/README.md) nur 10,6 Mt im Jahr, schon für Kerosin und
Methanol reicht das nicht. Standorte mit Wasserstoff und biogenem CO2, etwa aus Bioethanol,
können Harnstoff direkt herstellen. Der Ammoniak für Dünger ist mit 14 TWh Wasserstoff aber nur
ein kleiner Teil des Bedarfs. Für die Kosten des Pfads zählen vor allem Kerosin (175 TWh) und
die Chemie.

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
- **Kostenvergleich**: Beide Seiten ohne Netze, Heizungen, Fahrzeuge, Ladesäulen und Tankstellen.
  Die fossile Referenz enthält keine Kapitalkosten für Gaskraftwerke, Kessel, Raffinerien und
  Dampfreformer und keinen Ersatz alter Kraftwerke; sie ist eine Untergrenze. Strom aus Kohle
  ist als Gas gerechnet. Die Kraftstoffpreise sind Verbraucherpreise ohne Steuern und enthalten
  Handel und Vertrieb, Erdgas ist zum Großhandelspreis bewertet. Zwischen den Stützjahren sind
  Mengen und Kosten linear verbunden. Kerosin ist als grauer Wasserstoff bewertet, nicht als
  fossiles Kerosin.
- **Importpreise** stammen aus Studien für 2030 und sind keine Marktpreise. Ein Markt für grünes
  Ammoniak und Methanol in dieser Menge (2050 rund 287 TWh Wasserstoff-Äquivalent) existiert
  noch nicht.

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

- **Weltbank**, [Commodity Price Data (Pink Sheet), Jahres- und
  Monatswerte](https://www.worldbank.org/en/research/commodity-markets), CC BY 4.0: Erdgas
  Europa (TTF) 2022, 2025 und Januar bis Oktober 2026.
- **Europäische Kommission**, [Weekly Oil Bulletin](https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en),
  CC BY 4.0: Euro-Super 95 und Diesel in Deutschland ohne Steuern, Jahresmittel.
- **EZB**, [Referenzkurse USD/EUR](https://data.ecb.europa.eu/), Wiedergabe mit Quellenangabe.
- **KBA** über [autohaus.de](https://www.autohaus.de/nachrichten/autohersteller/durchschnittsverbrauch-autos-seit-jahren-kaum-sparsamer-3619950):
  Durchschnittsverbrauch 2023 Benzin 7,7 l, Diesel 7,0 l je 100 km.
- **Umweltbundesamt**, CO2-Emissionsfaktoren für fossile Brennstoffe
  ([umweltbundesamt.de](https://www.umweltbundesamt.de)): Erdgas 0,202 t/MWh, Benzin und Diesel
  rund 0,265 t/MWh.
- Importpreise: Runge u. a., [The economics of global green ammonia
  trade](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4153386), Applied Energy 2023;
  Genge u. a., [Green Ammonia: A Techno-Economic Supply Chain
  Optimization](https://arxiv.org/pdf/2507.02412), Metaanalyse von 30 Studien; Galimova u. a.,
  [Renewable Energy 241 (2025)](https://ideas.repec.org/a/eee/renene/v241y2025ics0960148124024042.html),
  e-Methanol, Zusammenfassung bei [pv magazine](https://www.pv-magazine.com/2025/02/11/transport-costs-are-a-crucial-factor-for-the-future-of-the-green-e-methanol-market-in-europe);
  EWI, [Grünes Ammoniak: Bezugsoptionen für
  Deutschland](https://www.ewi.uni-koeln.de/cms/wp-content/uploads/2021/11/EWI_Policy_Brief_Gruenes_Ammoniak_fuer_Deutschland.pdf).
  Wiedergabe einzelner Werte mit Quellenangabe.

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

Den Kostenvergleich (Nachtrag, wenige Sekunden) danach mit:

```bash
uv run --no-project --with pandas --with numpy --with matplotlib --with pyyaml \
    python docs/analysen/ee-gesamtpfad/kosten.py
```
