# FEM-Plugin für Blackbyrd3D

Open-Source-FEM-Berechnung für ausgewählte Blackbyrd3D-Solids, mit Befehlen und
deutschen Bezeichnungen nach dem Vorbild der **Simulation-Ribbon von Solid Edge**
(Neue Berechnung, Kraft, Druckkraft, Moment, Verschiebung, Tragende Last,
Schwerkraft, Bedingungen, Vernetzung, Berechnen, Ergebnisse).

**Lizenz:** MIT. Solid Edge dient nur als Bedienungsvorbild und ist proprietär;
der Rechenkern **PyniteFEA 3.4.0** ist MIT-lizenziert. Blackbyrd3D selbst ist
MIT-lizenziert.

**Dokumentationsregel:** Alle Längen in **mm** werden in Berichten und
Dokumentation mit **2 Nachkommastellen und Komma** angezeigt (z. B.
`23,81 mm`); die Berechnung selbst und die JSON-Arrays bleiben vollpräzise.

**Stand:** Version 0.3.0 (27.12.2026), getestet mit Blackbyrd3D 0.23.0
(PyInstaller-Ausgabe, Python 3.12, Windows 11 AMD64) und Solid Edge 2025 als
Menüvorlage. Beispiel: `solarkinematik 06` aus einem offenen
`solarkinematik_kinematik_komplett.byrd`. Tutorial mit Bildern:
`docs/FEM_TUTORIAL.md`.

---

## 1. Einordnung

| Solid Edge Simulation | FEM-Plugin in Blackbyrd3D |
|---|---|
| Neue Berechnung / Stoff | `femneu`, `femstoff` |
| Definieren | `femdef` (Geometrie-/Stabideal anzeigen) |
| Kraft | `femkraft` |
| Druckkraft | `femdruckkraft` |
| Moment | `femmoment` |
| Verschiebung | `femverschiebung` |
| Tragende Last | `femtraglast` |
| Schwerkraft | `femschwerkraft` |
| Bedingungen (Fixiert, Keine Translation, Gleitend, Zylindrisch, Benutzerdefiniert, Drehfixierung) | `fembedingung` sowie `femfixiert`, `femkeinetranslation`, `femgleitend`, `femzylindrisch`, `fembenutzerdefiniert`, `femdrehfixierung` |
| Vernetzung | `femnetz` |
| Berechnen | `femloesen` |
| Ergebnisse | `femergebnis` |
| – | `feminfo`, `femliste`, `femclear` |

Zusätzlich werden Menüeinträge unter **Plugins** angelegt, die diese Befehle
starten.

---

## 2. Rechenmodell

Der aktuelle FEM-Kern ist ein **3D-Stab-/Rahmenmodell** (Pynite `FEModel3D`,
6 Freiheitsgrade je Knoten). Die Stab-Geometrie wird aus dem aktuellen
Blackbyrd-Solid abgeleitet:

1. Mesh-Punkte des ausgewählten Solids werden per PCA in Längen-, Breiten- und
   Dickenachse zerlegt.
2. Runde Kanten werden auf Lochmitten hin untersucht. Liegen zwei äußerste
   Löcher nahe den Teilenden, werden diese beiden Lochmitten zu den
   Stab-Endpunkten (`N0` und `Nn`); die Spannweite ist dann der Abstand der
   Lochmitten (nicht die Außenlänge).
3. Sonst werden die äußersten Punkte entlang der Längenachse genommen.
4. Der lokale Stabrahmen ist: **X** = Längenachse, **Y** = Dicken-/Normalachse,
   **Z** = Breitenachse. Pynite rechnet in diesem lokalen Rahmen, sodass die
   DOF-Bezeichnungen `DX,DY,DZ,RX,RY,RZ` direkt den lokalen Achsen entsprechen.
5. Querschnitt: Außenmaße `b × h`; die effektive Fläche wird aus
   `Volumen / L` gebildet und als Verhältnis auf die Biegeinertien angewendet.
   Das ist eine konservative Korrektur für Löcher und gerundete Enden.
6. Das Selbstgewicht benutzt die Gewichtsdichte (N/mm³) und die effektive
   Fläche.

Die Lösung ist linear-elastisch (Pynite `analyze_linear`). Ergebnisse werden
in lokalen Stabachsen ausgegeben: `dy` ist die Durchbiegung quer zur Platte,
`dz` die Durchbiegung in der Plattenebene, `dx` die Längsverschiebung.
`Mz` ist das Moment um die Breitenachse (Biegung quer), `My` das Moment um die
Dickenachse (Biegung in der Ebene).

