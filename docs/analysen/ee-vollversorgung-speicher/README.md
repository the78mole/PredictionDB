# Erneuerbaren-Zubau für Vollversorgung mit einer Woche Batteriespeicher

Einmalige Auswertung vom 01.12.2026, Auftrag in [job.yaml](job.yaml). Frage: Wie viel
Erneuerbare müsste ich zubauen (als Faktor zu jetzt), damit ich mit Batterien und einer
1-wöchigen Speicherdauer Deutschland komplett versorgen kann? Daten des letzten Jahres. Und wie
viel wäre noch nötig, wenn die europäischen Nachbarländer in die Versorgung einbezogen werden
können?

„Letztes Jahr“ ist hier das Kalenderjahr 2025, das letzte vollständige und schon revidierte Jahr
(8760 Stunden, Ortszeit). Die Wetterjahre 2021 bis 2024 laufen als Sensitivität mit.

## Ergebnis in Kürze

**Deutschland allein braucht das 2,66-Fache der Wind- und PV-Erzeugung von 2025.** Das sind
rund 467 GW Wind und PV, also das **2,3-Fache des heutigen Anlagenparks** (206 GW). Der Speicher
hält eine Woche mittlerer Last, 8,9 TWh, bei 86 % Wirkungsgrad. Das ist rund 260-mal so viel wie
die heute installierten Batterien (34 GWh,
[vergleich_batterien.csv](tabellen/vergleich_batterien.csv)). Er muss mit bis zu 101 GW laden und bis zu 57 GW
entladen. 23 % des Wind- und PV-Stroms bleiben übrig (abgeregelt oder Speicherverlust). Engpass
ist der Spätwinter: Ende Februar und im März 2025 ist der Speicher leer.

