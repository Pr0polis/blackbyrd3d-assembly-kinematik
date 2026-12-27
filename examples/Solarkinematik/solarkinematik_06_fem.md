# FEM-Berechnung – solarkinematik 06

Stand: 2026-12-27T07:44:15  
Rechenkern: PyniteFEA 3.4 (MIT, 3D frame)  

## Modell / Geometrie

- Spannweite zwischen den Enden: **920.00 mm**
- Querschnitt (Außenmaße): **100.00 × 20.00 mm**
- Volumen: 1800000.00 mm³
- Effektive Querschnittsfläche aus Volumen/L: 1956.52 mm² (Außenfläche 2000.02 mm², Verhältnis 0.978)
- Erkannte Löcher: 4
- Endpunkte aus Lochmitte: [[57.86399465644459, 558.8873584198133, 830.9126530983226], [-697.9108850268607, 509.20937036523185, 308.67091908761836]]
- Werkstoff: Stahl S235 (E=210000 MPa, nu=0.30, fy=235 MPa, Dichte=7850 kg/m^3)
- Vernetzung: 20 Stabelemente

## Lasten und Bedingungen

### Lasten
- 1: Kraft -1000.00 N, lokal Y, Angriffspunkt j

### Bedingungen
- 1: Fixiert an Anfang (i); feste DOFs: DX, DY, DZ, RX, RY, RZ

## Ergebnisse

- max. Durchbiegung quer zur Platte (Y): **18.952 mm**
- max. Durchbiegung in der Ebene (Z): **0.000 mm**
- max. Längsverschiebung (X): 0.0000 mm
- max. |Moment| um die Breitenachse (Mz, Biegung quer): **920.000 N·m** (920000 N·mm)
- max. |Moment| um die Dickenachse (My, Biegung in Ebene): 0.000 N·m
- max. Querkraft Fy: 1000.00 N; Fz: 0.00 N
- max. Axialkraft: 0.00 N
- max. Biegespannung um Breite (quer): 141.065 MPa
- max. Biegespannung um Dicke (in Ebene): 0.000 MPa
- max. Axialspannung: 0.000 MPa
- konservative max. Normalspannung (Zug + beide Biegungen): **141.065 MPa**
- max. Schätzschubspannung (1.5·V/A): 0.750 MPa
- Streckgrenze fy = 235 MPa; Ausnutzung = 0.600
- Nachweis: **ok** (sigma_max / fy = 0.600)

### Auflagerreaktionen

- N0: FX=0.00 N, FY=1000.00 N, FZ=0.00 N; MX=0.000 N·m, MY=0.000 N·m, MZ=920.000 N·m

## Hinweise

- 3D-Stab-/Rahmenmodell (Pynite, MIT). Es löst die Außenmaße als dünnwandigen Rechteckquerschnitt; die Fläche wird über das aus der Geometrie gemessene Volumen/L effektiv korrigiert.
- Loch-Kerbwirkung, Kontakt und nichtlineare Effekte sind nicht enthalten.
- Einheiten: mm, N, MPa (N/mm²), N·mm, rad.
