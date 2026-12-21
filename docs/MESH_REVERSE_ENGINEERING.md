# Mesh-Analyse und Flächenrückführung

## Ziel

Das Plugin `meshreverse.py` ergänzt Blackbyrd3D um zwei Prüfwerkzeuge für
STL- und andere native Mesh-Objekte. Es arbeitet mit der vorhandenen
Blackbyrd-Geometrie-Engine und lässt die Assembly-/Kinematik-Befehle
(`asm...`) vollständig unberührt.

Wichtig: Die eigentliche Rekonstruktion übernimmt weiterhin der native
Blackbyrd-Befehl `meshtobrep`. Dieser kann planare Dreiecke zu Flächen
zusammenfassen und bei geeigneter Geometrie auch runde Bereiche als
analytische Zylinder-, Kegel-, Kugel- und Torusflächen rekonstruieren.
Das Plugin ergänzt davor und danach nachvollziehbare Prüfungen.

## Befehlsfolge

### 1. Mesh untersuchen — `meshreport`

1. STL-Datei in Blackbyrd3D importieren.
2. Befehl `meshreport` starten.
3. Das Mesh auswählen und bestätigen.
4. Den Bericht prüfen.

Der Bericht nennt:
- verschweißte Eckpunkte und Dreiecke,
- eindeutige Kanten,
- offene Randkanten,
- nicht-mannigfaltige Kanten,
- degenerierte Dreiecke,
- Oberfläche und eingeschlossenes Volumen (Betrag).

Eine geschlossene, manifold Mesh-Topologie ist eine gute Voraussetzung für
einen Solid. Offene Randkanten deuten auf Löcher oder offene Bereiche hin.
Nicht-mannigfaltige Kanten bedeuten, dass mehr als zwei Dreiecke dieselbe
Kante benutzen; solche Bereiche müssen vor einer zuverlässigen Solidbildung
untersucht werden.

### 2. In BREP umwandeln — `meshtobrep`

1. Das zu konvertierende Mesh auswählen.
2. `meshtobrep` starten.
3. Für `MergeFaces` normalerweise `Yes` verwenden.
4. Die Konvertierung abschließen lassen.

Bei `MergeFaces=Yes` versucht Blackbyrd, koplanare Dreiecke zu einer
planaren Fläche zusammenzufassen und geeignete runde Bereiche als echte
analytische Flächen zu rekonstruieren. Ein geschlossenes Mesh kann dabei
zu einem Solid werden. Das Ergebnis hängt von Auflösung, Rauschen,
Triangulierung und tatsächlicher Geometrie ab.

### 3. Ergebnis kontrollieren — `meshfaces`

1. Das konvertierte BREP-Objekt auswählen.
2. `meshfaces` starten.
3. Die Flächenliste prüfen.

Der Bericht zählt Ebenen, Zylinder, Kegel, Kugeln, Torusflächen,
NURBS-/Bezier-Freiformflächen und sonstige Flächentypen. Ein BREP-Ergebnis
besteht aus CAD-Flächen und nicht mehr aus einzelnen STL-Dreiecken. Es kann
aber weiterhin aus vielen kleinen Flächen bestehen, wenn keine größere
analytische Fläche sicher erkannt wurde.

## Was diese erste Plugin-Stufe leistet

- Mesh-Topologie vor der Konvertierung sichtbar machen.
- Problemstellen wie offene oder nicht-mannigfaltige Kanten melden.
- Flächentypen nach der Konvertierung quantifizieren.
- Den vorhandenen nativen `meshtobrep`-Befehl unverändert nutzen.

## Was sie noch nicht leistet

Diese Stufe ist noch kein eigenständiger, interaktiver Flächen-Fitter.
Sie repariert keine Mesh-Löcher, segmentiert keine beliebigen Regionen
manuell und erzeugt keine frei parametrisierbaren NURBS-Patches aus
beliebigen Scan-Daten. Solche Funktionen benötigen eigene Algorithmen,
Toleranzdialoge, Vorschau und Regressionstests.

Eine STL enthält nur eine triangulierte Näherung der Oberfläche. Sie enthält
nicht die ursprünglichen CAD-Features, Skizzen oder Konstruktionsabsichten.
Daher ist eine exakte Wiederherstellung nur dort möglich, wo die
Geometrieerkennung eine passende Grundfläche zuverlässig findet. Bei
verrauschten Scans oder organischen Freiformen ist eine Näherung zu erwarten.

## Installation

Die Datei `plugins/meshreverse.py` zusammen mit den vorhandenen Plugin-
Dateien nach `%USERPROFILE%\.blackbyrd3d\plugins\` kopieren und
Blackbyrd3D neu starten. Danach sollten `meshreport` und `meshfaces`
als Befehle verfügbar sein. `meshtobrep` bleibt ein nativer Blackbyrd-Befehl.
