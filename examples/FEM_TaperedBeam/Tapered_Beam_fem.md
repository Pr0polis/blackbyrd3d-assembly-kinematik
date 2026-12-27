# FEM-Berechnung – Tapered Beam

Stand: 2026-12-27T20:22:25  
Rechenkern: PyniteFEA 3.4 (MIT, 3D frame)  

## Modell / Geometrie

- Spannweite zwischen den Enden: **1200,00 mm**
- Querschnitt (Außenmaße): **120,00 × 25,00 mm**
- Volumen: 2700000.00 mm³
- Effektive Querschnittsfläche aus Volumen/L: 2250.00 mm² (Außenfläche 3000.00 mm², Verhältnis 0.750)
- Erkannte Löcher: 0
- Endpunkte aus Lochmitte: []
- Werkstoff: Stahl S355 (E=210000 MPa, nu=0.30, fy=355 MPa, Dichte=7850 kg/m^3)
- Vernetzung: 20 Stabelemente

## Lasten und Bedingungen

### Lasten
- 1: Kraft -800.00 N, lokal Y, Angriffspunkt j
- 2: Moment -300000.00 N·mm, lokal Z, Angriffspunkt j
- 3: Schwerkraft (Erdgravitation, Faktor 1.000, Richtung global -Z)

### Bedingungen
- 1: Fixiert an Anfang (i); feste DOFs: DX, DY, DZ, RX, RY, RZ

## Ergebnisse

- max. Durchbiegung quer zur Platte (Y): **25,68 mm**
- max. Durchbiegung in der Ebene (Z): **0,00 mm**
- max. Längsverschiebung (X): 0,00 mm
- max. |Moment| um die Breitenachse (Mz, Biegung quer): **1135.289 N·m** (1135289 N·mm)
- max. |Moment| um die Dickenachse (My, Biegung in Ebene): 0.000 N·m
- max. Querkraft Fy: 800.00 N; Fz: 0.00 N
- max. Axialkraft: 0.00 N
- max. Biegespannung um Breite (quer): 121.097 MPa
- max. Biegespannung um Dicke (in Ebene): 0.000 MPa
- max. Axialspannung: 0.000 MPa
- konservative max. Normalspannung (Zug + beide Biegungen): **121.097 MPa**
- max. Schätzschubspannung (1.5·V/A): 0.400 MPa
- Streckgrenze fy = 355 MPa; Ausnutzung = 0.341
- Nachweis: **ok** (sigma_max / fy = 0.341)

### Auflagerreaktionen

- N0: FX=0.00 N, FY=592.15 N, FZ=0.00 N; MX=0.000 N·m, MY=0.000 N·m, MZ=1135.289 N·m

## Hinweise

- 3D-Stab-/Rahmenmodell (Pynite, MIT). Es löst die Außenmaße als dünnwandigen Rechteckquerschnitt; die Fläche wird über das aus der Geometrie gemessene Volumen/L effektiv korrigiert.
- Loch-Kerbwirkung, Kontakt und nichtlineare Effekte sind nicht enthalten.
- Einheiten: mm, N, MPa (N/mm²), N·mm, rad.
