# Architektur

## Überblick

```
                 +----------------------+
                 |    _asmmath.py       |   reine Mathematik, kein Blackbyrd-Import
                 | Solver, Skelett,     |   (numpy, json, math, time)
                 | Antriebe, ik_pull,   |
                 | Grenzen              |
                 +----------+-----------+
                            ^
                 +----------+-----------+
                 |    _asmcore.py       |   Szenenbezug: load(), build_levels(),
                 | gemeinsame Hilfen    |   hold(), move_ids(), select(), state
                 +----+------------+----+
                      ^            ^
        +-------------+--+      +--+--------------+
        |  assembly.py   |      |  kinematik.py   |
        | verbauen       |      | Skelett, Antrieb|
        | (Constraints)  |      | Mitnahme, Grenzen|
        +----------------+      +-----------------+
```

Die Pfeile zeigen, wer wen importiert. Der Rechenkern kennt weder Szene noch
Blackbyrd3D. Beide Plugins importieren die Bibliotheken über den
Plugin-Ordner (`sys.path`); Python lädt jede Bibliothek nur einmal, deshalb
teilen sich die Plugins `state`, `orphans` und die Szene aus `_asmcore.py`.

## Warum aufgeteilt?

Vorher war alles eine Datei mit rund 3 700 Zeilen und 25 Befehlen. Der
Hauptteil lag in einer einzigen Funktion `blackbyrd3d_plugin`, in der die
Hilfsfunktionen als verschachtelte Funktionen standen (Closures).

**Übersichtlichkeit und Handhabbarkeit.** Das Verbauen (Constraints setzen,
lösen, Fits) und die Kinematik (Skelett, Antriebe, Mitnahme, Grenzen) haben nur
die Constraint-Daten gemeinsam. Mit getrennten Dateien lässt sich an der
Kinematik arbeiten, ohne das bewährte Verbauen zu berühren. Zugleich passt die
Arbeit mit einem KI-Assistenten besser in dessen Kontext: Für Grenzen und
Solver genügen `_asmmath.py` und `kinematik.py`.

**Performance (ehrlich betrachtet).** Die Aufteilung allein macht die
Berechnung nicht schneller. Sie hilft aus diesen Gründen:

- Der heiße Pfad (ein SpaceMouse-Schritt) läuft nur durch `_asmmath.py` und die
  Klasse `CarryHook` in `kinematik.py`. Szenenzugriffe passieren dabei nur für
  die Vorschau; geschrieben wird einmal beim Loslassen.
- Der Rechenkern ist reine numpy-Mathematik ohne Szene. Er lässt sich
  deshalb getrennt profilieren und optimieren (Vektorisierung, Caching,
  später eventuell Beschleunigung), und `tests/test_math.py` prüft ihn ohne
  Blackbyrd3D.
- Die Laufzeit kommt aus dem Verfahren: Die numerische Ableitung wird pro
  Variable nur für die berührten Constraints gerechnet, die Zerlegung wird
  über mehrere Schritte wiederverwendet, überzählige Constraints werden vorher
  entfernt (`prune_constraints`), die inverse Kinematik läuft im Nullraum mit
  Zeitbudget (`budget=0.03` s, höchstens 3 Iterationen), und das Modell wird
  einmal pro Mitnahme gebaut (rund 50 ms).
- Gemessen (Bagger, 30 Objekte): 3 bis 25 ms je Schritt, mit und ohne Grenzen
  etwa gleich. Die Grenzenprüfung kostet keine spürbare Zeit.

**Vereinfachung der Programmierung.**

- Die Hilfen standen vorher als Closures in der Plugin-Funktion und waren von
  außen nicht erreichbar. Jetzt sind sie Funktionen auf Modulebene mit
  expliziten Argumenten.
- Reine Funktionen sind testbar; die Tests laufen ohne Blackbyrd3D.
- Jede Datei hat eine Aufgabe. Zustand liegt nur in `_asmcore.state`.

**Erweiterungsfähigkeit.** Sollen später viele weitere kinematische Constraints
und Gelenkarten dazukommen, gibt es feste Anknüpfungspunkte (nächster
Abschnitt). Weitere Plugins (zum Beispiel für Kollisionen) importieren dieselben
Bibliotheken, ohne die bestehenden Dateien zu ändern.

