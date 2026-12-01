# Rohstoffe und C-Rate für den Wochenspeicher

Einmalige Auswertung vom 01.12.2026, Auftrag in [job.yaml](job.yaml). Frage: Wie ist die C-Rate
der Speicher auszulegen? Wie viel Lithium wäre für den Speicher nötig, im Verhältnis zur
Jahresproduktion und zur verfügbaren Menge, und wie sieht Natrium im Vergleich aus? Wie stünde
das im Vergleich zu einem Pkw-Bestand, der heute komplett batterieelektrisch wäre?

Anhang zur Analyse [ee-vollversorgung-speicher](../ee-vollversorgung-speicher/README.md). Deren
Ergebnisse werden hier nicht neu gerechnet, sondern übernommen: Speicher für Deutschland 8,93 TWh
(eine Woche mittlerer Last), 86 % Wirkungsgrad, Wind und PV mit dem Faktor 2,66.

## Ergebnis in Kürze

**Die C-Rate liegt bei rund 0,01 C.** Der Speicher muss mit höchstens 57 GW entladen (0,0064 C,
also 156 Stunden Volllast) und mit höchstens 101 GW laden (0,011 C). Die heutigen Batterien in
Deutschland haben 0,6 C. Die Größe des Speichers bestimmt hier die Energie, nicht die Leistung.
Er macht im Jahr nur rund 8 Vollzyklen.

**Lithium für 8,9 TWh in LFP-Zellen: rund 0,8 Mt.** Das ist das 2,7-Fache der weltweiten
Förderung 2025 (290.000 t) und 2 % der Reserven (37 Mt). Geologisch reicht es also. Aber
Deutschland bräuchte die gesamte Weltförderung von fast drei Jahren, für die Zellen die volle
weltweite Fertigungskapazität von drei Jahren. Mehr noch als Lithium wäre Graphit für die Anode
ein Engpass: rund 8,8 Mt, knapp fünf Jahre der weltweiten Naturgraphit-Förderung.

**Natrium hat kein Mengenproblem.** Natrium-Ionen-Zellen bräuchten rund 4 Mt Natrium, als Soda
gerechnet 9 Mt, also 13 % einer Jahresproduktion. Soda und Salz gibt es praktisch unbegrenzt,
statt Graphit dient Hartkohlenstoff. Der Engpass ist die Fertigung: Mit der heutigen weltweiten
Kapazität für Natrium-Ionen-Zellen (rund 70 GWh im Jahr) würde der Speicher 128 Jahre dauern.

**Alle Pkw als Elektroautos hätten zusammen rund 3,5 TWh Akku**, also gut ein Drittel des
Wochenspeichers (39 %). Der Speicher bräuchte damit mehr als doppelt so viel Lithium wie eine
vollelektrische Pkw-Flotte. Über Vehicle-to-Grid könnten die Autos einen Teil beitragen: Bei
10 bis 20 kWh je Auto wären das 0,5 bis 1 TWh, 6 bis 11 % des Speichers.

![Bedarf in Jahren der Weltproduktion](grafiken/jahre_weltproduktion.png)

## C-Rate

| Fall | Energie | Laden max. | Entladen max. | C-Rate laden / entladen | Volllaststunden entladen |
|---|---|---|---|---|---|
| Jahr 2025, Deutschland allein | 8930 GWh | 100,7 GW | 57,3 GW | 0,011 / 0,0064 | 156 h |
| Oktober/November 2026 | 8930 GWh | 93,9 GW | 55,9 GW | 0,011 / 0,0063 | 160 h |
| Batteriebestand Deutschland heute | 34,1 GWh | – | 20,7 GW | – / 0,61 | 1,6 h |

([c_rate.csv](tabellen/c_rate.csv))

Ausgelegt werden müsste also auf etwa **0,01 C** mit etwas Reserve. Für Lithium- und
Natrium-Ionen-Zellen ist das ungewöhnlich: Ihre Leistung käme fast nie zum Einsatz, und mit rund
8 Vollzyklen im Jahr würden die Zellen eher kalendarisch als durch Zyklen altern. Für einen
solchen Speicher liegt deshalb eine Aufteilung nahe: ein kleinerer Kurzzeitspeicher (Batterie,
einige Stunden) für die Leistungsspitzen und den Tagesausgleich, dazu ein Langzeitspeicher mit
sehr kleiner C-Rate, etwa Eisen-Luft-Batterien oder Wasserstoff in Kavernen. Die meisten
Langzeitspeicher haben aber einen deutlich geringeren Wirkungsgrad als die 86 % der
Hauptanalyse, und schon bei 75 % steigt der Faktor dort von 2,66 auf 2,77. Diese Aufteilung ist
hier nicht durchgerechnet.

## Materialbedarf je kWh

Aus der Stöchiometrie gerechnet, je kWh Zellkapazität
([materialbedarf.csv](tabellen/materialbedarf.csv)):

