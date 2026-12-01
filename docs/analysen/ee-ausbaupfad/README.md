# Faktor 3,5 und kostengünstiger Ausbau ohne Gaskraftwerke

Einmalige Auswertung vom 01.12.2026, Auftrag in [job.yaml](job.yaml). Frage: Wie würde es
aussehen, wenn wir die EE-Produktion um Faktor 3,5 steigern? Was wäre der ideale Ausbaupfad für
EE und Batteriespeicher? Im Gespräch kamen dazu: flexible Verbraucher für den Überschuss
(Wasserstoff, Prozesswärme), keine Gaskraftwerke, Rückverstromung nur über Biogasanlagen, die
Biomethan ins Gasnetz speisen, reversible Biogasanlagen (Reverion), E-Autos und Wärmepumpen
sowie die Wasserstoff-Eigenversorgung für Dünger, Stahl, Kraftstoffe und Chemie.

Fortsetzung von [ee-vollversorgung-speicher](../ee-vollversorgung-speicher/README.md) und
[ee-vollversorgung-rohstoffe](../ee-vollversorgung-rohstoffe/README.md). Den gemeinsamen Pfad
aller Optionen bis 2050 rechnet [ee-gesamtpfad](../ee-gesamtpfad/README.md).

## Ergebnis in Kürze

**Faktor 3,5 heißt 614 GW Wind und PV und braucht 3,5 bis 8,9 TWh Batterie.** Mit der Last von
heute reicht dann ein Speicher von 4,7 TWh im Wetter 2025 (3,7 Tage). Für das schwierigste
Wetterjahr 2022 sind es 8,9 TWh. 40 bis 50 % von Wind und PV werden abgeregelt (280 bis
400 TWh je Jahr). Den Oktober und November 2026 hätte der Speicher für 2025 nicht ganz
überstanden: Am 11.11. wäre er leer gewesen, es hätten 0,8 TWh gefehlt.

**Eine reine Batterielösung ist teuer, Biomethan im Gasnetz halbiert den Bedarf an Speicher.**
Im Kostenminimum über alle Wetterjahre 2021 bis 2025, bei der Last von heute und ohne
Gaskraftwerke:

| Variante | Wind + PV | Batterie | Kosten |
|---|---|---|---|
| nur Batterie | 392 GW | 4,6 TWh | 162 EUR/MWh |
| + Biomethan im Gasnetz, Strom aus BHKW | 378 GW | 1,2 TWh | 104 EUR/MWh |
| + Elektrolyse und Prozesswärme | 520 GW | 0,5 TWh | 91 EUR/MWh |

Das Gasnetz macht das Biogas zum saisonalen Speicher. Die BHKW-Leistung steigt dafür von 9,6
auf 32 bis 40 GW. Mit Elektrolyse und Prozesswärme lohnt sich mehr Wind und PV, weil der
Überschuss einen Wert bekommt.

**Mit E-Autos und Wärmepumpen (Last 762 statt 475 TWh) stößt der Ausbau an die
Flächengrenzen.** Das Kostenminimum braucht 1.210 GW Wind und PV (PV 941 GW, Wind an Land 200,
auf See 70), 3,3 TWh Batterie und 52 GW BHKW. Das kostet 119 EUR/MWh.

**Reversible Biogasanlagen ändern das Bild stark.** Gemeint sind Festoxidzellen nach Art von
Reverion: 74 % Wirkungsgrad statt 40 % im BHKW, und im Überschuss machen sie aus Strom und dem
CO2 des Biogases Methan. Mit Elektrifizierung reichen dann 741 GW Wind und PV statt 1.210 GW
und 0,7 TWh Batterie statt 3,3 TWh. Die Kosten sinken auf 110 EUR/MWh. Gegen Batterien setzen
sie sich bis etwa 3.000 bis 3.500 EUR/kW durch: Bei 1.500 EUR/kW kostet das System 104 EUR/MWh,
bei 4.000 EUR/kW 132 EUR/MWh (ohne sie 125 EUR/MWh, Wetter 2025).

**Wasserstoff aus dem eigenen Land ist bis etwa 390 TWh möglich, aber nur an den
Flächengrenzen.** Mit Elektrifizierung kosten 265 TWh H2 im Jahr 156 EUR/MWh Strom (72 GW
Elektrolyse, 5.450 Volllaststunden) und 388 TWh (50 % Import von Ammoniak und Methanol)
182 EUR/MWh (125 GW). Die volle Eigenversorgung mit 565 TWh, also mit allen Chemie-Rohstoffen,
ist innerhalb von 1.000 GW PV, 200 GW Wind an Land und 70 GW auf See nicht zu schaffen.

