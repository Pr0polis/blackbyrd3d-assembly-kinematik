# Änderungen

## 0.2.0 (27.12.2026)

FEM-Plugin (PyniteFEA 3.4.0, MIT) ergänzt.

- Neue Plugin-Dateien `plugins/fem.py`, `plugins/_femcore.py`,
  `plugins/fem_deps.py` und `plugins/fem_libs/` (cp312-Wheels für die
  PyInstaller-App: PyniteFEA, scipy, matplotlib, numpy, prettytable, plistlib u. a.).
- Befehle nach dem Vorbild der Solid Edge Simulation-Ribbon: `femneu`,
  `femstoff`, `femdef`, `femlast`/`femkraft`/`femdruckkraft`/`femmoment`/
  `femverschiebung`/`femtraglast`/`femschwerkraft`, `fembedingung`/
  `femfixiert`/`femkeinetranslation`/`femgleitend`/`femzylindrisch`/
  `fembenutzerdefiniert`/`femdrehfixierung`, `femnetz`, `femloesen`,
  `femergebnis`, `feminfo`, `femliste`, `femclear`; Plugins-Menüeinträge.
- Geometrieanalyse aus dem aktuellen Blackbyrd-Solid: PCA-Achsen, Außenmaße,
  Effektivfläche aus Volumen/L, Endlöcher als Stab-Endpunkte (Lochmitte zu
  Lochmitte).
- 3D-Stab-/Rahmenmodell mit 20 Stabelementen (einstellbar), Materialpresets
  (Stahl S235/S355, Aluminium 6061-T6/6060, Beton C20/25, Benutzerdefiniert),
  Lasten und Bedingungen; Ergebnisse als `fem.result` im user_text und als
  JSON/Markdown/PNG unter `~/Documents/FEM_blackbyrd`.
- Live-Test in Blackbyrd3D 0.23.0 (PyInstaller, Python 3.12) an
  `solarkinematik 06`: 920 mm Lochmitte-Spannweite, 100 × 20 mm Querschnitt,
  18.952 mm Durchbiegung, 920.000 N·m Moment, 141.065 MPa Biegespannung,
  Ausnutzung 0.600 gegen fy = 235 MPa.
- Dokumentation `docs/FEM.md`, Installationsskript kopiert `fem_libs` mit.
- Beispiel `examples/Solarkinematik/` hinzugefügt: `solarkinematik_kinematik_fem.byrd`
  (Kinematik + gespeicherte FEM-Studie/Ergebnis an `solarkinematik 06`),
  `solarkinematik.step`, Screenshot und FEM-Berichte; Anleitung in
  `Solarkinematik_Anleitung.md`.
- Einfaches FEM-Beweisbeispiel `examples/FEM_SimpleBeam/` hinzugefügt:
  `Simple_Beam.byrd` (1000 × 100 × 20 mm, Stahl S235, −1000 N quer, Fixiert an
  i), Berichte, Diagramm und `build_simple_beam.py`; analytischer Vergleich
  ergibt relativen Fehler ~1.487e-12 (Durchbiegung 23.809524 mm, Moment 1000 N·m,
  Spannung 150 MPa, Ausnutzung 0.638298).

## 0.1.0 (15.12.2026)

Erster dokumentierter Stand.

- Aufteilung in `assembly.py` (Verbauen), `kinematik.py` (Kinematik) und die
  Bibliotheken `_asmmath.py` (Rechenkern) und `_asmcore.py` (Szenenhilfen).
- Min/Max-Grenzen für Dreh- und Schiebegelenke: `asmstop`, `asmoff`, `asmon`,
  `asmfree`, `asmlimit`. Erzwingen in `asmcarry` und `asmdrive`; Gleiten an der
  Grenze durch Aktivmengen-Verfahren; Rückkehr von außerhalb liegenden Stellungen
  ist erlaubt.
- Zuordnung gespeicherter Grenzen auch dann, wenn Glieder in Totpunkten
  verschmelzen (Teilmengen der UID-Listen).
- `asmreset` und `asmhome` (Ausgangslage); Meldung, wenn danach ein Gelenk
  außerhalb seiner Grenzen steht.
- Statuszeile von `asmcarry` mit Status je Schritt und Anschlägen.
- Offline-Tests für den Rechenkern.
- MIT-Lizenz, Beispielmodell (Baggerarm), Dokumentation (README, Architektur,
  SpaceMouse-Hook, Weiterarbeit mit KI).
- Getestet mit Blackbyrd3D 0.17.0 (Python 3.12.10, PySide6 6.12.1, OpenCASCADE
  7.9.3.1.1, Windows 11).