| Stoff | Zelle | kg je kWh | Spanne | Herleitung |
|---|---|---|---|---|
| Lithium | LFP | 0,089 | 0,08 bis 0,11 | 3,2 V, 26,8 Ah je mol, Ausnutzung der Kathode 94 %, 3 % im Elektrolyt |
| Graphit | LFP | 0,98 | | 350 mAh/g, Anode 10 % größer als Kathode |
| Natrium | Na-Ion | 0,45 | 0,3 bis 0,5 | 3,0 V, nur 65 % des Natriums der Kathode zyklisierbar, 3 % im Elektrolyt |
| Soda (Na₂CO₃) | Na-Ion | 1,04 | 0,7 bis 1,15 | Natrium als Soda gerechnet (43,4 % Na) |
| Hartkohlenstoff | Na-Ion | 1,22 | | 300 mAh/g, Anode 10 % größer als Kathode |

Prüfwert für Lithium: Fastmarkets nennt 6,4 kg Lithium im LFP-Paket des Tesla Model 3 RWD
(rund 60 kWh), also 0,107 kg je kWh. Das liegt in der Spanne, die Rechnung ist eher knapp.
Natrium-Ionen-Zellen brauchen je kWh rund fünfmal so viel Natrium wie LFP-Zellen Lithium, weil
Natrium schwerer ist und die Kathoden nur einen Teil davon nutzen.

## Vergleich mit der Welt

([vergleich_welt.csv](tabellen/vergleich_welt.csv))

| Größe | Weltweit je Jahr | Bedarf Deutschland (8,9 TWh) | in Jahren | Bedarf alle elf Länder (33,6 TWh) | in Jahren |
|---|---|---|---|---|---|
| Lithium | 290.000 t Förderung 2025 | 0,79 Mt | **2,7** | 3,0 Mt | 10,3 |
| Graphit (LFP-Anode) | 1,8 Mt Naturgraphit 2025 | 8,8 Mt | **4,9** | 33 Mt | 18 |
| Soda (Na-Ion) | 71 Mt Produktion 2025 | 9,3 Mt | **0,13** | 35 Mt | 0,5 |
| Li-Ion-Zellen | 3000 GWh Fertigungskapazität 2024 | 8930 GWh | **3,0** | 33.580 GWh | 11 |
| Li-Ion-Zellen | rund 1000 GWh Nachfrage 2024 | 8930 GWh | 8,9 | 33.580 GWh | 34 |
| Na-Ion-Zellen | rund 70 GWh Fertigungskapazität 2025 | 8930 GWh | **128** | 33.580 GWh | 480 |

Im Verhältnis zu den Reserven: Lithium 2,1 % (Verbund 8 %) der 37 Mt Reserven, bei 150 Mt
nachgewiesenen Ressourcen. Naturgraphit 2,8 % (Verbund 11 %) der 310 Mt Reserven. Soda 0,04 %
der natürlichen Reserven, dazu kommt synthetisches Soda aus Salz und Kalkstein ohne praktische
Grenze.

Graphit ist hier nur mit dem Naturgraphit verglichen. Batterieanoden bestehen heute zu einem
großen Teil aus synthetischem Graphit, dessen Produktion USGS nicht ausweist. Der Engpass ist
also kleiner als die 4,9 Jahre, aber Graphit ist neben Lithium der zweite kritische Stoff.

## Vergleich mit einer vollelektrischen Pkw-Flotte

([vergleich_pkw.csv](tabellen/vergleich_pkw.csv))

| | Energie | Lithium (LFP) | im Verhältnis zum Speicher |
|---|---|---|---|
| Wochenspeicher Deutschland | 8,93 TWh | 0,79 Mt | 1 |
| alle 49,3 Mio. Pkw als Elektroauto, je 70 kWh | 3,45 TWh | 0,31 Mt | 0,39 |
| Vehicle-to-Grid, 10 kWh je Pkw | 0,49 TWh | – | 0,06 |
| Vehicle-to-Grid, 20 kWh je Pkw | 0,99 TWh | – | 0,11 |

Der Speicher wäre also 2,6-mal so groß wie die Akkus aller Pkw zusammen. (In der schnellen
Antwort im Projekt-Chat stand „rund 3-mal“, mit 60 statt 70 kWh je Auto.) Die Elektroauto-Akkus
sind meist NMC-Zellen mit etwas mehr Lithium je kWh als LFP, die Zahl für die Flotte ist also
eher knapp. Vehicle-to-Grid könnte die Leistungsspitzen und den Tagesausgleich gut übernehmen,
für eine Woche Flaute reicht es nicht: Die Autos müssen ja auch fahren.

## Daten und Methode

**Speicher.** Energie, Lade- und Entladeleistung und Vollzyklen aus den Tabellen der
Hauptanalyse: [teil1_varianten.csv](../ee-vollversorgung-speicher/tabellen/teil1_varianten.csv)
(Variante `basis_eta_0.86`),
[teil3_zusammenfassung.csv](../ee-vollversorgung-speicher/tabellen/teil3_zusammenfassung.csv),
[teil2_varianten.csv](../ee-vollversorgung-speicher/tabellen/teil2_varianten.csv)
(Hauptvariante `je_land_kuppelleistung_wasser_flexibel`, 33,58 TWh für alle elf Länder) und
[vergleich_batterien.csv](../ee-vollversorgung-speicher/tabellen/vergleich_batterien.csv).
C-Rate = Leistung / Energie.