**Grenzen:** Loch-Kerbwirkung, Kontakt, Plastizität und geometrische
Nichtlinearitäten sind nicht enthalten. Druckkraft und Schwerkraft werden als
Linien-/Stablasten auf das Stabideal abgebildet. Ein nicht stabartiges Solid
wird ebenfalls als Rechteckstab idealisiert; `femdef` zeigt die Kennwerte und
die Hinweiszeile dazu.

---

## 3. Installation

Alle Dateien liegen in `plugins/`:

- `fem.py` – Plugin und Befehle
- `_femcore.py` – Rechenkern, Geometrieanalyse, Materialien, Berichte
- `fem_deps.py` – setzt den Paketpfad für die installierte PyInstaller-App
- `fem_libs/` – cp312-Wheels für die eingebettete Python-3.12-Laufzeit der
  installierten App

### Automatisch (PowerShell)

```powershell
cd C:\...\blackbyrd3d-assembly-kinematik
.\tools\install.ps1
```

Danach Blackbyrd3D komplett neu starten. Im Log bzw. mit `plugins` erscheinen
`assembly`, `kinematik`, `fem` und `fem_deps`.

### Von Hand

1. `plugins\fem.py`, `plugins\fem_deps.py`, `plugins\_femcore.py` nach
   `C:\Users\<Name>\.blackbyrd3d\plugins` kopieren.
2. Den Ordner `plugins\fem_libs` vollständig nach
   `C:\Users\<Name>\.blackbyrd3d\plugins\fem_libs` kopieren.
3. Blackbyrd3D neu starten.

### Entwicklungsumgebung (Python ungleich 3.12)

`fem_libs` enthält cp312-Binärwheels für die eingebettete App-Laufzeit und wird
nur unter Python 3.12 in `sys.path` gehängt. In einer Entwicklungs-Virtualenv
(Python 3.13/3.14) müssen die Pakete normal installiert sein:

```powershell
uv pip install --python C:\...\.venv\Scripts\python.exe `
  PyniteFEA==3.4.0 scipy matplotlib prettytable