**CO2 wird der zweite Engpass.** Das Biogas liefert rund 10,6 Mt CO2 im Jahr. Kerosin braucht
31 Mt, die Chemie über Methanol 66 Mt. Selbst mit 50 % Import deckt Biogas nur 16 % des
CO2-Bedarfs.

![Kostenoptimum](grafiken/kostenoptimum.png)

## Teil A: Faktor 3,5

Wind und PV mit dem 3,5-Fachen der mittleren Leistung 2025 (PV 351 GW, Wind an Land 231 GW,
auf See 33 GW), Last und Wetter des jeweiligen Jahres, nur Batterie mit 86 % Wirkungsgrad
([faktor_3_5_wetterjahre.csv](tabellen/faktor_3_5_wetterjahre.csv)):

| Wetterjahr | Speicher | Tage | Laden max. | Entladen max. | Abregelung | Anteil | Vollzyklen |
|---|---|---|---|---|---|---|---|
| 2021 | 3,52 TWh | 2,6 | 168 GW | 59 GW | 322 TWh | 42 % | 16,7 |
| 2022 | 8,86 TWh | 6,7 | 143 GW | 57 GW | 382 TWh | 47 % | 5,5 |
| 2023 | 5,09 TWh | 4,1 | 138 GW | 52 GW | 405 TWh | 50 % | 8,1 |
| 2024 | 6,34 TWh | 5,0 | 124 GW | 58 GW | 340 TWh | 45 % | 6,7 |
| 2025 | 4,70 TWh | 3,7 | 132 GW | 56 GW | 284 TWh | 40 % | 11,3 |

Die Grafik zeigt, wie der nötige Speicher mit dem Faktor fällt
([speicher_ueber_faktor.csv](tabellen/speicher_ueber_faktor.csv)). Zur Kontrolle ergibt das
Verfahren beim Faktor 2,661 der Hauptanalyse 8.913 GWh (dort 8,93 TWh).

![Speicher über Faktor](grafiken/speicher_ueber_faktor.png)

**Oktober und November 2026** ([faktor_3_5_okt_nov.csv](tabellen/faktor_3_5_okt_nov.csv)):
Mit 4,70 TWh, Start voll, wäre der Speicher am 11.11. um 7:15 Uhr leer gewesen, 0,83 TWh
hätten gefehlt. Mit 8,86 TWh (größter Speicher der Wetterjahre) wäre er nicht unter 37 %
gefallen.

![Oktober und November 2026](grafiken/faktor_3_5_okt_nov.png)

## Teil B: Kostenminimum ohne Gaskraftwerke

Ein lineares Programm legt Leistung und Fahrplan aller Bausteine gemeinsam aus, stündlich über
die fünf Wetterjahre hintereinander ([kostenoptimum.csv](tabellen/kostenoptimum.csv)). Die
Kosten sind Jahreskosten 2035 (Annuitäten und Betrieb) abzüglich der Erlöse aus Wasserstoff
und Prozesswärme, je MWh Last.

| Variante | Wind+PV | Batterie | BHKW bzw. Zellen | Elektrolyse | H2 | Abregelung | EUR/MWh |
|---|---|---|---|---|---|---|---|
| nur Batterie | 392 GW | 4,62 TWh | – | – | – | 201 TWh | 162 |
| + Biomethan | 378 GW | 1,20 TWh | 31,5 GW | – | – | 74 TWh | 104 |
| + Elektrolyse, Prozesswärme | 520 GW | 0,52 TWh | 39,6 GW | 11,6 GW | 42 TWh | 4 TWh | 91 |
| + E-Autos, Wärmepumpen | 1.211 GW | 3,32 TWh | 52,4 GW | 29,3 GW | 100 TWh | 107 TWh | 119 |
| + reversible Biogasanlagen | 741 GW | 0,68 TWh | 75,4 GW | 4,1 GW | 17 TWh | 1 TWh | 110 |
| Elektrifiziert, H2 55 TWh | 1.207 GW | 3,35 TWh | 52,3 GW | 15,2 GW | 55 TWh | 156 TWh | 131 |
| Elektrifiziert, H2 265 TWh | 1.270 GW | 2,92 TWh | 53,6 GW | 71,5 GW | 265 TWh | 29 TWh | 156 |
| Elektrifiziert, H2 388 TWh | 1.270 GW | 2,92 TWh | 53,6 GW | 124,7 GW | 388 TWh | 6 TWh | 182 |
| Elektrifiziert, H2 565 TWh | 1.270 GW | 0,36 TWh | 9,6 GW | 444,5 GW | 565 TWh | 0 | nicht erreichbar |

