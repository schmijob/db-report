# Krankenquote und Bradford in Excel

[`krankenquote_bradford.sql`](krankenquote_bradford.sql) ist eine lesende
MariaDB-Abfrage für db-workbench und Excel Power Query. Sie verwendet die letzten
365 abgeschlossenen Tage relativ zu `CURDATE()`. Die Spalte `name` stammt aus
`vp_personal_u.name`.

Berücksichtigt werden Personen aus `vp_personal_u` mit `eg <> 'ZAK'` und
Beschäftigung im Berichtsfenster. Solltage sind Kalendertage mit `arbeitstag = 1`
innerhalb der aktuellen Beschäftigungsgrenzen. Aktuelle EG und Stammdaten werden
auch für vergangene Tage verwendet; Teilzeit wird nicht gewichtet.
Krankentage stammen aus `vp_buchungen.anwesenheit IN ('Lfz','KG')` und zählen je
Person und Solltag einmal, unabhängig von der Zahl der Schichten.

Die Fallzahl ist eine Heuristik aus `tbl_uebertrag_aenderungen_fehlzeiten`:
Änderungen werden zuerst je Person, Fehlzeitcode und Gültigkeitszeitraum
aufgelöst. Die neueste Revision entscheidet, ob dieser Zeitraum storniert ist;
bei gleichem Änderungszeitpunkt hat eine Löschung Vorrang. Eine Löschung
entfernt keine andere, weiterhin gültige Meldung für dieselben Tage. Wie in der
Fehlzeiten-Pipeline werden nur Codes aus `tbl_abwesenheitsgrund` berücksichtigt;
leere oder unbekannte Werte verdrängen keine gültigen Meldungen. Anschließend
gewinnt je Krankentag die neueste verbliebene Fehlzeit. Verbliebene überlappende
Gültigkeitszeiträume zählen gemeinsam; direkt angrenzende Zeiträume getrennt.
Ohne passende Zuordnung zählt ein zusammenhängender Lauf von Krankentagen als
ein Fall. Wochenenden und Feiertage überbrücken diesen Lauf; ein Solltag ohne
Krankbuchung unterbricht ihn. Fälle zählen bei mindestens einem Krankentag im
Fenster; nur Krankentage im Fenster gehen in `Fälle² × Krankentage` ein.
`tage_ohne_historie` zählt nicht zugeordnete Krankentage; Protokollsätze können
dabei vorhanden, aber storniert oder widersprüchlich sein.

Das Dashboard erzeugen (Excel Desktop und Python-Paket `pywin32` erforderlich):

```powershell
python tools/build_krankenquote_dashboard.py --template C:/db-report/consumers/Vorlage.xlsx --output C:/db-report/consumers/Krankenquote_Bradford_Dashboard.xlsx
```

Der Generator übernimmt ODBC-Verbindung und Vertraulichkeitslabel der Vorlage,
lädt die Abfrage mit den lokal eingerichteten Excel-Anmeldedaten und erstellt
Dashboard, vollständige Mitarbeiterliste und Bedienhinweise. Aktualisierung in
Excel über **Daten > Alle aktualisieren**.
Arbeitsmappe und Produktionsausgaben gehören nicht ins Git-Repository.

Die Top 10 enthalten ausschließlich am Serverdatum aktuell Beschäftigte
(`CURDATE() BETWEEN beginn AND ende`), bei allen drei Sortierungen. Ausgeschiedene
bleiben Teil der vollständigen Liste und der Gesamtkennzahlen im Berichtsfenster.
Der Boxplot zeigt je Fallzahl Q1 bis Q3, den Median und Minimum/Maximum als
Whisker; orange Punkte markieren die ausgewählten Top 10. Hilfsformeln und
Diagramm aktualisieren sich mit der Abfrage und der Sortierauswahl.
Top-10-Punkte mit gleicher Fallzahl und höchstens fünf Krankentagen Abstand
zum nächsten Punkt erhalten eine gemeinsame Rangbeschriftung, etwa `1, 2`.
Die Punkte und ihre Werte bleiben dabei erhalten.

Die synthetischen SQL-Prüffälle laufen lesend über das konfigurierte
db-workbench-PROD-Profil, ohne Datenbankobjekte oder Produktionsdaten zu verwenden:

```powershell
python tools/test_krankenquote_bradford.py
```

Die Fälle prüfen Überlappung, angrenzende Meldungen, fehlende Historie,
Wochenendüberbrückung, Löschung, Ersatz durch Urlaub, Verkürzung sowie null
Krankentage; außerdem Schichtdubletten und Bradford-Berechnung. Regressionen
prüfen die Löschung eines älteren überlappenden Zeitraums und leere Änderungen.
