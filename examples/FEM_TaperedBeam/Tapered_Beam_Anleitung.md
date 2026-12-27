# Beispiel: Tapered Beam (verjüngter Balken mit Kraft, Moment und Schwerkraft)

![FEM-Ergebnisbild Tapered Beam](Tapered_Beam_fem_visual.png)

Beispiel 3 für das FEM-Plugin: ein **verjüngter Kastenstab** von 1200 mm
Länge, Breite 120 mm am festen Ende bis 60 mm am freien Ende, 25 mm dick.
Die aus dem Volumen/L gemessene effektive Fläche ist 2250 mm²; das Verhältnis
0.750 korrigiert die Biegeinertien konservativ. Werkstoff Stahl S355; Lasten:
**−800 N** quer, **−300000 N·mm** Moment um die Breitenachse und
**Schwerkraft**; Fixiert an Anfang i; 20 Stabelemente.

Dateien:

- `Tapered_Beam.byrd` – Modell mit gespeicherter Studie und Ergebnis
- `Tapered_Beam_fem_visual.byrd` – Modell mit `femvisual`-Ergebnisnetz und Farblegende
- `Tapered_Beam_fem.md`, `.json`, `.png` – Bericht, Daten, Diagramm
- `build_tapered_beam.py` – erzeugt das Beispiel headless und rechnet es

## Kurzpräsentation

| Punkt | Inhalt |
|---|---|
| Geometrie | 1200 mm lang, Breite 120 → 60 mm, Dicke 25 mm |
| Querschnitt | Außenmaße 120 × 25 mm, effektive Fläche 2250 mm², Verhältnis 0.750 |
| Werkstoff | Stahl S355 (E = 210000 MPa, fy = 355 MPa) |
| Lasten | Kraft −800 N lokal Y am Ende j; Moment −300000 N·mm lokal Z am Ende j; Schwerkraft Faktor 1 |
| Bedingung | Fixiert an Anfang i; 20 Stabelemente |
| Ergebnis | Durchbiegung **25,68 mm**, Moment **1135.289 N·m**, Spannung **121.097 MPa**, Ausnutzung **0.341 → ok** |

## In Blackbyrd nachvollziehen

1. `Tapered_Beam.byrd` öffnen, Teil **Tapered Beam** auswählen.
2. `femergebnis` zeigt die Werte; `femloesen` rechnet neu.
3. `femvisual` → Überhöhung 20, Original ausblenden (Enter); `zoomextents`.
   Ergebnis: 12 Farbbänder (blau/purple am freien Ende bis rot am festen Ende,
   121.10 MPa), Farblegende und Titel.
4. Eigene Studie: `femneu` → Stahl S355; `femkraft` → Ende j, Quer (Y), `-800`;
   `femmoment` → Ende j, Um die Breite (Z), `-300000`; `femschwerkraft` → `1`;
   `femfixiert` → `Anfang (i)`; `femnetz` → `20`; `femloesen`; `femvisual`.

Die Verjüngung wird über das effektive Flächenverhältnis 0.750 berücksichtigt;
Loch-Kerbwirkung und Nichtlinearitäten sind nicht enthalten. Details:
`docs/FEM.md`, Tutorial: `docs/FEM_TUTORIAL.md`.
