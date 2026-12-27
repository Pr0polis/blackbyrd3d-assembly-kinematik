# Blackbyrd3D: Assembly, Kinematik und FEM (Plugins)

Constraints zum Verbauen von Teilen, Kinematik (Skelett, Antriebe,
SpaceMouse-Mitnahme, Min/Max-Grenzen) und offene FEM-Berechnung für
Blackbyrd3D. Der Baggerarm ist nur ein Testbeispiel; alles ist für beliebige
kinematische Baugruppen gedacht. Das FEM-Plugin (PyniteFEA, MIT) rechnet
3D-Stab-/Rahmenmodelle aus dem aktuellen Blackbyrd-Solid und orientiert seine
Befehle an der Simulation-Ribbon von Solid Edge.

Stand: Version 0.3.0 (27.12.2026). Die Rechenfunktionen der Assembly-/
Kinematik-Plugins sind mit Offline-Tests abgesichert (`tests/test_math.py`),
der Bagger wurde in Blackbyrd3D von Hand getestet; das FEM-Plugin wurde an
`solarkinematik 06` und an den drei FEM-Beispielen (Simple Beam, Hole Beam,
Tapered Beam) in der installierten GUI bzw. headless geprüft.

**Getestet mit:** Assembly/Kinematik mit Blackbyrd3D 0.17.0 (Python 3.12.10,
PySide6 / Qt 6.12.1, OpenCASCADE 7.9.3.1.1, Windows 11 AMD64); FEM-Plugin mit
Blackbyrd3D 0.23.0 (PyInstaller-Ausgabe, Python 3.12, Windows 11 AMD64).

**Lizenz:** MIT (wie Blackbyrd3D selbst), siehe `LICENSE`. Das Bagger-Modell
(`examples/`) ist ein selbst erstelltes Solid-Edge-Schulungsmodell und steht
ebenfalls unter der MIT-Lizenz. Die in `plugins/fem_libs/` gepackten
FEM-Abhängigkeiten (PyniteFEA, scipy, matplotlib, numpy, prettytable usw.)
behalten ihre jeweiligen Open-Source-Lizenzen.

## Inhalt

| Datei | Aufgabe |
|---|---|
| `LICENSE` | MIT-Lizenz |
| `plugins/_asmmath.py` | Rechenkern ohne Szene: Solver, Skelett, Antriebe, inverse Kinematik, Grenzen |
| `plugins/_asmcore.py` | Gemeinsame Hilfen mit Szenenbezug: Laden der Constraints, Ebenen, Halten und Bewegen, Auswahl, gemeinsamer Zustand |
| `plugins/assembly.py` | Plugin **assembly**: Teile verbauen (Constraints setzen, lösen, Fits) |
| `plugins/kinematik.py` | Plugin **kinematik**: Skelett, Antriebe, Mitnahme, Grenzen, Reset |
| `plugins/_femcore.py` | FEM-Rechenkern: Geometrieanalyse, Materialien, Pynite-Lösung, Berichte |
| `plugins/fem.py` | Plugin **fem**: FEM-Befehle und Plugins-Menü (Solid-Edge-Vorbild) |
| `plugins/fem_deps.py` | setzt den Paketpfad für die FEM-Libs in der installierten App |
| `plugins/fem_libs/` | vendored cp312-Wheels für die PyInstaller-App (Pynite, scipy, matplotlib, numpy, plistlib u. a.) |
| `tests/test_math.py` | Offline-Tests des Assembly-/Kinematik-Rechenkerns |
| `examples/` | Beispielmodelle (Baggerarm, Governor, Solarkinematik, Simple Beam, Hole Beam, Tapered Beam) und Hinweise dazu |
| `docs/FEM.md` | FEM-Plugin: Befehle, Modell, Materialien, Grenzen, Kompatibilität |
| `docs/FEM_TUTORIAL.md` | Schritt-für-Schritt-Tutorial mit Bildern (Simple Beam, Hole Beam, Tapered Beam) |
| `docs/` | Architektur, SpaceMouse-Hook, Weiterarbeit mit KI |

Dateien mit Unterstrich lädt Blackbyrd3D nicht als Plugin; sie sind
Bibliotheken, die beide Plugins importieren.

## Installation

1. Alte `assembly.py` (Einzeldatei) und eine eventuelle `asmprobe.py` aus
   `C:\Users\<Name>\.blackbyrd3d\plugins` entfernen.
