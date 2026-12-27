# Beispiel: Solarkinematik (Solarpanel-Kinematik)

![Solarkinematik](solarkinematik.png)

Ein Beispiel für das Assembly-/Kinematik-Plugin und das FEM-Plugin. Das
Modell besteht aus einem Grundgestell, mehreren Scheren-/Lenkerteilen und
zwei Kinematik-Seiten (gespiegelte Ausführung). Es ist als `.byrd`-Datei
fertig vergebaut, zusätzlich liegt der CAD-Austausch als STEP bei.

Dateien in diesem Ordner:

- `solarkinematik_kinematik_fem.byrd` – fertiges Blackbyrd-Modell mit
  Kinematik-Gelenken **und** gespeicherter FEM-Berechnung am Teil
  `solarkinematik 06`
- `solarkinematik.step` – CAD-Austausch (Solid Edge / STEP)
- `solarkinematik.png` – Ansicht des Modells aus Blackbyrd3D
- `solarkinematik_06_fem.md`, `.json`, `.png` – gespeichertes FEM-Ergebnis
  (Markdown-Bericht, JSON-Daten, Diagramm)

## 1. Kinematik ausprobieren

1. Plugins installieren (siehe Haupt-README), Blackbyrd3D starten.
2. `solarkinematik_kinematik_fem.byrd` öffnen.
3. `asmskel` eingeben: das Skelett zeigt die Glieder, Gelenke und
   Freiheitsgrade der aktuellen Stellung.
4. `asmdrive` wählen und einen Antrieb in Schritten fahren; mit `asmreset`
   zurück zur Ausgangslage, mit `asmhome` die aktuelle Lage als neu festlegen.
5. `asmlimit` zeigt gesetzte Grenzen; `asmoff`/`asmon` schalten sie ab/an.

Die gespeicherten Gelenke sind in der `.byrd`-Datei enthalten (14 Gelenke,
zwei Seiten: Grundgestell und gespiegelte Kinematik). Die Teilenamen im
Modell lauten `solarkinematik 01` … `solarkinematik 06` sowie `Solid 01` …
`Solid 05` für die gespiegelten Teile.

## 2. FEM ausprobieren

Das Teil **`solarkinematik 06`** ist ein geschwungener Scheren-/Verbindungs-
Querschnitt (rundes Ende, vier Löcher R25). Es enthält bereits eine
gespeicherte FEM-Studie und ein Ergebnis:

1. Teil `solarkinematik 06` auswählen.
2. `feminfo` zeigt Geometrie und Einstellungen; `femergebnis` zeigt die
   gespeicherte Lösung.
3. Mit `femloesen` neu rechnen (PyniteFEA, MIT, 3D-Stab/Rahmen).
4. Mit `femclear` die FEM-Daten entfernen und mit `femneu`, `femfixiert`,
   `femkraft`, `femnetz` eine eigene Studie beginnen.

Gespeicherte Einstellungen (Stand 27.12.2026):

- Werkstoff: **Stahl S235** (E = 210000 MPa, fy = 235 MPa, Dichte 7850 kg/m³)
- Spannweite: **920.00 mm** (Lochmitte zu Lochmitte; die äußersten Endlöcher
  werden als Stab-Endpunkte erkannt)
- Querschnitt (Außenmaße): **100 × 20 mm**, effektive Fläche aus Volumen/L:
  **1956.52 mm²** (Verhältnis 0.978)
- Vernetzung: **20 Stabelemente**
- Bedingung: **Fixiert** an Anfang `i`
- Last: **−1000 N**, lokal **Y** (quer zur Platte), Ende `j`

Ergebnis (gespeichert):

- max. Durchbiegung quer (Y): **18.952 mm**
- max. |Moment| Mz: **920.000 N·m** (920000 N·mm)
- max. Biegespannung: **141.065 MPa**
- Ausnutzung gegen fy = 235 MPa: **0.600 → ok**

Die Berechnung ist ein linear-elastisches 3D-Stab-/Rahmenideal; Loch-
Kerbwirkung, Kontakt und Nichtlinearitäten sind nicht enthalten. Details und
alle FEM-Befehle stehen in `docs/FEM.md`.

## 3. Hinweise

- Die in `solarkinematik_06_fem.json` gespeicherten Dateipfade sind relativ zu
  diesem Ordner (`examples/Solarkinematik/...`); `femloesen` schreibt neue
  Berichte standardmäßig unter `~/Documents/FEM_blackbyrd`.
- Die FEM-Daten hängen als `user_text` am Teil (`fem.study`, `fem.result`,
  `fem.report`), gehen mit dem Dokument durch Undo/Speichern und bleiben
  erhalten, wenn das Plugin fehlt.
- Das Modell ist ein Beispiel; es kann in Blackbyrd3D frei weiterbearbeitet,
  bewegt und erneut berechnet werden.