Bei 565 TWh fehlen trotz voller Flächen 199 TWh Strom im Jahr. Das Modell lässt sie mit
Strafkosten offen, daher der Wert in der Grafik. In der Variante „nur Batterie“ bleiben
0,6 TWh in fünf Jahren offen, mit Elektrifizierung und reversiblen Anlagen 0,06 TWh.

Bis zum Wasserstoffziel 55 TWh zählt Wasserstoff mit 120 EUR/MWh als Erlös, bis höchstens
100 TWh im Jahr. Bei den festen Zielen (55 bis 565 TWh) zählt er nicht als Erlös, daher sind
diese Varianten teurer als „+ E-Autos, Wärmepumpen“.

**Warum Biomethan so viel bringt:** Heute verstromen die Biogasanlagen ihr Gas sofort. Wird es
aufbereitet und ins Gasnetz gespeist, kann es Wochen und Monate warten. Im Kostenminimum mit
Elektrifizierung schwankt der Gasvorrat im Netz um rund 80 TWh, die BHKW laufen nur in den
kritischen Wochen. Die Grafik zeigt die drei Wochen um den niedrigsten Batteriestand
(Januar 2023): Die BHKW liefern über zehn Tage durchgehend rund 52 GW.

![Kritische Wochen](grafiken/fahrplan_winter.png)

**Sensitivitäten** (Wetter 2025, mit Elektrifizierung,
[sensitivitaeten.csv](tabellen/sensitivitaeten.csv)):

| Annahme | EUR/MWh | Batterie | Wind+PV |
|---|---|---|---|
| Basis | 125 | 3,3 TWh | 1.270 GW |
| Batterie 44 / 65 EUR/kWh | 121 / 130 | 3,3 TWh | 1.270 GW |
| H2-Wert 80 / 160 EUR/MWh | 131 / 120 | 3,3 TWh | 1.270 GW |
| Elektrolyse 600 / 1.300 EUR/kW | 124 / 127 | 3,3 TWh | 1.270 GW |
| Biomethan-Aufbereitung 1.500 / 4.000 EUR/kW | 125 / 128 | 3,3 TWh | 1.270 GW |
| ohne Prozesswärme | 143 | 3,3 TWh | 1.270 GW |
| Wind auf See höchstens 40 GW | 285 | 27,6 TWh | 1.240 GW |
| reversible Anlagen 1.500 / 2.500 / 4.000 EUR/kW | 104 / 116 / 132 | 0,6 / 0,9 / 1,4 TWh | 803 / 741 / 869 GW |

Mit Elektrifizierung sind die Flächen für Wind und PV fast immer voll ausgeschöpft. Den
größten Hebel hat deshalb Wind auf See: Fehlen 30 GW, braucht es das Achtfache an Batterie.
Die Kosten der Batterie, der Elektrolyse und der Aufbereitung ändern wenig.

## Teil C: Ausbaupfad Stützjahr für Stützjahr

Wetter 2025, Elektrifizierung linear bis 2045, Leistung des vorigen Stützjahres als
Untergrenze, fossile Bestandskraftwerke bis 2040 zu steigenden CO2-Preisen
([pfad.csv](tabellen/pfad.csv)):

| Jahr | PV | Wind an Land | auf See | Batterie | fossil | EUR/MWh | EEG-Ziel (PV/Land/See) |
|---|---|---|---|---|---|---|---|
| 2030 | 212 GW | 166 GW | 12 GW | 0,04 TWh | 106 TWh | 84 | 215 / 115 / 30 |
| 2035 | 291 GW | 200 GW | 16 GW | 0,15 TWh | 92 TWh | 87 | 309 / 157 / 40 |
| 2040 | 342 GW | 200 GW | 39 GW | 0,22 TWh | 89 TWh | 90 | – |
| 2045 | 1.000 GW | 200 GW | 70 GW | 3,32 TWh | 0 | 125 | – |