2. Alle Plugin-Dateien aus `plugins/` in diesen Ordner kopieren (oder
   `tools/install.ps1` ausführen). Das Skript kopiert auch den Ordner
   `plugins/fem_libs` für die FEM-Abhängigkeiten.
3. Blackbyrd3D komplett neu starten.
4. Kontrolle: Im Log steht `Plugins: assembly, kinematik, fem, fem_deps`.

Fehlt eine der Assembly-Bibliotheken, laden beide Assembly-Plugins nicht und
Befehle wie `asmskel` sind unbekannt. Fehlt `fem_libs`, meldet `femloesen` eine
fehlende Abhängigkeit (siehe `docs/FEM.md`).

## Schnellstart am Beispiel Bagger

1. **Verbauen:** Den festen Teil mit `asmground` markieren. Teile mit
   `asmmate` (Fläche auf Fläche, Achse auf Achse) und `asmjoin` (Punkt auf
   Punkt, Linie oder Fläche) verbinden.
2. **Prüfen:** `asmskel` zeigt Glieder, Gelenke, Schleifen und Freiheitsgrade.
3. **Bewegen:** `asmcarry` einschalten, ein Teil des Arms auswählen und mit der
   SpaceMouse bewegen. Der ganze Arm folgt seinen Freiheitsgraden.
4. **Grenzen setzen:** Arm an einen Anschlag fahren, den Zylinder wählen,
   `asmstop`, Enter. Zum anderen Anschlag fahren, wieder `asmstop`, Enter.
5. **Prüfen und verwalten:** `asmlimit` listet alle Gelenke und Grenzen.
   `asmoff` und `asmon` schalten Grenzen eines Gelenks ab und an.
6. **Zurück:** `asmreset` setzt den Arm in die Ausgangslage, `asmhome` legt
   die aktuelle Lage als neue Ausgangslage fest.

## Die wichtigen Befehle

### asmmate: Fläche auf Fläche
Wählt erst eine Fläche am festen Teil A, dann eine am zu bewegenden Teil B.
Möglich sind Ebene auf Ebene (Abstand eingeben, auch negativ; Enter = nur
parallel) und Achse auf Achse (Zylinder oder Kegel; 0 = koaxial, Zahl =
Achsabstand). Danach gibt es eine Vorschau mit den Optionen `Flip` (Richtung
umdrehen), `Offset` (Abstand ändern) und `Done` (Enter). Das Teil B wird sofort
verschoben, die Constraint-Daten liegen im `user_text` von B.

### asmjoin: Punkt auf Ziel
Erst den Punkt am zu verbauenden Teil wählen (Ecke, Kantenmitte oder
Kreismittelpunkt), dann das Ziel: ein Punkt, eine Linie oder Kurve oder eine
Fläche. Bei Linie und Fläche kann ein Abstand eingegeben werden. Die
Reihenfolge der beiden Wahlen darf vertauscht sein. Mit mehreren `asmmate` und
`asmjoin` entsteht ein Mechanismus mit Gelenken.

### asmskel: Skelett anzeigen
Leitet aus den Constraints das kinematische Gerüst ab: Glieder (starre Gruppen
von Teilen), Gelenke (Dreh-, Schiebe-, Zylinder-, Schraubgelenk), Schleifen und
Freiheitsgrade. Ändert nichts. Die Glieder- und Gelenknummern in allen
Kinematik-Befehlen sind genau die von `asmskel`. Das Skelett gilt für die
**aktuelle Stellung**. In Totpunkten können Glieder verschmelzen, dann
ändern sich Nummern. Das ist bekannt (siehe Grenzen und Hinweise).

### asmdrive: Antrieb fahren
Zeigt die unabhängigen Antriebe (zuerst Schiebegelenke, dann Drehgelenke) und
fragt nach einer Nummer. Dann gibt es die Optionen `Plus`, `Minus`, `Value`
(Zielwert relativ zum Start), `Step` (Schrittweite), `Driver` (anderen Antrieb
wählen) und `Done`. Mit Enter (Done) bleibt die Stellung, mit Escape geht
alles zurück. Gesetzte Grenzen stoppen den Antrieb: „Anschlag bei … : <Gelenk>“.

### asmcarry: SpaceMouse folgt den Freiheitsgraden
Ein/Aus-Schalter. Ist ein Teil des Arms ausgewählt, bewegt der Puck den ganzen
Arm per inverser Kinematik. Verlangt wird nur, was der Puck liefert
(Verschiebung und/oder Drehung); Unzulässiges wird auf die Freiheitsgrade
projiziert. Beim Loslassen wird einmal in die Szene geschrieben (ein Undo-Schritt). Zeiten im Test:
meist 5 bis 25 ms pro Schritt (Spitzen bis etwa 30 ms), rund 50 ms für den
Modellaufbau je Mitnahme.

