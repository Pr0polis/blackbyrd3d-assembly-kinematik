# Weiterarbeiten in einem neuen KI-Chat

Diese Datei ist die Vorlage, um an einem späteren Zeitpunkt mit einem KI-Assistenten
(neuer Chat) nahtlos weiterzuarbeiten.

## 1. Dateien an den neuen Chat anhängen

Immer:

- `docs/WEITERARBEITEN.md` (diese Datei) und `README.md`
- `docs/ARCHITEKTUR.md`
- `plugins/_asmmath.py`, `plugins/_asmcore.py`, `plugins/kinematik.py`,
  `plugins/assembly.py` (nur die, die für die Aufgabe nötig sind, siehe unten)
- `tests/test_math.py`

Aus dem Blackbyrd3D-Ordner (nur bei Bedarf): `plugins.py`, `base.py`,
`transform.py`, bei Arbeit an der Mitnahme zusätzlich `spacemouse.py`.
Getestet ist alles mit Blackbyrd3D 0.17.0 (Python 3.12.10).

Dazu die aktuellen Ausgaben aus dem Programm: `asmskel` und `asmlimit` der
Testdatei sowie die Logzeilen, die das Problem zeigen.

Faustregel für den Kontext: Bei Arbeit an Grenzen, Solver oder Antrieben genügen
`_asmmath.py`, `kinematik.py`, `tests/test_math.py` und die Dokumente. Bei Arbeit
am Verbauen genügen `assembly.py` und `_asmcore.py`.

## FEM-Plugin: Prompt zum Weiterarbeiten

```text
Fortfahren am Blackbyrd3D-FEM-Plugin (Stand 2026-12-27).

Projekt: https://github.com/Pr0polis/blackbyrd3d-assembly-kinematik
Lokaler Klon: C:\Users\Nutzer\Documents\blackbyrd3d-assembly-kinematik
Plugin: C:\Users\Nutzer\.blackbyrd3d\plugins\fem.py, _femcore.py, fem_deps.py,
fem_libs\. Tutorial: docs/FEM_TUTORIAL.md; Dokumentation: docs/FEM.md.

Fertig: PyniteFEA-FEM (MIT), Geometrieanalyse mit Loch-Erkennung, Lasten und
Bedingungen, femloesen, femvisual (verformtes, farbiges Netz mit Farblegende),
Beispiele Simple Beam, Hole Beam, Tapered Beam, Solarkinematik.

Wenn du fortsetzt: git pull, lokale Plugins abgleichen; femvisual um Skalen/
Export/echte Kerbspannungen erweitern, Tests und Beispiele in der Live-GUI
prüfen, Dokumentation nachziehen und auf GitHub pushen.
```

## 2. Startprompt (kopieren)

```
Ich entwickle zwei Plugins für Blackbyrd3D: assembly (Teile verbauen mit
Constraints) und kinematik (Skelett, Antriebe, SpaceMouse-Mitnahme, Min/Max-
Grenzen). Der Baggerarm ist nur ein Testbeispiel, alles muss für beliebige
kinematische Baugruppen funktionieren.

Angehängt sind README, Architektur, Weiterarbeit-Anleitung, die Plugin-Dateien
(Stand: Version 0.1.0) und die Offline-Tests. Lies zuerst README.md und
docs/ARCHITEKTUR.md. Der Rechenkern ist _asmmath.py (keine Szene, per Test
prüfbar), die Szenenhilfen sind in _asmcore.py.

Arbeitsweise:
- Schrittweise vorgehen, erst die Ursache klären, dann Code liefern.
- Nicht ständig neue Dateien liefern. Nur geänderte Dateien, vollständig, und
  erst nach bestandenem Offline-Test (python tests/test_math.py).
- Logs und Screenshots genau lesen und zitieren, nichts raten.
- Sag mir, wenn du etwas aus Git oder aus dem Blackbyrd-Ordner brauchst.
- Eine kurze Rückmeldung am Ende jeder Antwort: was geprüft ist, was nicht.

Aufgabe: <hier die Aufgabe eintragen>
```

## 3. Aktueller Stand (Version 0.1.0)

Fertig und getestet:

- Verbauen: `asmmate`, `asmjoin`, `asmangle`, `asmground`, `asmsolve`, `asmauto`,
  Fits (`asmteach`, `asmfit`, `asmdup`)
- Kinematik: Skelett (`asmskel`), Antriebe (`asmdrive`), SpaceMouse-Mitnahme
  (`asmcarry`) mit inverser Kinematik
- Grenzen: `asmstop` (Anschlag speichern), `asmoff` / `asmon`, `asmfree`,
  `asmlimit`; Erzwingen in `asmcarry` und `asmdrive` (Aktivmengen-Verfahren,
  Gleiten an der Grenze)