Solange fossile Bestandsanlagen laufen dürfen, baut das Modell vor allem günstigen Wind an
Land und fast keine Batterie. Der Sprung 2045 zeigt das Problem dieser Rechnung: Jedes
Stützjahr wird für sich optimiert, ohne Grenze für den Zubau. Einen Pfad mit Bautempo und
Voraussicht rechnet [ee-gesamtpfad](../ee-gesamtpfad/README.md).

![Pfad](grafiken/pfad.png)

## Wasserstoff-Eigenversorgung und CO2

Die Stufen des Wasserstoffbedarfs im Inland (Heizwert,
[wasserstoff_stufen.csv](tabellen/wasserstoff_stufen.csv)):

| Stufe | Inhalt | H2 |
|---|---|---|
| Grundstoffe | Ammoniak für Dünger 14, Methanol und Sonstiges 10, Stahl über Direktreduktion 30 | 55 TWh |
| + Kraftstoffe | Kerosin (rund 10 Mt) 175, Schiffskraftstoffe 35 | 265 TWh |
| 50 % Import | alles, aber die Hälfte von Ammoniak und Methanol (auch für Schiffe und Chemie) importiert | 388 TWh |
| alles | zusätzlich alle Chemie-Rohstoffe (712 PJ nichtenergetischer Verbrauch) über Methanol | 565 TWh |

Heute braucht Deutschland 55 bis 60 TWh Wasserstoff, fast alles aus Erdgas. Die
Wasserstoffstrategie rechnet für 2030 mit 95 bis 130 TWh, Studien für 2045 mit 250 bis über
700 TWh.

CO2 für Kerosin und Methanol ([co2_bilanz.csv](tabellen/co2_bilanz.csv)): Aus der Stöchiometrie
braucht Kerosin 3,14 t CO2 je t, Methanol 7,28 t CO2 je t Wasserstoff.

| Posten | Mt CO2 je Jahr |
|---|---|
| CO2 aus Biogas (65,7 TWh Methan, 45 % CO2 im Rohgas) | 10,6 |
| Bedarf Kerosin (10 Mt) | 31,4 |
| Bedarf Chemie-Rohstoffe über Methanol | 65,5 |
| Bedarf Schiffskraftstoffe über Methanol | 7,6 |
| Bedarf bei 50 % Import von Methanol | 67,9 |

Das Biogas-CO2 deckt ein Drittel des Kerosins und 16 % des Bedarfs bei 50 % Import. Im
Methan-Kreislauf der reversiblen Anlagen wird es nicht verbraucht, weil die Zelle es beim
Verstromen wieder abscheidet. Für den Rest kommen CO2 aus Zement und Müllverbrennung, das
Recycling von Kunststoffen und die Abscheidung aus der Luft in Frage.

## Daten und Methode

- **Zeitreihen:** Energy-Charts, öffentliche Nettostromerzeugung und Last 2021 bis 2025,
  stündlich, und installierte Leistung, aus dem Cache der Hauptanalyse. Wind und PV als Profil
  je GW installierter Leistung. Wasser, Geothermie und der nicht vergasbare Teil der Biomasse
  bleiben als Ist-Profil.
- **Teil A:** Kleinster Speicher ohne ungedeckte Stunde nach dem Sequent-Peak-Verfahren (zwei
  Jahresdurchläufe, Laden mal Wurzel aus 86 %, Entladen geteilt durch Wurzel aus 86 %).
- **Teil B und C:** Lineares Programm (HiGHS, Innere-Punkte-Verfahren) in
  [modell.py](modell.py). Variablen sind die Leistungen und je Stunde Laden, Entladen,
  Ladestand, Elektrolyse, Wasserstoffspeicher, Prozesswärme, BHKW bzw. Zellen, Gasnetz, Strom
  zu Methan, Laden der E-Autos und Abregelung. Speicher sind zyklisch über den ganzen
  Zeitraum. Ungedeckte Last ist mit 10.000 EUR/MWh erlaubt: Das macht das Programm numerisch
  robust und zeigt, wo die Flächen nicht reichen.
