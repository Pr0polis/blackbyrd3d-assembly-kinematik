# FEM-Berechnung – Simple Beam

Stand: 2026-12-27T10:32:05  
Rechenkern: PyniteFEA 3.4 (MIT, 3D frame)  

## Modell / Geometrie

- Spannweite zwischen den Enden: **1000.00 mm**
- Querschnitt (Außenmaße): **100.00 × 20.00 mm**
- Volumen: 2000000.00 mm³
- Effektive Querschnittsfläche aus Volumen/L: 2000.00 mm² (Außenfläche 2000.00 mm², Verhältnis 1.000)
- Erkannte Löcher: 0
- Endpunkte aus Lochmitte: []
- Werkstoff: Stahl S235 (E=210000 MPa, nu=0.30, fy=235 MPa, Dichte=7850 kg/m^3)
- Vernetzung: 20 Stabelemente

## Lasten und Bedingungen

### Lasten
- 1: Kraft -1000.00 N, lokal Y, Angriffspunkt j

### Bedingungen
- 1: Fixiert an Anfang (i); feste DOFs: DX, DY, DZ, RX, RY, RZ

## Ergebnisse

- max. Durchbiegung quer zur Platte (Y): **23.810 mm**
- max. Durchbiegung in der Ebene (Z): **0.000 mm**
- max. Längsverschiebung (X): 0.0000 mm
- max. |Moment| um die Breitenachse (Mz, Biegung quer): **1000.000 N·m** (1000000 N·mm)
- max. |Moment| um die Dickenachse (My, Biegung in Ebene): 0.000 N·m
- max. Querkraft Fy: 1000.00 N; Fz: 0.00 N
- max. Axialkraft: 0.00 N
- max. Biegespannung um Breite (quer): 150.000 MPa
- max. Biegespannung um Dicke (in Ebene): 0.000 MPa
- max. Axialspannung: 0.000 MPa
- konservative max. Normalspannung (Zug + beide Biegungen): **150.000 MPa**
- max. Schätzschubspannung (1.5·V/A): 0.750 MPa
- Streckgrenze fy = 235 MPa; Ausnutzung = 0.638
- Nachweis: **ok** (sigma_max / fy = 0.638)

### Auflagerreaktionen

- N0: FX=0.00 N, FY=1000.00 N, FZ=0.00 N; MX=0.000 N·m, MY=0.000 N·m, MZ=1000.000 N·m

## Hinweise

- 3D-Stab-/Rahmenmodell (Pynite, MIT). Es löst die Außenmaße als dünnwandigen Rechteckquerschnitt; die Fläche wird über das aus der Geometrie gemessene Volumen/L effektiv korrigiert.
- Loch-Kerbwirkung, Kontakt und nichtlineare Effekte sind nicht enthalten.
- Einheiten: mm, N, MPa (N/mm²), N·mm, rad.