**Material.** Je kWh Zellkapazität aus der Ladungsmenge bei Nennspannung (1 kWh / 3,2 V =
312,5 Ah bei LFP, 1 kWh / 3,0 V = 333 Ah bei Natrium-Ionen), geteilt durch 26,8 Ah je mol.
Annahmen in [job.yaml](job.yaml) und in der Tabelle oben. Systemverluste (Gehäuse, Reserve,
Ausschuss in der Fertigung) und die nutzbare Entladetiefe sind nicht eingerechnet. Beides würde
den Bedarf um einige Prozent bis gut 10 % erhöhen.

**Weltwerte.** Von Hand übernommen, mit Quelle je Wert unten. Förderung 2025 ist bei USGS eine
Schätzung.

## Grenzen

- **Ein Speicher aus einer Zellchemie.** Gerechnet ist der ganze Speicher aus LFP bzw. aus
  Natrium-Ionen-Zellen. Mit einer Aufteilung in Kurz- und Langzeitspeicher sinkt der
  Batterieanteil stark, dafür steigt der nötige Zubau an Wind und PV.
- **Statische Weltwerte.** Förderung und Fertigung wachsen schnell (Lithium 2025 +31 %
  gegenüber 2024). Ein Speicher dieser Größe würde ohnehin über viele Jahre gebaut. Die Zahl der
  Jahre ist ein Größenvergleich, kein Bauzeitplan.
- **Konkurrenz.** Fahrzeuge, Elektronik und Speicher in anderen Ländern brauchen dieselben
  Rohstoffe und dieselbe Fertigung.
- **Recycling** ist nicht berücksichtigt. Es verringert den Bedarf an Primärrohstoffen erst,
  wenn ältere Batterien in großer Menge zurückkommen.
- **Keine Kosten.** Gefragt war nach Mengen.

## Quellen

- **U.S. Geological Survey, Mineral Commodity Summaries 2026** (gemeinfrei):
  [Lithium](https://pubs.usgs.gov/periodicals/mcs2026/mcs2026-lithium.pdf) (Förderung 2024
  222.000 t und 2025 290.000 t, Reserven 37 Mt, Ressourcen rund 150 Mt),
  [Soda Ash](https://pubs.usgs.gov/periodicals/mcs2026/mcs2026-soda-ash.pdf) (Produktion
  natürlich und synthetisch 2025 71 Mt, natürliche Reserven 25 Mrd. t),
  [Graphite (natural)](https://pubs.usgs.gov/periodicals/mcs2026/mcs2026-graphite.pdf)
  (Förderung 2025 1,8 Mt, Reserven 310 Mt).
- **IEA**, CC BY 4.0: [The battery industry has entered a new
  phase](https://www.iea.org/commentaries/the-battery-industry-has-entered-a-new-phase)
  (Fertigungskapazität 2024 3 TWh); [Global EV Outlook
  2025](https://www.iea.org/reports/global-ev-outlook-2025) (Batterienachfrage 2024 rund
  1 TWh); [Global EV Outlook 2026, Electric vehicle
  batteries](https://www.iea.org/reports/global-ev-outlook-2026/electric-vehicle-batteries)
  (mittlere Akkugröße batterieelektrischer Pkw in der EU 2025 knapp 70 kWh).
- **IRENA**, [Sodium-ion batteries
  (2025)](https://www.irena.org/-/media/Files/IRENA/Agency/Publication/2025/Nov/IRENA_TEC_Sodium-ion_batteries_2025.pdf):
  Fertigungskapazität für Natrium-Ionen-Zellen 2025 bis zu 70 GWh (nach BMI). Wiedergabe mit
  Quellenangabe erlaubt.
- **Kraftfahrt-Bundesamt**, [Fahrzeugbestand am 1. Januar
  2025](https://www.kba.de/DE/Statistik/Fahrzeuge/Bestand/bestand_node.html): 49.339.166 Pkw.
  Wiedergabe mit Quellenangabe erlaubt.
- **Fastmarkets**, [Electric vehicle economics: How lithium-ion cell costs impact EV
  prices](https://fastmarkets.com/insights/electric-vehicle-economics-how-lithium-ion-battery-costs-impact-ev-prices):
  6,4 kg Lithium im LFP-Paket des Model 3 RWD, nur als Prüfwert.

## Nachvollziehen

Aus dem Wurzelverzeichnis des Repositories, nach dem Lauf der Hauptanalyse (deren Tabellen
liegen im Repository):

```bash
uv run --no-project --with pandas --with matplotlib --with pyyaml \
    python docs/analysen/ee-vollversorgung-rohstoffe/auswertung.py
```

Das Skript schreibt die Tabellen nach [tabellen/](tabellen/), die Grafik nach
[grafiken/](grafiken/) und das Laufprotokoll nach [tabellen/lauf.json](tabellen/lauf.json).
