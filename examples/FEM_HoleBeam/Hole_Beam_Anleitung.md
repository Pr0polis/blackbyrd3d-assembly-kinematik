# Beispiel: Hole Beam (Loch-Balken mit Druckkraft und Schwerkraft)

![FEM-Ergebnisbild Hole Beam](Hole_Beam_fem_visual.png)

Beispiel 2 für das FEM-Plugin: ein 1000 × 100 × 20 mm Kastenstab mit **zwei
R25-Endlöchern** bei x = 100 und x = 900 mm. Das Plugin erkennt die beiden
Löcher als Stab-Endpunkte und rechnet von Lochmitte zu Lochmitte, also mit
**L = 800 mm**. Lasten: Druckkraft **−0.02 MPa** (= N/mm², Linienlast −2 N/mm
bei Breite 100 mm) und **Schwerkraft** (Faktor 1). Werkstoff Stahl S235.

Dateien:

- `Hole_Beam.byrd` – Modell mit gespeicherter Studie (`fem.study`) und Ergebnis (`fem.result`)
- `Hole_Beam_fem_visual.byrd` – Modell mit `femvisual`-Ergebnisnetz und Farblegende
- `Hole_Beam_fem.md`, `.json`, `.png` – Bericht, Daten, Diagramm
- `build_hole_beam.py` – erzeugt das Beispiel headless und rechnet es

## Kurzpräsentation

| Punkt | Inhalt |
|---|---|
| Geometrie | 1000 × 100 × 20 mm, zwei Löcher R25 bei x = 100 / 900 mm |
| FEM-Spannweite | **800,00 mm** (Lochmitte zu Lochmitte) |
| Querschnitt | b × h = 100 × 20 mm, effektive Fläche 2401.83 mm², Verhältnis 1.000 |
| Werkstoff | Stahl S235 (E = 210000 MPa, fy = 235 MPa) |
| Lasten | Druckkraft −0.02 MPa normal zur Platte; Schwerkraft Faktor 1 |
| Bedingung | Fixiert an Anfang i; 20 Stabelemente |
| Ergebnis | Durchbiegung **7,99 mm**, Moment **699.167 N·m**, Spannung **104.875 MPa**, Ausnutzung **0.446 → ok** |

## In Blackbyrd nachvollziehen

1. `Hole_Beam.byrd` öffnen, Teil **Hole Beam** auswählen.
2. `femergebnis` zeigt die Werte; `femloesen` rechnet neu.
3. `femvisual` → Überhöhung 20, Original ausblenden (Enter); `zoomextents`.
   Ergebnis: 12 Farbbänder von blau/purple (freies Ende) bis rot (festes Ende,
   104.88 MPa), Farblegende und Titel.
4. Für eine eigene Studie: `femneu` → Stahl S235; `femdruckkraft` → `-0.02`;
   `femschwerkraft` → `1`; `femfixiert` → `Anfang (i)`; `femnetz` → `20`;
   `femloesen`; `femvisual`.

Die Loch-Kerbwirkung ist im Stabideal nicht enthalten; die Endpunkte kommen
aus den erkannten Lochmitten. Details: `docs/FEM.md`, Tutorial:
`docs/FEM_TUTORIAL.md`.