```

### Warum `fem_libs`?

Die installierte Windows-App ist ein PyInstaller-Build mit Python 3.12 und
bringt numpy mit, aber kein scipy/matplotlib. `fem_libs` liefert die fehlenden
Pakete (inkl. `plistlib.py`, das die gebündelte Matplotlib-Bibliothek
`font_manager` benötigt). `fem_deps.py` ist ein winziges Plugin, das diesen
Paketpfad setzt; es ist beim Start harmlos, weil `fem.py` denselben Pfad setzt.

Enthaltene Kernpakete (Auszug):

| Paket | Version | Lizenz |
|---|---|---|
| PyniteFEA | 3.4.0 | MIT |
| numpy | 2.5.5 | BSD-3-Clause |
| scipy | 1.18.1 | BSD-3-Clause |
| matplotlib | 3.11.2 | PSF/BSD |
| prettytable | 3.19.0 | MIT |
| Pillow | 13.0.0 | MIT-CMU |
| fontTools | 4.69.1 | MIT |
| plistlib.py | Stdlib (Python 3.12) | PSF |

Weitere kleine Abhängigkeiten (contourpy, cycler, kiwisolver, packaging,
pyparsing, python-dateutil, tzdata, wcwidth) liegen ebenfalls bei.

---

## 4. Befehle

### Berechnung, Stoff, Geometrie

| Befehl | Aliase | Aufgabe |
|---|---|---|
| `femneu` | `femnew`, `femstart` | neue Studie anlegen: Solid wählen, Werkstoff wählen |
| `femstoff` | `femmaterial` | Werkstoff der Studie ändern |
| `femdef` | `femdefinieren`, `femgeom` | Stab-Geometrie und Kennwerte anzeigen (read-only) |
| `feminfo` | `femstatus` | Geometrie, Einstellungen und Ergebnis anzeigen (read-only) |
| `femliste` | `fems` | alle Teile mit FEM-Daten auflisten (read-only) |
| `femclear` | `femreset`, `femdelete` | alle `fem.*`-Einträge vom Teil löschen |

### Lasten

| Befehl | Aliase | Eingabe |
|---|---|---|
| `femlast` | `femload` | Auswahl unter Kraft, Druckkraft, Moment, Verschiebung, Tragende Last, Schwerkraft |
| `femkraft` | `femforce` | Ort (`Ende (j)`, `Mitte`, `Anfang (i)`), lokale Richtung `Quer zur Platte (Y)` / `In der Ebene (Z)` / `Längs (X)`, Wert in N |
| `femdruckkraft` | `femdruck`, `fempressure` | Druck in MPa = N/mm², positiv in +Y-Richtung; Linienlast = p × Breite |
| `femmoment` | – | Ort, Achse (Breite Z / Dicke Y / Längs X), Wert in N·mm |
| `femverschiebung` | `femdisp` | Ort, Richtung, Wert in mm |
| `femtraglast` | `femtragende`, `fembearing` | Last in N; wird als Punktkraft lokal Y am Ende j an einem Loch angenommen |
| `femschwerkraft` | `femgravity`, `femgewicht` | Faktor (1 = Erdgravitation); global -Z, aus Dichte und effektiver Fläche |

### Bedingungen

| Befehl | Aliase | Gesperrte lokale DOFs |
|---|---|---|
| `fembedingung` | `femsupport`, `femlager`, `fembc` | Auswahl aller Typen |
| `femfixiert` | `femfix`, `femclamp` | `DX, DY, DZ, RX, RY, RZ` (fest) |
| `femkeinetranslation` | `femnotrans` | `DX, DY, DZ` (Rotationen frei) |
| `femgleitend` | `femgleit` | `DY` (normal zur Platte) |
| `femzylindrisch` | `fempivot`, `femhinge` | alle außer der Rotation um die gewählte Achse (`Y` Lochachse/Dicke, `Z` Breite, `X` Längsachse) |
| `fembenutzerdefiniert` | `fembenutzer`, `femcustom` | eigene Auswahl aus `DX,DY,DZ,RX,RY,RZ` |
| `femdrehfixierung` | `femdrehfix` | `RX` (Torsion um die Längsachse) |

Jede Bedingung gilt für `Anfang (i)`, `Ende (j)` oder `Beide`. Mehrere
Bedingungen werden je Knoten durch Vereinigung (OR) kombiniert.

### Netz, Lösung, Ergebnisse

| Befehl | Aliase | Aufgabe |
|---|---|---|
| `femnetz` | `femmesh` | Anzahl Stabelemente (Standard 20; Pynite zerlegt den physischen Träger an Zwischenknoten) |
| `femloesen` | `femrechnen`, `femcalc`, `femrun`, `femanalyse` | Pynite-Lösung rechnen, Berichte schreiben, Ergebnis speichern |
| `femergebnis` | `femreport`, `femergebnisse`, `femresult` | gespeichertes Ergebnis anzeigen (read-only) |
| `femvisual` | `femform`, `femkurve`, `femshow` | verformtes, nach Spannung farbiges Ergebnisnetz + Farblegende in Blackbyrd erzeugen |

---

## 5. Schnellbeispiel: `solarkinematik 06`

Das Beispielmodell liegt fertig in `examples/Solarkinematik/`
(`solarkinematik_kinematik_fem.byrd`), inklusive gespeicherter FEM-Studie und
Ergebnis am Teil `solarkinematik 06`; siehe
`examples/Solarkinematik/Solarkinematik_Anleitung.md`.

Ein noch einfacheres Beispiel mit analytischem Beweis liegt in
`examples/FEM_SimpleBeam/` (`Simple_Beam.byrd`, `Simple_Beam_Anleitung.md`,
`build_simple_beam.py`): Kastenbalken 1000 × 100 × 20 mm, Stahl S235,
−1000 N lokal Y am Ende j, Fixiert an i; FEM-Durchbiegung 23,81 mm,
Moment 1000 N·m, Spannung 150 MPa und Ausnutzung 0.638298 stimmen mit der
geschlossenen Balkenformel auf ~1.487e-12 relativ überein.

Ausgewähltes Teil in einem geöffneten Dokument, dann:

```text
femneu          → Teil wählen, Werkstoff Stahl S235
femfixiert      → Anfang (i)
femkraft        → Ende (j), Quer zur Platte (Y), -1000 N
femnetz         → 20
femloesen       → rechnen
femergebnis     → Zusammenfassung anzeigen
```

Erkannte Geometrie des Beispiels (aktuelle Lage):

- Spannweite **920,00 mm** (Lochmitte zu Lochmitte)
- Querschnitt **100,00 × 20,00 mm**
- Volumen **1.800.000 mm³**, Oberfläche **234.849,56 mm²**
- 4 Löcher R25 erkannt; die beiden äußersten Endlöcher sind die Stab-Endpunkte
- Effektive Fläche **1956.52 mm²** (Verhältnis 0.978 zur Außenfläche)

Ergebnis bei 1000 N quer zur Platte (Stahl S235, 20 Stabelemente):

- max. Durchbiegung quer (Y): **18,95 mm**
- max. |Moment| Mz: **920.000 N·m** (920.000 N·mm)
- max. Biegespannung: **141.065 MPa**
- Ausnutzung gegen `fy = 235 MPa`: **0.600 → ok**

---

## 6. Gespeicherte Daten und Berichte

Am Teil im `user_text`:

| Schlüssel | Inhalt |
|---|---|
| `fem.study` | JSON: Werkstoff, Lasten, Bedingungen, Netzanzahl |
| `fem.result` | JSON: Ergebnis, Arrays, Spannungen, Reaktionen, Dateipfade |
| `fem.report` | Pfad zum Markdown-Bericht |

Die Studie geht mit dem Objekt durch Undo und Speichern und bleibt in der
`.byrd`-Datei, auch wenn das Plugin fehlt. Ein neuer `femneu`-Lauf setzt die
Studie zurück und löscht alte Ergebnisse; Last-/Bedingungsänderungen löschen
das Ergebnis ebenfalls, damit `femloesen` neu rechnet.

Dateien unter `~/Documents/FEM_blackbyrd`:

- `<Teil>_fem.json` – vollständiges Ergebnis (Arrays, Reaktionen, Spannungen)
- `<Teil>_fem.md` – deutscher Bericht mit Modell-, Last-, Bedingungs- und
  Ergebnisabschnitt
- `<Teil>_fem.png` – Durchbiegungs- und Momentdiagramm (Matplotlib, Agg)

### Ergebnisbild in Blackbyrd (`femvisual`)

`femvisual` (Aliase `femform`, `femkurve`, `femshow`) erzeugt wie eine
Ergebnisansicht ein **überhöhtes, deformiertes Balkennetz** mit
**12 Farbbändern** von blau/purple (niedrig) bis rot (hoch) auf der neuen
Ebene **`FEM Ergebnis`**:

- Die Überhöhung ist eine Zahl (Standard 20; 1 = echte Verformung).
- Die Skala ist die konservative Normalspannung (Axial- + Biegeanteile) aus
  dem gespeicherten Ergebnis, in MPa.
- Dazu entstehen eine Farblegende aus 12 Farbfeldern, Zahlen-Labels und ein
  Titel; das Originalteil kann auf Wunsch ausgeblendet werden
  (Standard: Ja, wie in einer Ergebnisansicht). `Undo` stellt es zurück.
- Das Ergebnisnetz wird aus den gespeicherten Arrays aufgebaut: ein
  triangulierter Balken mit Rechteckquerschnitt, an den Ergebnispunkten
  unterteilt; die Farbe folgt der Spannung pro Segment. Die Knoten liegen
  lokal in `beam_i + (x + scale·dx)·X + (scale·dy)·Y + (scale·dz)·Z`.
- `femvisual` ersetzt alte Objekte auf der Ebene `FEM Ergebnis`; das
  gespeicherte Ergebnis bleibt unverändert. Die Visualisierung ist im
  `user_text` als `fem.visual` vermerkt.

Beispiel: `examples/FEM_SimpleBeam/Simple_Beam_fem_visual.byrd` und
`Simple_Beam_fem_visual.png` zeigen den deformierten 1000-mm-Balken mit
0 → 150 MPa (rot am festen Ende, blau/purple am freien Ende).

---

## 7. Werkstoffe

| Preset | E [MPa] | nu | fy [MPa] | Dichte [kg/m³] |
|---|---|---|---|---|
| Stahl S235 | 210000 | 0.30 | 235 | 7850 |
| Stahl S355 | 210000 | 0.30 | 355 | 7850 |
| Aluminium 6061-T6 | 68900 | 0.33 | 240 | 2700 |
| Aluminium 6060 | 69000 | 0.33 | 160 | 2700 |
| Beton C20/25 | 28000 | 0.20 | – | 2500 |
| Benutzerdefiniert | Eingabe | Eingabe | optional | Eingabe |

Die Gewichtsdichte für das Selbstgewicht wird aus `Dichte × 9.80665 × 1e-9`
in N/mm³ berechnet. Einheiten der Berechnung: **mm, N, MPa = N/mm², N·mm,
rad**.

---

## 8. Kompatibilität / Einsatz

- Getestet mit **Blackbyrd3D 0.23.0** (Windows 11 AMD64, PyInstaller-Ausgabe
  mit Python 3.12), Solid Edge 2025 als Menüvorlage, PyniteFEA 3.4.0.
- Live-Test des Beispiels `solarkinematik 06` in der installierten GUI:
  `femneu`, `femdef`, `femfixiert`, `femkraft`, `femnetz`, `femloesen`,
  `feminfo`, `femergebnis`, `femliste` erfolgreich; `femloesen` schreibt
  JSON/MD/PNG.
- `fem_libs` ist nur für Python 3.12 gedacht (cp312-Wheels). In einer
  Entwicklungs-Venv mit anderer Python-Version die Pakete normal installieren
  (siehe Abschnitt 3).
- `plistlib.py` liegt in `fem_libs`, weil die gebündelte Matplotlib-Bibliothek
  `font_manager` es importiert und die PyInstaller-App dieses Stdlib-Modul
  nicht mitliefert.

---

## 9. Dateien dieses Projekts

| Pfad | Aufgabe |
|---|---|
| `plugins/fem.py` | Plugin mit FEM-Befehlen und Plugins-Menü |
| `plugins/_femcore.py` | Rechenkern, Geometrieanalyse, Berichte |
| `plugins/fem_deps.py` | Paketpfad für die PyInstaller-App |
| `plugins/fem_libs/` | vendored cp312-Wheels + `plistlib.py` |
| `docs/FEM.md` | diese Dokumentation |
| `docs/FEM_TUTORIAL.md` | Schritt-für-Schritt-Tutorial mit Bildern (Simple Beam, Hole Beam, Tapered Beam) |
| `examples/FEM_SimpleBeam/` | analytischer Beweis-Balken (1000 × 100 × 20 mm, 23,81 mm, 150 MPa) |
| `examples/FEM_HoleBeam/` | Loch-Balken (zwei R25-Endlöcher, L = 800 mm, Druckkraft + Schwerkraft) |
| `examples/FEM_TaperedBeam/` | verjüngter Balken (120 → 60 mm, 25 mm dick, Kraft + Moment + Schwerkraft) |
| `examples/Solarkinematik/` | Kinematik + FEM an `solarkinematik 06` |
| `tools/install.ps1` | Kopiert Plugins inkl. `fem_libs` in den Blackbyrd-Plugin-Ordner |

---

## 10. Prompt zum Weiterarbeiten (spätere Sitzung)

```text
Fortfahren am Blackbyrd3D-FEM-Plugin (Stand 2026-12-27, Git 523d6a9 + Folge-Commits).