## Datenfluss in kurz

1. Befehle in `assembly.py` schreiben Constraints als JSON in den `user_text`
   der Teile (`asm.c:...`).
2. `_asmcore.load()` liest sie, rekonstruiert Geometrie-Bezüge und liefert
   Constraint-Dicts (`kind`, `a`, `b`, `pa`, `da`, `pb`, `db`, ...).
3. `build_levels()` ordnet sie nach Gruppenebene (Unterbaugruppen sind starr).
4. `_asmmath.analyze_skeleton()` bildet Glieder und Gelenke aus der
   Nullraum-Analyse der Jacobi-Matrix an der aktuellen Lage.
5. `build_drive_model()` wählt Antriebe und baut das Modell (`st`) für
   `drive_move()` (asmdrive) und `ik_pull()` (asmcarry).
6. Grenzen (`asm.lim:...`) werden beim Modellbau als `st["limits"]` angehängt
   und in beiden Pfaden geprüft.

## Erweiterungspunkte

| Aufgabe | Wo | Was zu tun ist |
|---|---|---|
| Neue Constraint-Art (z. B. Zahnrad, Seil, Kurvenscheibe) | `_asmmath._con_res` | Residuum für die neue `kind` ergänzen; Anfangsschätzung in `_initial_guess` falls nötig |
| Befehl dazu | `assembly.py` | Befehl nach dem Muster von `asmmate` oder `asmjoin`; JSON mit `store()` in den `user_text` schreiben |
| Wiederherstellen beim Laden | `_asmcore.load` | Neue `t`-Werte aus dem JSON in ein Constraint-Dict umsetzen |
| Neue Gelenkart (Kugel, Schraube, Planar) | `_asmmath.analyze_skeleton` | Typ-Erkennung ergänzen (heute: Dreh-, Schiebe-, Zylinder-, Schraubgelenk) |
| Antrieb dafür | `_asmmath.make_drive`, `pick_drivers` | Antriebsform und Reihenfolge |
| Grenzen dafür | `_asmmath.joint_state`, `limit_eval`, `limit_u` | Koordinate, Ableitung nach dem Zustand, erlaubter Bereich |
| Neuer Kinematik-Befehl | `kinematik.py` | Befehl mit `@ctx.command(...)`; Hilfen aus `_asmcore` und `_asmmath` |
| Ganz neue Funktion (z. B. Kollision) | neue Plugin-Datei | Datei mit `blackbyrd3d_plugin(ctx)`; gleiche Importzeilen wie in `kinematik.py` |

Regeln:

- `_asmmath.py` importiert nichts aus Blackbyrd3D.
- Der Zustand (`state`, `orphans`) bleibt in `_asmcore.py`.
- Szenenänderungen laufen immer über `hold(scene)`, damit der Auto-Listener sie
  ignoriert, und Bewegungen über `move_ids()`.
- Zu jeder Änderung am Kern gehört ein Test in `tests/test_math.py`.
- Wird `_asmmath.py` über etwa 2 000 Zeilen groß, abspalten: Grenzen
  (`joint_state`, `limit_*`, `merge_end`, `find_limit`) als `_asmlimits.py`,
  Skelett und Antriebe als `_asmskel.py`. Die Schnittstelle ändert sich dabei nicht,
  weil Plugins die Namen per `from ... import *` holen.

## Wichtige Konventionen im Code

- Koordinate eines Gelenks: Drehgelenk = Winkel von Glied b gegen Glied a in rad
  (umlauffrei geprüft), Schiebegelenk = Hub in mm. Gemessen wird am Constraint-Anker
  mit dem größten Abstand von der Achse.
- Grenzen werden als `lo` und `hi` in einer festen Richtung (kleineres
  UID-Listenglied = A) gespeichert; bei Bedarf wird das Vorzeichen gedreht
  (`lim_to_joint`).
- Erlaubte Verletzung: Steht ein Gelenk schon außerhalb, darf es nicht weiter
  hinaus (`allow` je Grenze, sinkt nur nach innen).
- Das Skelett ist stellungsabhängig; Zuordnung gespeicherter Grenzen zu einem
  Gelenk über den Schlüssel (Hash der UID-Listen) und, wenn Glieder gewachsen
  sind, über Teilmengen (`find_limit`).
