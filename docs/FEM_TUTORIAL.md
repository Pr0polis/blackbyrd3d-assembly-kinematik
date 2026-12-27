# FEM-Tutorial für Blackbyrd3D

Kleines Tutorial mit Bildern und Schritt-für-Schritt-Befehlen. Alle Beispiele
liegen fertig im Repository und lassen sich in Blackbyrd3D nachvollziehen.
Voraussetzung: Plugins installiert (`tools/install.ps1`, siehe `README.md`),
Blackbyrd3D gestartet; im Log bzw. mit `plugins` erscheinen `assembly`,
`kinematik`, `fem`, `fem_deps`.

> **Längenformat:** In diesem Tutorial und in den FEM-Berichten werden Längen
> in mm mit zwei Nachkommastellen und Komma geschrieben (`23,81 mm`); die
> Berechnung selbst und die JSON-Daten bleiben vollpräzise.

> Hinweis: Die Befehle sind interaktiv. Wenn ein Teil bereits ausgewählt ist,
> kann die Auswahl direkt übernommen werden; sonst den Objektnamen eingeben
> (z. B. `Simple Beam`) oder das Teil anklicken. Enter übernimmt die Vorgabe
> eines Prompts.

---

## 1. Simple Beam – der einfachste Einstieg

**Dateien:** `examples/FEM_SimpleBeam/Simple_Beam.byrd` (bzw.
`Simple_Beam_fem_visual.byrd`), Anleitung `Simple_Beam_Anleitung.md`.

1. `Simple_Beam.byrd` öffnen; Teil **Simple Beam** auswählen (es ist das
   einzige Solid).
2. `femergebnis` eingeben. Erwartet: Durchbiegung 23,81 mm, Moment
   1000 N·m, Spannung 150 MPa, Ausnutzung 0.638 → ok.
3. `femloesen` rechnet neu und schreibt Berichte unter
   `~/Documents/FEM_blackbyrd`.
4. `femvisual` → Überhöhung **20**, Original ausblenden **Ja** (Enter);
   danach `zoomextents`.

Ergebnisbild (12 Farbbänder, Farblegende, Titel):

![Simple Beam Ergebnisbild](../examples/FEM_SimpleBeam/Simple_Beam_fem_visual.png)

Durchbiegungs-/Momentdiagramm:

![Simple Beam Diagramm](../examples/FEM_SimpleBeam/Simple_Beam_fem.png)

**Analytischer Beweis:** `build_simple_beam.py` prüft
`P·L³/(3·E·I)` und `M/(b·h²/6)`; relativer Fehler ~1.487e-12. Details in
`Simple_Beam_Anleitung.md`.

---

## 2. Hole Beam – zwei Endlöcher, Druckkraft und Schwerkraft

**Dateien:** `examples/FEM_HoleBeam/Hole_Beam.byrd` (bzw.
`Hole_Beam_fem_visual.byrd`), Anleitung `Hole_Beam_Anleitung.md`.

1. `Hole_Beam.byrd` öffnen; Teil **Hole Beam** auswählen.
2. `femergebnis` zeigt die gespeicherte Lösung. Die Geometrie ist ein
   1000 × 100 × 20 mm Kastenstab mit zwei R25-Löchern bei x = 100 und
   x = 900 mm. Das Plugin erkennt die Endlöcher und rechnet von Lochmitte zu
   Lochmitte: **L = 800 mm**.
3. `femloesen` rechnet neu (Stahl S235, Druckkraft −0.02 MPa, Schwerkraft
   Faktor 1, Fixiert an Anfang i, 20 Stabelemente).
4. `femvisual` → Überhöhung **20**, Original ausblenden **Ja**; `zoomextents`.

![Hole Beam Ergebnisbild](../examples/FEM_HoleBeam/Hole_Beam_fem_visual.png)

Ergebnis: Durchbiegung **7,99 mm**, Moment **699.167 N·m**, Spannung
**104.875 MPa**, Ausnutzung **0.446 → ok**. Das Diagramm liegt unter
`examples/FEM_HoleBeam/Hole_Beam_fem.png`.

**Von Null neu aufbauen (optional):** Mit `build_hole_beam.py` headless erzeugen
(`...\.venv\Scripts\python.exe examples\FEM_HoleBeam\build_hole_beam.py`) oder
in Blackbyrd: Box 1000 × 100 × 20, zwei Zylinder R25 bei x=100/900 schneiden,
dann `femneu` → `Stahl S235`, `femdruckkraft` → `-0.02`,
`femschwerkraft` → `1`, `femfixiert` → `Anfang (i)`, `femnetz` → `20`,
`femloesen`, `femvisual`.