- **Kosten 2035 (real):** PV 650, Wind an Land 1.450, auf See 2.500 EUR/kW (Mitte der
  ISE-Spannen 2024, leicht gesenkt), Lebensdauer und Zins nach ISE; Natrium-Ionen-Batterie
  55 EUR/kWh und 100 EUR/kW, 15 Jahre, 2,5 %, 1,5 % Betrieb; Elektrolyse 900 EUR/kW, 68 %;
  Salzkaverne 0,05 EUR/kWh je Jahr; Elektrokessel 150 EUR/kW, Wärme 60 EUR/MWh, höchstens
  50 GW; Biogas-Aufbereitung und Einspeisung 2.000 EUR/kW Gas; BHKW-Zubau 1.335 EUR/kW;
  reversible Zellen 2.500 EUR/kW, 74 % zu Strom, 60 % Strom zu Methan.
- **Biomethan:** 73 % des Biomassestroms stammen aus Biogas und Biomethan (DBFZ). Im Mittel
  2025 sind das 3,0 GW Strom bzw. 7,5 GW Gas bei 40 % BHKW-Wirkungsgrad, konstant ins Netz.
  Der BHKW-Bestand liegt bei 9,6 GW.
- **Elektrifizierung:** Wärmepumpen 174 TWh (85 % nach den Heizgradtagen je Monat, 15 %
  Warmwasser gleichmäßig) und E-Autos 113 TWh (Tagesenergie fest, im Tag frei bis 100 GW), nach
  [elektrifizierung-last](../elektrifizierung-last/README.md).
- **Flächengrenzen:** PV 1.000 GW (Annahme; Agri-PV allein 500 GW auf den am besten geeigneten
  Flächen laut ISE), Wind an Land 200 GW (Annahme, rund 2 % der Fläche), auf See 70 GW
  (WindSeeG).

## Grenzen

- Kupferplatte: keine Netzengpässe in Deutschland, kein Austausch mit Nachbarländern (der
  senkt den Faktor laut Hauptanalyse deutlich).
- Vollständige Voraussicht: Das Modell kennt das Wetter aller Stunden im Voraus. Ein realer
  Betrieb braucht mehr Reserve.
- Wärmepumpen mit Monatsprofil der Heizgradtage. Kältewellen mit hoher Spitzenlast sind damit
  unterschätzt.
- Die Leistung der reversiblen Zellen und ihre Kosten sind Herstellerangaben bzw. Annahmen.
  Methan aus Strom ist durch das CO2 des Biogases begrenzt, nicht durch den Kreislauf.
- Alle Anlagen sind mit Neubaukosten bewertet. Der Bestand ist bis 2045 ohnehin zu ersetzen.
- Teil C optimiert jedes Stützjahr einzeln, ohne Grenze für das Bautempo.
- Last und Industrie wie im jeweiligen Wetterjahr. Den Strom für die Wasserstoff-Stufen zählt
  das Modell zusätzlich. Andere neue Lasten wie Rechenzentren fehlen.

## Quellen