Projekt: https://github.com/Pr0polis/blackbyrd3d-assembly-kinematik
Lokaler Klon: C:\Users\Nutzer\Documents\blackbyrd3d-assembly-kinematik
Plugin-Dateien: C:\Users\Nutzer\.blackbyrd3d\plugins\ (fem.py, _femcore.py, fem_deps.py, fem_libs\)

Fertig: FEM-Plugin (PyniteFEA, MIT), Geometrieanalyse mit Loch-Erkennung,
Lasten/Bedingungen, femloesen, femvisual (verformtes, farbiges Netz mit
Farblegende), Beispiele Simple Beam, Hole Beam, Tapered Beam, Solarkinematik,
Tutorial docs/FEM_TUTORIAL.md.

Bekannte Grenzen: 3D-Stab-/Rahmenideal; Loch-Kerbwirkung, Kontakt und
Nichtlinearitäten fehlen. fem_libs ist für Python 3.12 (PyInstaller-App) gepackt;
plistlib.py liegt bei.

Wenn du fortsetzt:
1. git pull im Klon, lokale Plugins mit dem Klon abgleichen.
2. femvisual weiter ausbauen: echte Element-/Kerbspanungen, Auswahl der
   Skala (Durchbiegung, Moment, Axial), Export als Bild, optionales Zurücksetzen
   der Original-Sichtbarkeit.
3. Neue FEM-Beispiele oder Tests ergänzen und in der Live-GUI prüfen.
4. README/CHANGELOG/docs/FEM.md/docs/FEM_TUTORIAL.md nachziehen und auf GitHub
   pushen. Keine Solid-Edge-Dateien oder -Snapshots ins Repository aufnehmen.
```