Am Ende jeder Mitnahme steht eine Statuszeile, zum Beispiel
`Status {'ok': 22, 'grenze': 3, 'anschlag': 10}`:

| Status | Bedeutung |
|---|---|
| ok | Ziel erreicht |
| grenze | Ziel nicht näher erreichbar (Reichweite, Totpunkt) |
| anschlag | Eine gesetzte Min/Max-Grenze hat die Bewegung gestoppt; der Name des Gelenks steht dahinter |
| spannung | Constraints ließen sich in diesem Schritt nicht schließen; der Schritt wurde verworfen |
| fest | Das gewählte Teil liegt in keinem beweglichen Glied |

Die Mitnahme greift nur, wenn ganze Objekte (keine Teilelemente) in einer
Modellansicht gewählt sind und **kein Befehl läuft**. Während `asmstop` auf
eine Eingabe wartet, bewegt die SpaceMouse also die Ansicht oder nichts.
Voraussetzung ist außerdem, dass in den Blackbyrd-Einstellungen die Bewegung der
Auswahl (`spacemouse.selection`) an ist (Standard).

Dafür wird ein inoffizieller Hook in die SpaceMouse-Behandlung gesetzt, siehe
`docs/HOOK_SPACEMOUSE.md`.

### asmstop: Anschlag speichern
Arm an einen Anschlag fahren, das Teil wählen (am besten den Zylinder; ist
schon etwas gewählt, wird es ohne Rückfrage verwendet), `asmstop`, Enter.
Der Befehl sucht das passende Gelenk selbst:

1. Hat das Glied genau ein Schiebegelenk (Zylinder), wird es genommen.
2. Sonst das einzige Gelenk zum festen Glied (Drehturm).
3. Sonst das einzige begrenzbare Gelenk.
4. Sonst werden die Kandidaten aufgelistet und eine Nummer abgefragt.

Der **erste** Anschlag wird gemerkt, wirkt aber noch nicht. Der **zweite** am
anderen Ende vervollständigt die Grenzen und schaltet sie ein. Die Reihenfolge
ist egal: beim Hub gilt der kleinere Wert als Min, bei Drehgelenken der
kürzere Bogen zwischen den beiden Stellungen. Sind beide Grenzen gesetzt,
ersetzt ein neuer Anschlag den näheren. Waren die Grenzen des Gelenks mit
`asmoff` abgeschaltet, schaltet `asmstop` sie wieder ein.

### asmoff und asmon: Grenzen abschalten und einschalten
Teil wählen. Nur Gelenke mit gespeicherten Grenzen kommen infrage. `asmoff`
schaltet ihre Grenzen ab, die Werte bleiben gespeichert, das Flag liegt in der
Datei. `asmon` schaltet sie wieder ein. So kannst du ein Gelenk frei
weiterbewegen, die Werte danach löschen (`asmfree`) und neu setzen.

### asmfree: Grenzen löschen
Teil wählen, dann `Min`, `Max` oder `Both` (Enter = Both).

### asmlimit: Liste der Grenzen
Zeigt alle Gelenke mit Nummer, aktuellem Wert (Grad oder mm), Grenzen und
Status (`[AUS]`, `[VERALTET]`). Veraltet heißt: Das Gelenk wurde nicht mehr
gefunden oder seine Maße haben sich geändert (mehr als 0,05 mm Abweichung der
Radien). Veraltete Grenzen wirken nicht und lassen sich nach Rückfrage
löschen (Standard: Nein). Besser in der Ausgangslage prüfen.

### asmreset und asmhome: Ausgangslage
`asmreset` macht alle mit `asmcarry` und `asmdrive` gemachten Bewegungen
rückgängig. Das hilft, wenn der Arm in einer Endlage hängt. Steht danach ein
Gelenk außerhalb seiner Grenzen, wird das gemeldet; es lässt sich dann nur nach
innen bewegen. `asmhome` legt die aktuelle Lage als neue Ausgangslage fest.
Bewegungen mit Maus oder Gumball sind nicht Teil des Resets (dafür gibt es Undo).

## Die weniger wichtigen Befehle