- **Energy-Charts** (Fraunhofer ISE), öffentliche Nettostromerzeugung, Last und installierte
  Leistung, [energy-charts.info](https://www.energy-charts.info), CC BY 4.0.
- **Fraunhofer ISE**, [Stromgestehungskosten Erneuerbare Energien, Juli
  2024](https://www.ise.fraunhofer.de/de/veroeffentlichungen/studien/studie-stromgestehungskosten-erneuerbare-energien.html):
  Investitionskosten, Lebensdauer, Kapitalkosten, Betriebskosten. Wiedergabe mit
  Quellenangabe.
- **Fraunhofer ISE**, [Flächenpotenzial für Agri-PV
  (2025)](https://www.ise.fraunhofer.de/de/presse-und-medien/presseinformationen/2025/fraunhofer-ise-ausgruendung-flaechenpotenzial-fuer-agri-photovoltaik-in-deutschland-uebertrifft-ausbauziele-fuer-klimaschutz.html):
  500 GW auf den am besten geeigneten Flächen.
- **EEG 2023 § 4 und WindSeeG § 1**, [gesetze-im-internet.de](https://www.gesetze-im-internet.de)
  (amtliches Werk, gemeinfrei): Ausbauziele 2030 und 2035, 70 GW auf See bis 2045.
- **DVGW-EBI**, Bär u. a.: [Kostensenkungspotenziale bei der Biomethaneinspeisung, energie |
  wasser-praxis
  05/2026](https://www.dvgw.de/medien/dvgw/verein/energiewende/biomethan-kostensenkung-baer-2605.pdf)
  und [Folien 04/2026](https://www.dvgw.de/medien/dvgw/forschung/events/h2-l-l-20260415_kbaer-biomethan-potenziale-folien.pdf):
  Einspeiseanlage rund 4 Mio. EUR je Biogasanlage, Cluster spart 55 %. Die Umrechnung in EUR
  je kW ist eigen.
- **topagrar**, [Biogascluster: Der Standort der Aufbereitung ist
  entscheidend](https://www.topagrar.com/energie/news/biogascluster-der-standort-der-aufbereitung-ist-entscheidend-20012080.html)
  und **BÜL** (BMEL), [Berichte über
  Landwirtschaft](https://buel.bmel.de/index.php/buel/article/download/376/603): laufende
  Kosten der Aufbereitung 2 bis 2,7 ct/kWh.
- **FAU Erlangen-Nürnberg u. a.**, Metastudie Hochflexible Biogas-Speicherkraftwerke (2026):
  Investition für die Flexibilisierung 1.335 EUR/kW.
- **DBFZ** in der AGEE-Stat-Präsentation für die AGEB
  ([2024](https://ag-energiebilanzen.de/wp-content/uploads/2024/10/AGEE-Stat_Praesentation_2024-Q4_fuer_AGEB.pdf)):
  31,3 von 43 TWh Biomassestrom aus Biogas und Biomethan, 9,6 GW installiert.
- **Reverion**: [CORDIS-Projekt 190141008](https://cordis.europa.eu/project/id/190141008)
  (bis 80 % elektrisch), [ESG Today zur Finanzierung
  2025](https://www.esgtoday.com/reverion-raises-175-million-to-scale-production-of-carbon-negative-capable-power-plants/)
  (74,2 %, Fabrik 250 MW je Jahr), [topagrar](https://www.topagrar.com/energie/news/reversibles-kraftwerk-eine-ideale-erganzung-zum-bhkw-20020853.html).
  Herstellerangaben, nicht unabhängig geprüft.
- **IEA**, [Global Hydrogen Review 2025](https://www.iea.org/reports/global-hydrogen-review-2025),
  CC BY 4.0: Kosten der Elektrolyse.
- **EWI Köln** (2024): Speicherkosten in Salzkavernen 0,66 bis 1,75 EUR/kg.
- Wasserstoffbedarf: [GTAI](https://www.gtai.de/gtai-en/invest/industries/energy/green-hydrogen)
  (55 TWh, 2,4 Mt Ammoniak 2021), [IEEFA](https://ieefa.org/germanys-hydrogen-strategy-reset-progress)
  (95 bis 130 TWh 2030), [Fraunhofer ISI](https://isi.fraunhofer.de/en/presse/2023/presseinfo-02-nachfrage-preise-wasserstoff-2045.html)
  (250 TWh 2045), [Reiner Lemoine Institut](https://reiner-lemoine-institut.de/wp-content/uploads/2023/10/RLI-GPE_Studie_sinnvoller_Wasserstoffeinsatz_und_flexible_Elektrolyse_Update.pdf)
  (317 TWh 2045).
- **AG Energiebilanzen**, [Energieflussbild
  2023](https://ag-energiebilanzen.de/wp-content/uploads/2023/09/AGEB_Energieflussbild-kurz_DE-2023-PJ_20240919.pdf)
  (nichtenergetischer Verbrauch 712 PJ) und [en2x-Mineralölzahlen
  2024](https://ag-energiebilanzen.de/wp-content/uploads/2024/08/01_Mineraloel_AGEB_Herbst2024n.pdf)
  (Jet A1). Wiedergabe mit Quellenangabe.

## Nachvollziehen

Aus dem Wurzelverzeichnis des Repositories, mit dem Cache der Hauptanalyse (dort `abruf.py`).
Der Lauf dauert auf vier Kernen rund drei Stunden:

```bash
uv run --no-project --with pandas --with numpy --with scipy --with highspy \
    --with matplotlib --with pyyaml \
    python docs/analysen/ee-ausbaupfad/auswertung.py --cache /tmp/eev --prozesse 3
uv run --no-project --with pandas --with pyyaml python docs/analysen/ee-ausbaupfad/bedarf.py
```

Mit `--nur a`, `--nur b` oder `--nur c` rechnet das Skript nur einen Teil (dann ohne
`lauf.json`). Tabellen liegen in [tabellen/](tabellen/), Grafiken in [grafiken/](grafiken/),
das Laufprotokoll in [tabellen/lauf.json](tabellen/lauf.json).
