# Beispiel: Simple Beam (kurzer FEM-Beweis)

![FEM-Diagramm Simple Beam](Simple_Beam_fem.png)

Ein **einfacher Kastenbalken** 1000 × 100 × 20 mm, damit die FEM-Berechnung
des Plugins sofort und nachvollziehbar geprüft werden kann. Der Balken ist
ein einfaches Solid in Blackbyrd3D, die FEM-Studie und das Ergebnis liegen im
`.byrd`-Modell als `user_text` am Teil.

Dateien in diesem Ordner:

- `Simple_Beam.byrd` – Blackbyrd-Modell mit Teil **Simple Beam**, gespeicherter
  FEM-Studie (`fem.study`) und gespeichertem Ergebnis (`fem.result`)
- `Simple_Beam_fem.md` – automatischer deutscher FEM-Bericht
- `Simple_Beam_fem.json` – vollständiges Ergebnis (Arrays, Spannungen, Reaktionen)
- `Simple_Beam_fem.png` – Durchbiegungs-/Momentdiagramm (Beweis-Bild)
- `Simple_Beam_fem_visual.byrd` – Blackbyrd-Datei mit dem `femvisual`-Ergebnisnetz
  (12 Farbbänder, Farblegende, Originalteil ausgeblendet)
- `Simple_Beam_fem_visual.png` – Blackbyrd-Screenshot dieser Ergebnisansicht
- `build_simple_beam.py` – erzeugt das Beispiel und prüft es gegen die
  geschlossene Balkenformel

## Kurzpräsentation

| Punkt | Inhalt |
|---|---|
| Modell | Einfacher Kastenbalken **1000 × 100 × 20 mm**, Volumen 2.000,00 mm³, keine Löcher |
| Werkstoff | Stahl S235: E = 210000 MPa, fy = 235 MPa, Dichte 7850 kg/m³ |
| Bedingung | **Fixiert** an Anfang i (alle 6 DOFs) |
| Last | **−1000 N** lokal Y (quer zur Platte) am Ende j |
| Netz | **20 Stabelemente** (Pynite-PhysMember) |
| Rechenkern | PyniteFEA 3.4.0 (MIT), 3D-Frame, linear-elastisch |

**FEM-Ergebnis (Plugin):**

- max. Durchbiegung quer Y: **23,81 mm**
- max. |Moment| Mz: **1000.000000 N·m** (1.000.000 N·mm)
- max. Biegespannung: **150.000000 MPa**
- Ausnutzung gegen fy = 235 MPa: **0.638298 → ok**

**Analytischer Beweis (geschlossene Balkenformel):**

```
L = 1000 mm, b = 100 mm, h = 20 mm
Iz = b*h^3/12 = 100*20^3/12 = 66666.667 mm^4
Iy = h*b^3/12 = 20*100^3/12 = 1666666.667 mm^4

delta = P*L^3/(3*E*Iz) = 1000*1000^3/(3*210000*66666.667) = 23,81 mm
M     = P*L            = 1000*1000 = 1000000 N·mm = 1000 N·m
sigma = M/(b*h^2/6)    = 1000000/(100*20^2/6) = 150.000000 MPa
util  = sigma/fy       = 150/235 = 0.638298
```

| Größe | FEM (Plugin) | Analytik | Relativer Fehler |
|---|---|---|---|
| Durchbiegung | 23,81 mm | 23,81 mm | ~1e-12 |
| Moment | 1000.000000 N·m | 1000.000000 N·m | ~1e-12 |
| Biegespannung | 150.000000 MPa | 150.000000 MPa | ~1e-12 |
| Ausnutzung | 0.638298 | 0.638298 | ~1e-12 |

Maximaler relativer Fehler aus `build_simple_beam.py`: **1.487e-12**.
Das ist der Beweis, dass die FEM-Berechnung (Geometrieanalyse + Pynite-Lösung
+ Berichte) bereits funktioniert.

## In Blackbyrd3D nachrechnen

1. Plugins installieren (siehe Haupt-README) und Blackbyrd3D starten.
2. `Simple_Beam.byrd` öffnen; Teil **Simple Beam** ist das einzige Solid.
3. Teil auswählen und `femergebnis` eingeben → Ergebnis wie oben.
4. `femloesen` rechnet neu; `Simple_Beam_fem.*` werden unter
   `~/Documents/FEM_blackbyrd` neu geschrieben (im `.byrd` ist die relative
   Pfadangabe `examples/FEM_SimpleBeam/Simple_Beam_fem.md` gespeichert).
5. Eigene Studie testen: `femneu` → `Stahl S235`; `femfixiert` → `Anfang (i)`;
   `femkraft` → `Ende (j)`, `Quer zur Platte (Y)`, `-1000`; `femnetz` → `20`;
   `femloesen`.

Die Bedingung/Last sind im `.byrd` bereits gespeichert; `femclear` entfernt sie,
`femneu` legt eine neue Studie an.

## Ergebnisbild in Blackbyrd

![FEM-Ergebnisbild in Blackbyrd](Simple_Beam_fem_visual.png)

`Simple_Beam_fem_visual.byrd` öffnen (oder in `Simple_Beam.byrd` nach
`femloesen` eingeben):

```text
femvisual     → Überhöhung (Enter = 20), Original ausblenden (Enter = Ja)
zoomextents   → Ergebnisnetz und Farblegende ins Blickfeld holen
```

Erzeugt werden auf der Ebene `FEM Ergebnis`:

- **12 Farbbänder** eines triangulierten, deformierten Balkennetzes von
  blau/purple (0 MPa, freies Ende) bis rot (150 MPa, festes Ende),
- eine Farblegende mit 12 Farbfeldern, Zahlen in MPa und Titel
  `FEM – Simple Beam – Spannung [MPa] – verformt ×20`,
- das Originalteil `Simple Beam` wird ausgeblendet (Undo stellt es zurück).

Die Skala ist die konservative Normalspannung (Axial- + Biegeanteile) aus dem
gespeicherten Ergebnis. Die Verformung wird mit dem Faktor 20 überhöht; echte
Verformung wäre 23,81 mm. `femvisual` ersetzt alte Objekte auf der Ebene
`FEM Ergebnis`, das FEM-Ergebnis selbst bleibt unverändert.

## Prüfskript

`build_simple_beam.py` erzeugt das Beispiel headless (ohne GUI) und vergleicht
die FEM-Ausgabe mit den analytischen Werten:

```powershell
C:\Users\Nutzer\Blackbyrd3D\.venv\Scripts\python.exe `
  examples\FEM_SimpleBeam\build_simple_beam.py
```

Ausgabe (geprüft 27.12.2026): `max relative error = 1.487e-12`,
`assert err < 1e-6` bestanden.

## Hinweis

Das Modell ist ein **3D-Stab-/Rahmenideal**. Es löst die Außenmaße als
Rechteckquerschnitt; Loch-Kerbwirkung, Kontakt und Nichtlinearitäten sind
nicht enthalten. Details zum FEM-Plugin stehen in `docs/FEM.md`.