---

## 3. Tapered Beam – verjüngter Balken mit Kraft, Moment und Schwerkraft

**Dateien:** `examples/FEM_TaperedBeam/Tapered_Beam.byrd` (bzw.
`Tapered_Beam_fem_visual.byrd`), Anleitung `Tapered_Beam_Anleitung.md`.

1. `Tapered_Beam.byrd` öffnen; Teil **Tapered Beam** auswählen.
2. `femergebnis` zeigt die Werte: verjüngter Kastenstab 1200 mm lang,
   Breite 120 → 60 mm, 25 mm dick; Werkstoff Stahl S355.
3. `femloesen` rechnet neu (Kraft −800 N lokal Y am Ende j, Moment
   −300000 N·mm lokal Z am Ende j, Schwerkraft Faktor 1, Fixiert an Anfang i,
   20 Stabelemente).
4. `femvisual` → Überhöhung **20**, Original ausblenden **Ja**; `zoomextents`.

![Tapered Beam Ergebnisbild](../examples/FEM_TaperedBeam/Tapered_Beam_fem_visual.png)

Ergebnis: Durchbiegung **25,68 mm**, Moment **1135.289 N·m**, Spannung
**121.097 MPa**, Ausnutzung **0.341 → ok**. Die effektive Fläche aus
Volumen/L beträgt 2250 mm²; Verhältnis 0.750 korrigiert die Biegeinertien
konservativ für die Verjüngung. Diagramm:
`examples/FEM_TaperedBeam/Tapered_Beam_fem.png`.

**Von Null neu aufbauen (optional):** `build_tapered_beam.py` headless
ausführen oder in Blackbyrd das verjüngte Profil als Solid anlegen und dann
`femneu` → `Stahl S355`, `femkraft` → `Ende (j)`, `Quer (Y)`, `-800`;
`femmoment` → `Ende (j)`, `Um die Breite (Z)`, `-300000`; `femschwerkraft`
→ `1`; `femfixiert` → `Anfang (i)`; `femnetz` → `20`; `femloesen`; `femvisual`.

---

## 4. Ergebnisbild und Legende verstehen

`femvisual` erzeugt auf der Ebene **`FEM Ergebnis`**:

- **12 Farbbänder** eines triangulierten, deformierten Balkennetzes von
  blau/purple (niedrige Spannung) bis rot (hohe Spannung);
- eine Farblegende mit Zahlen in MPa, „Max … MPa“ und einen Titel;
- ein überhöhtes Netz (Faktor 20 = 20-fache Verformung; 1 = echte Verformung).

Das Originalteil wird standardmäßig ausgeblendet; `Undo` stellt es zurück.
`femvisual` ersetzt alte Objekte auf `FEM Ergebnis`, das FEM-Ergebnis selbst
bleibt unverändert. `zoomextents` holt Netz und Legende ins Blickfeld.

Nützliche Befehle:

```text
feminfo          zeigt Geometrie, Einstellungen und Ergebnis
femergebnis      zeigt das gespeicherte Ergebnis (read-only)
femloesen        rechnet neu und schreibt JSON/MD/PNG
femvisual        erzeugt das verformte, farbige Ergebnisnetz
femliste         listet Teile mit FEM-Daten
femclear         entfernt alle fem.*-Daten vom Teil
```

---

## 5. Ein neues Beispiel in Blackbyrd rechnen

1. Ein Solid/einen Balken auswählen oder anlegen.
2. `femneu` → Teil wählen, Werkstoff (z. B. Stahl S235).
3. `femfixiert` → `Anfang (i)` (oder `fembedingung` für andere Lager).
4. Lasten setzen: `femkraft`, `femdruckkraft`, `femmoment`,
   `femverschiebung`, `femtraglast`, `femschwerkraft`.
5. `femnetz` → Anzahl Stabelemente (Standard 20).
6. `femloesen` rechnen.
7. `femergebnis` prüfen, dann `femvisual` und `zoomextents`.

Einheiten: mm, N, MPa (N/mm²), N·mm, rad. Das Modell ist ein 3D-Stab-/Rahmenideal
(PyniteFEA, MIT); Loch-Kerbwirkung, Kontakt und Nichtlinearitäten sind nicht
enthalten.