**Oktober und November 2026** mit diesem Park und 8,9 TWh Speicher: Der Speicher wird am
12. November leer, gut 9 Stunden bleiben bis zu 31 GW ungedeckt. Der Faktor 2,70 hätte gereicht
([Teil 3](#teil-3-oktober-und-november-2026)).

**Flexibles Biogas** (2,5-fache Leistung, Gasspeicher für 2 Tage) senkt den Faktor übers Jahr
kaum (2,68 → 2,67), schließt aber die Lücke vom 12. November 2026 vollständig: Mit 10 GW
Biogas und 0,19 TWh Gasspeicher bleibt in Oktober und November nichts ungedeckt
([Teil 4](#teil-4-flexibles-biogas)).

C-Rate, Lithium-, Natrium- und Graphitbedarf dieses Speichers stehen im Anhang
[ee-vollversorgung-rohstoffe](../ee-vollversorgung-rohstoffe/README.md).

**Mit den zehn Nachbarländern sinkt der Faktor für Deutschland auf 2,05 bis 2,26**, also auf
das 1,75- bis 1,93-Fache des heutigen Parks (360 bis 396 GW statt 467 GW). Das gilt aber nur, wenn
auch die Nachbarn selbst voll auf Erneuerbare umstellen und jedes Land übers Jahr mindestens so
viel erzeugt, wie es verbraucht:

| Variante (Speicher je Land 1 Woche, Wirkungsgrad 86 %) | Faktor DE | Wind + PV in DE | auf Park heute |
|---|---|---|---|
| Deutschland allein | **2,66** | 467 GW | 2,27 |
| mit Nachbarn, Kuppelleistungen wie 2025, Speicherwasser fest | 2,20 | 386 GW | 1,87 |
| **mit Nachbarn, Kuppelleistungen wie 2025, Speicherwasser flexibel** (Hauptvariante) | **2,26** | 396 GW | 1,93 |
| mit Nachbarn, unbegrenztes Netz (Kupferplatte) | 2,05 | 360 GW | 1,75 |
| mit Nachbarn, deren Kernkraft bleibt (Kuppelleistungen) | 2,05 | 360 GW | 1,75 |

2,05 ist die Untergrenze für Deutschland: Erzeugt Deutschland übers Jahr genau seinen eigenen
Verbrauch, gleichen Speicher und Austausch nur noch zeitlich aus. Mit unbegrenztem Netz oder mit
der französischen Kernkraft im Rücken reicht das. Mit den heutigen Grenzleistungen fehlt etwas,
dann muss Deutschland rund 10 % mehr bauen als für die eigene Jahresbilanz.

Die Nachbarn müssten dafür teils viel stärker zubauen als Deutschland, weil sie heute wenig Wind
und PV haben: Tschechien das 10,5-Fache, die Niederlande das 8,8-Fache, Frankreich das 6,8-Fache
(ohne Kernkraft), Polen 4,5, Schweiz 4,2, Belgien 3,5, Österreich 3,4. Dänemark und Schweden
kommen mit dem 1,4- bis 1,5-Fachen aus, Norwegen braucht dank Wasserkraft nichts
([Faktoren je Land](tabellen/teil2_faktoren_je_land.csv)).

![Faktoren je Land](grafiken/faktoren_je_land.png)

Müssten alle Länder mit demselben Faktor zubauen, wäre er höher als für Deutschland allein (3,5
bei unbegrenztem Netz, 5,1 mit den heutigen Kuppelleistungen), weil dann die Länder mit wenig Wind
und PV den Takt vorgeben. Der Ausgleich lohnt sich also für Deutschland, aber nur, wenn jedes Land
seinen eigenen Anteil baut.

## Teil 1: Deutschland allein

### Speichergröße

Eine Woche Speicher ist ein Knick in der Kurve. Darunter steigt der nötige Zubau schnell, darüber
bringt mehr Speicher wenig. Ab etwa einem Monat Speicher (38 TWh) bestimmt allein die Jahresbilanz
den Faktor (2,13): Wind im Winter und PV im Sommer ergänzen sich über das Jahr gut genug.

| Speicher (Stunden mittlerer Last) | 1 Tag | 3 Tage | **1 Woche** | 2 Wochen | 1 Monat | unbegrenzt |
|---|---|---|---|---|---|---|
| Speicher DE | 1,3 TWh | 3,8 TWh | **8,9 TWh** | 17,9 TWh | 38,3 TWh | – |
| Faktor DE allein | 7,58 | 4,09 | **2,66** | 2,35 | 2,13 | 2,13 |
| Faktor DE + Nachbarn, gleicher Faktor, Kupferplatte | 6,18 | 4,36 | 3,49 | 3,17 | 2,93 | 2,93 |

![Speicherdauer](grafiken/speicherdauer.png)

Tabelle mit allen Wirkungsgraden: [teil1_speicherdauer.csv](tabellen/teil1_speicherdauer.csv).

### Wirkungsgrad

| Wirkungsgrad Netz zu Netz | 75 % | **86 %** | 95 % |
|---|---|---|---|
| Faktor | 2,77 | **2,66** | 2,59 |
| Wind + PV installiert | 485 GW | 467 GW | 455 GW |
| übrig (Abregelung + Verluste), Anteil an Wind + PV | 26 % | 23 % | 21 % |

Der Wirkungsgrad wirkt schwach, weil der Speicher nur etwa 8 Vollzyklen im Jahr fährt
([teil1_varianten.csv](tabellen/teil1_varianten.csv)).

### Verhältnis von Wind zu PV

Mit dem Mix von 2025 (gleicher Faktor für beide) sind es 467 GW. Wind hilft im Winter mehr als
PV. Wird nur Wind ausgebaut und PV bleibt wie 2025, reicht das 3,3-Fache Wind (251 GW Wind plus
100 GW PV, zusammen 351 GW). Nur mit PV ginge es praktisch nicht: Das 15-Fache (1525 GW) wäre
nötig, drei Viertel davon würden abgeregelt. Die kleinste Gesamtleistung liegt bei etwa dem
4-Fachen Wind und sogar weniger PV als heute (325 GW, [teil1_mix.csv](tabellen/teil1_mix.csv)).
Kosten und Flächen sind hier nicht bewertet.

![Mix](grafiken/mix.png)

### Wetterjahre

Mit dem Anlagenpark und der Jahreslast von 2025, aber dem Wetter anderer Jahre schwankt der
Faktor zwischen 2,27 (2023) und 3,33 (2022). 2025 liegt mit 2,66 in der Mitte. Für ein
belastbares Versorgungsziel müsste man das schlechteste von mehr Jahren nehmen, eher also das
3,3-Fache oder mehr ([teil1_wetterjahre.csv](tabellen/teil1_wetterjahre.csv)).

| Wetterjahr | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|
| Faktor | 2,40 | 3,33 | 2,27 | 2,90 | 2,66 |

### Verlauf

Der Speicher ist von Mai bis September fast immer voll. Er wird im Januar bis März 2025 leer
gefahren, die knappste Stelle ist der März. Herbst und Dezember ziehen ihn nur bis etwa 50 %.

![Ladestand](grafiken/ladestand.png)

![Wochenbilanz](grafiken/wochenbilanz.png)

## Teil 2: mit den Nachbarländern

Gebiet: Deutschland, Österreich, Belgien, Schweiz, Tschechien, Dänemark, Frankreich, Niederlande,
Norwegen, Polen, Schweden. Zusammen 1751 TWh Last (Deutschland 466 TWh), Erneuerbare decken 2025
50 % davon, Kernkraft 491 TWh ([laender_2025.csv](tabellen/laender_2025.csv)).

Was die Nachbarn beitragen:

- **Wasserkraft.** Norwegen, Schweden, Schweiz, Österreich und Frankreich haben 219 TWh
  Speicherwasser. Darf es innerhalb eines Monats verschoben werden, sinkt der gemeinsame Faktor
  bei Kupferplatte von 3,49 auf 3,33. In der Hauptvariante bleibt der Faktor für Deutschland fast
  gleich (2,20 ohne, 2,26 mit; das Optimum verteilt den Zubau dann etwas anders).
- **Anderes Wetter.** Windflauten sind über elf Länder seltener als über einem.
- **Mehr Speicher im Verbund.** Jedes Land bringt eine Woche seiner Last als Speicher mit.

Was dagegen wirkt: Frankreich, Tschechien, Belgien, die Niederlande und Polen decken heute nur 19
bis 31 % ihrer Last mit Erneuerbaren. Ohne Kernkraft und fossile Kraftwerke müssen sie
sehr viel bauen. Und die Grenzleistungen von 2025 begrenzen den Ausgleich spürbar: Die
Leitungen von Deutschland nach Tschechien und Polen laufen in der Hauptvariante 1300 bis 1600 Stunden
am Limit, die Kabel aus Norwegen und Schweden rund 1000 Stunden, Schweden nach Polen 2100 Stunden ([teil2_grenzen.csv](tabellen/teil2_grenzen.csv)).

Alle Varianten ([teil2_varianten.csv](tabellen/teil2_varianten.csv)):

| Variante | Faktor | Faktor DE | Wind + PV im Gebiet | übrig |
|---|---|---|---|---|
| gleicher Faktor, Kupferplatte | 3,49 | 3,49 | 1318 GW | 18 % |
| gleicher Faktor, Kupferplatte, Kernkraft der Nachbarn bleibt | 2,05 | 2,05 | 776 GW | 12 % |
| gleicher Faktor, Kupferplatte, Speicherwasser flexibel | 3,33 | 3,33 | 1257 GW | 14 % |
| gleicher Faktor, Kuppelleistungen, Speicherwasser flexibel | 5,13 | 5,13 | 1939 GW | 44 % |
| je Land, Kupferplatte, Speicherwasser flexibel | je Land | 2,05 | 1219 GW | 13 % |
| je Land, Kuppelleistungen | je Land | 2,20 | 1495 GW | 22 % |
| **je Land, Kuppelleistungen, Speicherwasser flexibel** | je Land | **2,26** | 1482 GW | 21 % |
| je Land, Kuppelleistungen, Speicherwasser flexibel, Kernkraft bleibt | je Land | 2,05 | 897 GW | 15 % |

„übrig“ ist der Anteil der Wind- und PV-Erzeugung, der abgeregelt wird oder im Speicher verloren
geht. Deutschland allein: 23 %.

## Teil 3: Oktober und November 2026

Nachtrag vom 01.12.2026 auf Rückfrage: Wie sähen Oktober und November 2026 aus, nur mit
Erneuerbaren, dem Park aus Teil 1 (467 GW Wind und PV), 8,9 TWh Batterie und 86 % Wirkungsgrad?

**Ergebnis: Es reicht knapp nicht.** Der Speicher ist am 1. Oktober voll (so wie in der
Jahresrechnung für 2025) und wird bis zum 12. November ganz leer gefahren. Am Vormittag des
12. November bleiben gut 9 Stunden lang bis zu 31 GW ungedeckt, zusammen 0,14 TWh. Der Faktor 2,70
statt 2,66 oder 9,1 statt 8,9 TWh Speicher hätten gereicht. Ende November steht der Speicher bei
36 % ([teil3_zusammenfassung.csv](tabellen/teil3_zusammenfassung.csv)).

| Kennzahl, 1.10. bis 30.11.2026 | Wert |
|---|---|
| Last | 82,7 TWh, Spitze 76,4 GW |
| Erneuerbare Ist (Park heute) | 43,1 TWh |
| Erneuerbare im Szenario | 89,9 TWh |
| Speicher laden / entladen | 13,2 / 16,6 TWh |
| höchste Ladeleistung | 93,9 GW |
| höchste Entladeleistung | 55,9 GW |
| Abregelung | 10,7 TWh |
| ungedeckt | 0,14 TWh in 37 Viertelstunden, bis 30,8 GW |
| nötig für diese zwei Monate | Faktor 2,70 oder 9,1 TWh Speicher |

Die Speicherleistung muss also etwa die Höhe der Last abdecken (56 GW entladen) und große
Wind- und Solarspitzen aufnehmen (94 GW laden). Das ist ein Mehrfaches der heutigen
Batterieleistung (rund 21 GW).

![Oktober und November 2026](grafiken/teil3_okt_nov.png)

Wind und PV sind hier mit dem Park aus Teil 1 hochgerechnet: je Technik mit Faktor × mittlere
Leistung 2025 / Leistung heute (PV × 2,19, Wind an Land × 2,42, Wind auf See × 2,16 auf die
Erzeugung 2026). Biomasse und Wasser bleiben wie gemessen, fossile Kraftwerke, Pumpspeicher und
Außenhandel fallen weg. Rechnung in Viertelstunden.

### Die zwei Wochen mit der wenigsten Wind- und Sonnenenergie

Gesucht sind die zwei 7-Tage-Fenster mit der geringsten Erzeugung aus Erneuerbaren
([teil3_detailwochen.csv](tabellen/teil3_detailwochen.csv), Tageswerte in
[teil3_tage.csv](tabellen/teil3_tage.csv)):

| Woche | Erneuerbare Szenario | Last | Deckung | Ladestand Anfang → Ende | Entladen, Spitze | ungedeckt |
|---|---|---|---|---|---|---|
| 06.11. bis 12.11. | 5,3 TWh | 10,0 TWh | 54 % | 56 % → 2 % | 4,7 TWh, 55,9 GW | 0,14 TWh |
| 28.10. bis 03.11. | 5,6 TWh | 9,3 TWh | 60 % | 100 % → 55 % | 3,8 TWh, 50,3 GW | 0 |

Die beiden Flauten folgen fast direkt aufeinander. Die erste leert den Speicher zur Hälfte,
dazwischen kommen nur ein paar Tage mit etwas Wind, und die zweite leert ihn ganz. Genau so ein
Ablauf bestimmt die Speichergröße: eine Woche Speicher hält eine Woche Flaute aus, aber nicht
zwei kurz hintereinander.

![Woche 1](grafiken/teil3_woche_1.png)

![Woche 2](grafiken/teil3_woche_2.png)

Einschränkungen wie oben, dazu: Die Daten der letzten Novembertage sind noch vorläufig. Der volle
Speicher am 1. Oktober ist eine Annahme (in der Rechnung für 2025 ist er Ende September voll),
ein Sommer mit wenig Sonne könnte ihn schon leerer übergeben. Austausch mit den Nachbarn
(Teil 2) ist hier nicht eingerechnet.

## Teil 4: Flexibles Biogas

Nachtrag vom 01.12.2026 auf Rückfrage: Was bringt es, wenn Biogasanlagen ihre Erzeugung
verschieben können, mit 2,5-fachem Überbau der Leistung und einem Gasspeicher für 2 Tage?

**Ergebnis: Übers Jahr gerechnet fast nichts, in einer knappen Flaute aber genau das fehlende
Stück.** Mit flexiblem Biogas sinkt der nötige Faktor für 2025 nur von 2,68 auf 2,67 (−0,7 %).
Für Oktober und November 2026 schließt das flexible Biogas dagegen die Lücke vom 12. November
vollständig: Mit dem Park aus Teil 1 bleibt keine Viertelstunde ungedeckt, selbst wenn der
Gasspeicher am 1. Oktober leer ist.

**Annahmen.** Das Gas fließt gleichmäßig zu, so viel wie die mittlere Biomasse-Erzeugung im
Zeitraum (2025: 4,1 GW bzw. 36,1 TWh, Oktober/November 2026: 4,0 GW). Gerechnet wird die ganze
Kategorie Biomasse von Energy-Charts, also auch feste Biomasse, als wäre sie Biogas. Die Anlagen
können bis zum 2,5-Fachen dieser Leistung fahren (10,3 GW bzw. 10,0 GW) oder ganz stillstehen.
Der Gasspeicher fasst 48 Stunden Zufluss (198 GWh bzw. 192 GWh). Ist er voll und die Anlage
steht, geht Gas verloren. Strom wird nicht in Gas zurückverwandelt. Batterie, Wirkungsgrad und
Kriterium wie in Teil 1. Gerechnet als lineares Programm, das den Einsatz von Batterie und Biogas
gemeinsam plant (vollständige Voraussicht).

### Jahr 2025

| Biogas | Leistung | Gasspeicher | Faktor | Wind + PV | Batterie laden / entladen max. |
|---|---|---|---|---|---|
| gleichmäßig, nicht verschiebbar (Kontrolle) | 4,1 GW | – | 2,684 | 471 GW | 109 / 59 GW |
| **2,5-fach, 2 Tage (Auftrag)** | 10,3 GW | 198 GWh | **2,666** | 468 GW | 108 / 61 GW |
| 2,5-fach, 1 Woche | 10,3 GW | 692 GWh | 2,642 | 464 GW | 103 / 63 GW |
| 4-fach, 2 Tage | 16,5 GW | 198 GWh | 2,666 | 468 GW | 108 / 59 GW |

([teil4_jahr.csv](tabellen/teil4_jahr.csv)). Zum Vergleich: Teil 1 rechnet mit dem gemessenen
Biomasse-Verlauf 2025 und kommt auf 2,661. Schon der gleichmäßige Zufluss ist etwas ungünstiger
(2,684), weil die Biomasse 2025 im Winter mehr erzeugt hat als im Sommer (Januar bis
März rund 4,5 GW, Juli 3,6 GW). Die Verschiebung um
zwei Tage holt das gerade wieder auf.

Warum so wenig? Biogas bringt keine zusätzliche Energie, es verschiebt nur. Die Batterie mit
8,9 TWh verschiebt bereits über Tage. Der Gasspeicher fasst 0,2 TWh, rund 2 % der Batterie. Den
Faktor bestimmt in 2025 eine wochenlange Durststrecke im Spätwinter, und dort hilft eine Reserve
von zwei Tagen kaum. Mehr Leistung (4-fach) bringt nichts mehr, ein größerer Gasspeicher
(1 Woche) etwas mehr (−1,6 % gegenüber der Kontrolle).

### Oktober und November 2026

Gleicher Zeitraum und gleicher Park wie in Teil 3, jetzt mit flexiblem Biogas
([teil4_okt_nov.csv](tabellen/teil4_okt_nov.csv)):

| Park | Biogas | ungedeckt | Batterie min. | Batterie Ende November |
|---|---|---|---|---|
| Teil 1 (Faktor 2,66), Biomasse wie gemessen (Teil 3) | Ist-Verlauf | 0,14 TWh, bis 31 GW | 0 % am 12.11. | 36 % |
| Teil 1 (Faktor 2,66), Gasspeicher am Start voll | 10 GW, 192 GWh | **0** | 1 % am 12.11. | 38 % |
| Teil 1 (Faktor 2,66), Gasspeicher am Start leer | 10 GW, 192 GWh | **0** | 1 % am 12.11. | 38 % |
| Teil 4 (Faktor 2,67), Gasspeicher am Start voll | 10 GW, 192 GWh | 0 | 1 % am 12.11. | 38,5 % |

In der Flaute vom 6. bis 12. November hält der Fahrplan das Gas zurück und fährt die Anlagen ab
dem 11. November auf volle 10 GW, bis der Gasspeicher leer ist. Diese rund 0,2 TWh am Ende der
Flaute sind genau das, was in Teil 3 gefehlt hat. Die Batterie muss dabei kaum weniger leisten:
bis gut 100 GW laden und bis 55 GW entladen (Teil 3: 94 bzw. 56 GW).

![Oktober und November 2026 mit flexiblem Biogas](grafiken/teil4_okt_nov.png)

![Schwächste Woche mit flexiblem Biogas](grafiken/teil4_woche_1.png)

Einschränkung: Der Fahrplan kennt das Wetter der ganzen zwei Monate im Voraus. Im echten Betrieb
müsste das Gas nach Prognose zurückgehalten werden; mit einer Prognose über einige Tage ist das
für eine Flaute wie im November machbar, aber nicht garantiert. Die Batterie selbst fährt in
Teil 3 ohne Voraussicht (laden bei Überschuss, entladen bei Bedarf), hier im gemeinsamen
Fahrplan mit Voraussicht. Die Zeitpunkte, an denen sie lädt, können sich deshalb leicht
unterscheiden.

## Daten und Methode

**Daten.** Energy-Charts `/public_power` je Land für 2025 (für Deutschland auch 2021 bis 2024 und
Oktober/November 2026 in Viertelstunden),
15-Minuten- bzw. Stundenwerte als Stundenmittel. Lücken bis 6 Stunden (Oktober/November 2026: Viertelstunden) sind linear in der
Zeit gefüllt und in [lauf.json](tabellen/lauf.json) gezählt (Ausnahme: die fast leere Reihe
Wind auf See in Norwegen, die praktisch null ist). Installierte Leistung aus `/installed_power`:
für 2025 das Mittel aus Ende 2024 und Ende 2025, „heute“ der letzte veröffentlichte Wert
(Deutschland: PV 121,7 GW, Wind an Land 72,5 GW, Wind auf See 11,7 GW). Kuppelleistungen aus
`/cbet`: höchster stündlicher kommerzieller Austausch 2025 je Grenze und Richtung, 22 Grenzen.

**Was skaliert wird.** PV, Wind an Land und Wind auf See jedes Landes mit dem Faktor f, Profil
wie 2025. Biomasse, Lauf- und Speicherwasser und Geothermie bleiben wie 2025. Fossile Kraftwerke,
Kernkraft (außer in der Variante „Kernkraft bleibt“, dort nur für die Nachbarn), Müll und
„Sonstige“ fallen weg. Pumpspeicher und vorhandene Batterien gehen im neuen Speicher auf.

**Speicher.** Energie = 168 Stunden × mittlere Last (Deutschland 53,2 GW, also 8,9 TWh; Gebiet
33,6 TWh, verteilt nach Last). Wirkungsgrad 86 % Netz zu Netz, je Richtung die Wurzel daraus.
Leistung unbegrenzt, die nötige Leistung wird ausgewiesen. Der Ladestand am Jahresende muss den
am Jahresanfang erreichen.

**Kriterium.** In keiner Stunde des Jahres bleibt Last ungedeckt. Gesucht ist der kleinste
Faktor.

**Rechnung.** Teil 1 und die Kupferplatte: Speicher lädt jeden Überschuss und deckt jede Lücke.
Bei unbegrenzter Leistung und einem Speicher ist das optimal. Der zyklische Startwert wird per
Bisektion gesucht, der Faktor ebenfalls (0,1 % genau). Die übrigen Varianten von Teil 2 sind ein
lineares Programm über alle 8760 Stunden (bis 745.000 Variablen, HiGHS). Als Kontrolle liefert
das lineare Programm für Deutschland allein denselben Faktor (2,660 gegenüber 2,661).

**Faktor je Land.** In den Varianten „je Land“ hat jedes Land einen eigenen Faktor (mindestens 1)
und muss übers Jahr mindestens seinen Verbrauch selbst erzeugen. Gesucht ist die kleinste
Wind- und PV-Erzeugung im ganzen Gebiet, die Antwort auf die Frage ist der Faktor für Deutschland
in diesem Optimum. Bei Kupferplatte ist die Verteilung auf die Länder nicht eindeutig (das
Ergebnis setzt dort z. B. Norwegen auf das 14-Fache), der Faktor für Deutschland liegt aber auf
seiner Untergrenze.

**Speicherwasser flexibel.** Monatsenergie genau wie 2025, Leistung bis zum Höchstwert 2025, innerhalb
des Monats frei verschiebbar.

## Grenzen

- **Ein Wetterjahr.** Das Ergebnis hängt stark vom Jahr ab (2,27 bis 3,33 für Deutschland). Ein
  Versorgungsziel bräuchte viele Jahre und eine Reserve für das schlechteste.
- **Last wie 2025.** Wärmepumpen, E-Autos und Elektrolyse würden die Last erhöhen und vor allem
  in den Winter verschieben, siehe [elektrifizierung-last](../elektrifizierung-last/README.md).
  Flexible Lasten würden dagegen helfen. Beides ist nicht enthalten.
- **Lineare Skalierung.** Neue Anlagen haben dasselbe Profil wie die alten. Neue Windräder
  haben höhere Volllaststunden, neue PV mehr Ost-West-Ausrichtung. Die 2025 schon abgeregelten
  Mengen fehlen in den Profilen, das macht den Faktor eher etwas zu hoch.
- **Netz innerhalb der Länder** ist eine Kupferplatte, Austausch ohne Verluste. Länder außerhalb
  des Gebiets (Italien, Spanien, Großbritannien, Baltikum) tauschen nichts aus.
- **Kuppelleistung** ist der höchste kommerzielle Stundenwert 2025, keine NTC-Angabe. Neue
  Leitungen sind nicht eingerechnet.
- **Speicherleistung unbegrenzt.** Die Ladespitze von 101 GW in Deutschland entsteht an wenigen
  Stunden mit viel PV. Eine kleinere Ladeleistung kostet nur wenig mehr Abregelung, das ist nicht
  durchgerechnet. Im linearen Programm sind Abregelung und Speicherverlust austauschbar,
  deshalb stehen dort nur ihre Summe und keine Lade- und Entladespitzen. Auch die Stunden am
  Limit je Grenze sind nur ein Hinweis, weil die Flüsse im Optimum nicht eindeutig sind.
- **Biogas (Teil 4)** ist die ganze Kategorie Biomasse mit gleichmäßigem Gaszufluss, ohne
  Mindestlaufzeiten, Wärmebindung oder Anfahrkosten. Der Fahrplan kennt das Wetter im Voraus.
- **Keine Kosten.** Gesucht ist der kleinste Faktor, nicht die günstigste Mischung aus Zubau,
  Speicher, Leitungen und Reservekraftwerken. Mit Wasserstoff als Langzeitspeicher oder
  Gaskraftwerken für die letzten Wochen sähe das Optimum anders aus.

## Quellen

- **Energy-Charts, Fraunhofer ISE** (`api.energy-charts.info`, `/public_power`,
  `/installed_power`, `/cbet`), CC BY 4.0 laut API-Dokumentation. Upstream für Deutschland
  Bundesnetzagentur | SMARD.de, für die Nachbarländer überwiegend die ENTSO-E
  Transparency Platform.
- **Batteriebestand 34 GWh, 21 GW:** Marktstammdatenregister, Stand 28.10.2026, aus
  [batteriespeicher-preiswirkung](../batteriespeicher-preiswirkung/README.md).

## Nachvollziehen

Aus dem Wurzelverzeichnis des Repositories. Die Rohdaten (etwa 70 MB) landen im Cache, nicht im
Repository. Der Lauf dauert etwa 17 Minuten auf 4 Kernen (die Netzmodelle laufen parallel).

```bash
uv run --no-project python -I docs/analysen/ee-vollversorgung-speicher/abruf.py --cache /tmp/eev
uv run --no-project --with pandas --with numpy --with scipy --with highspy \
    --with matplotlib --with pyyaml \
    python docs/analysen/ee-vollversorgung-speicher/auswertung.py --cache /tmp/eev
```

Das Skript schreibt alle Tabellen nach [tabellen/](tabellen/), die Grafiken nach
[grafiken/](grafiken/) und das Laufprotokoll nach [tabellen/lauf.json](tabellen/lauf.json).