| Befehl | Kurz |
|---|---|
| `asmangle` | Winkel zwischen zwei Flächennormalen bzw. Achsen als Constraint |
| `asmdiag` | Zeigt, welche Constraints sich widersprechen und welche einzeln schuld sind |
| `asmsolve` | Löst alle gespeicherten Constraints neu |
| `asmauto` | Automatisches Lösen nach Änderungen ein/aus |
| `asmclean` | Entfernt verwaiste Constraints (Partner gelöscht) |
| `asmlist`, `asminfo` | Alle bzw. gewählte Teile mit Constraints, Fit und Freiheitsgraden |
| `asmteach` | Constraints eines verbauten Teils als Vorlage (Fit) speichern |
| `asmfit` | Teil mit gelerntem Fit verbauen (Zielflächen wählen) |
| `asmdup` | Teil mit Fit seitlich versetzt kopieren, danach mit `asmfit` verbauen |
| `asmground` | Teile als fest markieren |
| `asmclear` | Alle Constraints und Fixierungen der gewählten Teile entfernen |
| `asmwatch` | Zählt Änderungsmeldungen der Szene (Diagnose, z. B. für die SpaceMouse) |

## Gespeicherte Daten (im user_text der Teile)

| Schlüssel | Inhalt |
|---|---|
| `asm.uid` | Kennung des Teils |
| `asm.c:...` | Ein Constraint (JSON), am bewegten Teil |
| `asm.ground` | Teil ist fest |
| `asm.fit` | Gelernter Fit |
| `asm.lim:<Hash>` | Min/Max-Grenzen eines Gelenks (JSON: Typ, UID-Listen beider Glieder, `lo`, `hi`, Fingerabdruck der Maße, `off`) |
| `asm.off` | Bewegungen seit der Ausgangslage (4x4-Matrix) |

Alles liegt in der `.byrd`-Datei, geht durch Undo und Speichern mit und stört
nichts, wenn die Plugins fehlen.

## FEM-Plugin (PyniteFEA, MIT)

Die Befehle folgen der **Simulation-Ribbon von Solid Edge** (Solid Edge ist
proprietär und nur das Bedienungsvorbild; der Rechenkern PyniteFEA ist MIT).
Ein Solid auswählen und dann:

```text
femneu          → Werkstoff wählen (z. B. Stahl S235)
femdef          → Stab-Geometrie anzeigen (Lochmitte zu Lochmitte, wenn Endlöcher erkannt werden)
femfixiert      → Festes Ende (Anfang i / Ende j / beide)
femkraft        → Punktkraft lokal X/Y/Z (z. B. -1000 N quer zur Platte)
femnetz         → Anzahl Stabelemente (Standard 20)
femloesen       → rechnen; Berichte unter ~/Documents/FEM_blackbyrd
femergebnis     → Zusammenfassung und Dateipfade
```

### Die FEM-Befehle

| Befehl | Aufgabe |
|---|---|
| `femneu`, `femstoff` | neue Studie anlegen / Werkstoff ändern |
| `femdef`, `feminfo`, `femliste`, `femclear` | Geometrie anzeigen, Einstellungen/Ergebnis anzeigen, FEM-Objekte auflisten, Daten löschen |
| `femlast` | Lastart-Auswahl (Kraft, Druckkraft, Moment, Verschiebung, Tragende Last, Schwerkraft) |
| `femkraft`, `femdruckkraft`, `femmoment`, `femverschiebung`, `femtraglast`, `femschwerkraft` | die einzelnen Lastbefehle |
| `fembedingung` | Bedingungsart-Auswahl (Fixiert, Keine Translation, Gleitend, Zylindrisch, Benutzerdefiniert, Drehfixierung) |
| `femfixiert`, `femkeinetranslation`, `femgleitend`, `femzylindrisch`, `fembenutzerdefiniert`, `femdrehfixierung` | die einzelnen Bedingungen |
| `femnetz`, `femloesen`, `femergebnis` | Stabelemente, Berechnung, Ergebnis |
| `femvisual` (`femform`, `femkurve`, `femshow`) | verformtes, nach Spannung farbiges Ergebnisnetz (12 Bänder) + Farblegende in Blackbyrd; Originalteil optional ausblenden |

