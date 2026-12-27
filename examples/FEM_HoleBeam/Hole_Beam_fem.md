# FEM-Berechnung – Hole Beam

Stand: 2026-12-27T20:22:21  
Rechenkern: PyniteFEA 3.4 (MIT, 3D frame)  

## Modell / Geometrie

- Spannweite zwischen den Enden: **800,00 mm**
- Querschnitt (Außenmaße): **100,00 × 20,00 mm**
- Volumen: 1921460.18 mm³
- Effektive Querschnittsfläche aus Volumen/L: 2401.83 mm² (Außenfläche 2000.00 mm², Verhältnis 1.000)
- Erkannte Löcher: 2
- Endpunkte aus Lochmitte: [[100,00, 50,00, 10,00], [900,00, 50,00, 10,00]]
- Werkstoff: Stahl S235 (E=210000 MPa, nu=0.30, fy=235 MPa, Dichte=7850 kg/m^3)
- Vernetzung: 20 Stabelemente

## Lasten und Bedingungen

### Lasten
- 1: Druckkraft -0.0200 MPa = N/mm² normal zur Platte (lokal Y); Linienlast = p × Breite (in der Lösung: -0.0200 × b N/mm)
- 2: Schwerkraft (Erdgravitation, Faktor 1.000, Richtung global -Z)

### Bedingungen
- 1: Fixiert an Anfang (i); feste DOFs: DX, DY, DZ, RX, RY, RZ

## Ergebnisse

- max. Durchbiegung quer zur Platte (Y): **7,99 mm**
- max. Durchbiegung in der Ebene (Z): **0,00 mm**
- max. Längsverschiebung (X): 0,00 mm
- max. |Moment| um die Breitenachse (Mz, Biegung quer): **699.167 N·m** (699167 N·mm)
- max. |Moment| um die Dickenachse (My, Biegung in Ebene): 0.000 N·m
- max. Querkraft Fy: 1747.92 N; Fz: 0.00 N
- max. Axialkraft: 0.00 N
- max. Biegespannung um Breite (quer): 104.875 MPa
- max. Biegespannung um Dicke (in Ebene): 0.000 MPa
- max. Axialspannung: 0.000 MPa
- konservative max. Normalspannung (Zug + beide Biegungen): **104.875 MPa**
- max. Schätzschubspannung (1.5·V/A): 1.311 MPa
- Streckgrenze fy = 235 MPa; Ausnutzung = 0.446
- Nachweis: **ok** (sigma_max / fy = 0.446)

### Auflagerreaktionen

- N0: FX=0.00 N, FY=1747.92 N, FZ=0.00 N; MX=0.000 N·m, MY=0.000 N·m, MZ=699.167 N·m

## Hinweise

- 3D-Stab-/Rahmenmodell (Pynite, MIT). Es löst die Außenmaße als dünnwandigen Rechteckquerschnitt; die Fläche wird über das aus der Geometrie gemessene Volumen/L effektiv korrigiert.
- Loch-Kerbwirkung, Kontakt und nichtlineare Effekte sind nicht enthalten.
- Einheiten: mm, N, MPa (N/mm²), N·mm, rad.