- `asmreset` / `asmhome`: Rückkehr zur Ausgangslage
- Offline-Tests für Solver, Antrieb, Grenzen, Zuordnung

Bekannte Einschränkungen: siehe README, Abschnitt „Grenzen und Hinweise“.

## 4. Offene Punkte (Reihenfolge nach Vorschlag)

1. **Gelenk-Identität aus den Constraints statt aus der Bewegung.** Das Skelett
   hängt von der Stellung ab; in Totpunkten verschmelzen Glieder, und Nummern
   ändern sich. Ziel: Gelenke stabil aus den Constraints bestimmen.
2. **`asmdrive` mit Grenzen im Programm testen** (Offline läuft es).
3. **Bereich über 180° bei Drehgrenzen** und einseitige Drehgrenzen (fortlaufende
   Winkelverfolgung `qu`).
4. **Die Meldung `spannung`** untersuchen: In welchen Stellungen entsteht sie,
   und lässt sich der Schritt retten?
5. **Offizieller SpaceMouse-Hook** (Issue im Blackbyrd3D-Projekt, Vorlage in
   `docs/HOOK_SPACEMOUSE.md`) und eine Kompatibilitätsprüfung beim Einschalten
   von `asmcarry` (`ctx.version`, Existenz von `_carry_by`, `land`, `_carry`).
6. **Grenzen für Kugel- und Schraubgelenke**, weitere Gelenkarten.
7. **3D-Skelett als Skizze und Variablen** (parametrische Steuerung).
8. **Kollisionsberechnung** (bewusst zurückgestellt).
9. **Weitere Aufteilung**, sobald `_asmmath.py` über 2 000 Zeilen wächst
   (`_asmlimits.py`, `_asmskel.py`).

## 5. Prompt-Vorlagen

**Fehlerbericht**

```
Fehler in <Befehl>. Erwartet: <...>. Passiert: <...>.
Reihenfolge der Schritte: <...>. Datei: <Name>, Stellung: <...>.
Anbei: Log (vollständig ab dem Start), asmskel, asmlimit.
Bitte zuerst die Ursache klären und mir sagen, was du noch brauchst.
Kein Code, bevor die Ursache feststeht.
```

**Neue Funktion**

```
Ich möchte <Funktion>. Bitte erst vorschlagen, wo im Code sie hingehört
(siehe Erweiterungspunkte in ARCHITEKTUR.md) und welche Tests nötig sind.
Dann umsetzen, Offline-Test ergänzen und ausführen, erst dann liefern.
```

**Neue Gelenkart oder Constraint-Art**

```
Neue <Gelenkart/Constraint-Art>: <Beschreibung, Freiheitsgrade>.
Bitte nach der Tabelle „Erweiterungspunkte“ in ARCHITEKTUR.md vorgehen:
Residuum, Skelett-Erkennung, Antrieb, Grenzen. Je ein Test pro Stufe.
```

**Performance**

```
Die Mitnahme ruckelt bei <Modell>. Hier ein Log (Schritte, ms im Mittel, max).
Bitte den Rechenkern offline mit einem ähnlichen Modell profilieren und mir
sagen, wo die Zeit liegt, bevor du etwas änderst.
```

**Update von Blackbyrd3D**

```
Blackbyrd3D wurde aktualisiert (alt: <Version>, neu: <Version>). Anbei die
neue spacemouse.py, plugins.py und base.py. Bitte prüfen, ob die Zugriffe aus
docs/HOOK_SPACEMOUSE.md noch passen, und nur CarryHook anpassen.
```

**Review und Dokumentation**

```
Bitte README.md, ARCHITEKTUR.md und CHANGELOG.md mit dem aktuellen Code
abgleichen und Abweichungen nennen. Nichts erfinden: was du nicht im Code oder
im Log siehst, als „nicht geprüft“ kennzeichnen.
```

## 6. Regeln, die sich bewährt haben

- Erst klären, dann programmieren. Ursache nennen und belegen, bevor Code kommt.
- Eine Änderung pro Schritt, danach testen. Vollständige Dateien nur nach Test.
- Immer `python tests/test_math.py` laufen lassen und das Ergebnis nennen.
- Nach Dateiaustausch Blackbyrd3D komplett neu starten.
- Der Anwender testet im Programm und liefert Logs; bei Ruckeln zuerst im Log
  die Statuszeile von `asmcarry` lesen (Schritte, ms im Mittel, Status).
- Feldnamen: `user_text`, `max_count`, `rubber_from`, `preview_fn`. Ältere
  Auszüge ohne Unterstriche waren irreführend.