Das Modell ist ein **3D-Stab-/Rahmenideal** (Pynite `FEModel3D`, linear-elastisch).
Die Geometrie kommt aus dem aktuellen Solid: PCA-Achsen, Außenmaße `b × h`,
effektive Fläche aus `Volumen / L`; liegen die äußersten Endlöcher an den
Teilenden, werden ihre Lochmitten die Stab-Endpunkte. Einheiten: mm, N, MPa,
N·mm, rad. Loch-Kerbwirkung, Kontakt, Plastizität und geometrische
Nichtlinearitäten sind nicht enthalten. Details, Materialpresets und Grenzen
stehen in `docs/FEM.md`.

Gespeichert wird am Teil im `user_text`: `fem.study` (JSON-Einstellungen),
`fem.result` (JSON-Ergebnis) und `fem.report` (Markdown-Pfad). Berichte:
`~/Documents/FEM_blackbyrd/<Teil>_fem.json`, `.md` und `.png`.

### Einfaches FEM-Beispiel: Simple Beam

`examples/FEM_SimpleBeam/Simple_Beam.byrd` ist ein einzelner Kastenbalken
1000 × 100 × 20 mm mit gespeicherter FEM-Studie (Stahl S235, 20 Stabelemente,
Fixiert an Anfang i, −1000 N lokal Y am Ende j). `femergebnis` zeigt:

- Durchbiegung **23,81 mm**, Moment **1000 N·m**, Biegespannung
  **150.000 MPa**, Ausnutzung **0.638 → ok** gegen fy = 235 MPa.

Diese Werte stimmen mit der geschlossenen Balkenformel (`P·L³/(3·E·I)`,
`M/(b·h²/6)`) auf etwa `1e-12` relativ überein; der Beweis ist als
`build_simple_beam.py` und in `Simple_Beam_Anleitung.md` dokumentiert.

`femvisual` erzeugt dazu in Blackbyrd das deformierte, nach Spannung gefärbte
Ergebnisnetz mit Farblegende; Beispiel-Ausgabe:
`examples/FEM_SimpleBeam/Simple_Beam_fem_visual.byrd` und
`Simple_Beam_fem_visual.png` (0 → 150 MPa, rot am festen Ende, blau/purple am
freien Ende).

Weitere FEM-Beispiele mit Visualisierung:

| Beispiel | Dateien | Ergebnis (gespeichert) |
|---|---|---|
| Simple Beam | `examples/FEM_SimpleBeam/` | 23,81 mm, 1000 N·m, 150 MPa, 0.638 → ok (analytischer Fehler ~1.487e-12) |
| Hole Beam | `examples/FEM_HoleBeam/` | 1000 × 100 × 20 mm, zwei R25-Endlöcher, L = 800 mm; Druckkraft −0.02 MPa + Schwerkraft; 7,99 mm, 699.167 N·m, 104.875 MPa, 0.446 → ok |
| Tapered Beam | `examples/FEM_TaperedBeam/` | verjüngter Balken 1200 mm, 120 → 60 mm Breite, 25 mm dick, Stahl S355; Kraft −800 N + Moment −300000 N·mm + Schwerkraft; 25,68 mm, 1135.289 N·m, 121.097 MPa, 0.341 → ok |
| Solarkinematik | `examples/Solarkinematik/` | Kinematik + FEM an `solarkinematik 06`; 18,95 mm, 920 N·m, 141.065 MPa, 0.600 → ok |

Ein Schritt-für-Schritt-Tutorial mit Bildern für Simple Beam, Hole Beam und
Tapered Beam liegt in `docs/FEM_TUTORIAL.md`.

## Grenzen und Hinweise

- **Skelett hängt von der Stellung ab.** In Totpunkten können Glieder
  verschmelzen, dann ändern sich Gliednummern. Gespeicherte Grenzen werden
  trotzdem gefunden, wenn ihre Teile in den größeren Gliedern liegen. Die Prüfung
  auf geänderte Gelenkmaße entfällt dann.
- **Drehgrenzen** wirken nur mit beiden Anschlägen; der Bereich ist der kürzere
  Bogen, also unter 180°. Größere Bereiche gehen noch nicht.
- **Kugel- und Schraubgelenke** haben noch keine Grenzen.
- **Unterbaugruppen bleiben starr**, Verschachtelungstiefe bis 6.
- **Keine Kollisionsprüfung.**
- **Maus oder Gumball** verletzen Constraints; das automatische Lösen versucht
  dann zu schließen und meldet gegebenenfalls „Constraints widersprechen sich“.
  `asmdiag` zeigt, ob wirklich ein Widerspruch vorliegt.
- **Plugins und Bibliotheken zusammen aktualisieren.** Nach dem Austausch von
  Dateien immer Blackbyrd3D neu starten.
