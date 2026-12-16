# Der SpaceMouse-Hook (asmcarry)

## Wozu

`asmcarry` lässt den ganzen Arm der SpaceMouse folgen. Dafür muss das Plugin in
die Mitnahme-Logik des SpaceMouse-Navigators von Blackbyrd3D eingreifen: Statt
das gewählte Teil frei zu verschieben, soll pro Eingabeschritt eine inverse
Kinematik laufen und die Vorschau liefern.

Die öffentliche Plugin-Schnittstelle (`PluginContext`) bietet dafür keinen
Einstieg. Sie kennt nur Befehle (`ctx.command`), die Szene (`ctx.scene`),
Anfrage-Typen (`ctx.requests()`) und Menüeinträge (`ctx.add_menu_action`).
Deshalb setzt `asmcarry` einen **inoffiziellen Hook**.

## Was genau gemacht wird

Die Klasse `CarryHook` in `plugins/kinematik.py`:

1. Holt den Navigator: `ctx.window.spacemouse` (im Befehl `asmcarry`).
2. Merkt sich die Originalmethoden `sm._carry_by` und `sm.land`.
3. Überschreibt sie **auf der Instanz** (`sm._carry_by = ...`, `sm.land = ...`).
   Ausschalten (`asmcarry` ein zweites Mal) entfernt die Einträge wieder aus
   `sm.__dict__`, und die Klassenmethoden gelten wieder.
4. In der ersetzten `_carry_by(vp, k)`: ruft zuerst die Originalmethode (die
   Mitnahme-Matrix und den Pivot fortschreibt), liest dann `sm._carry` und
   rechnet daraus `ik_pull`. Das Ergebnis geht als `selection.live_preview`
   (Zuordnung Objekt-ID auf 4x4-Matrix) an die Anzeige, der Pivot wird auf den
   tatsächlichen Greifpunkt zurückgesetzt.
5. In der ersetzten `land()`: schreibt die gesammelten Bewegungen einmal in die
   Szene (`carry_commit`), setzt `live_preview` zurück und räumt auf.

## Interne Zugriffe, auf denen der Hook beruht

Das ist die Liste dessen, was bei einem Blackbyrd3D-Update brechen kann. Sie
stammt aus dem Plugin-Code und ist gegen `spacemouse.py` von **Blackbyrd3D
0.17.0** abgeglichen (Python 3.12.10, PySide6 6.12.1).

| Zugriff | Verwendet für |
|---|---|
| `ctx.window.spacemouse` | Navigator-Objekt |
| `sm._carry_by(vp, k)` | Mitnahme-Schritt (Signatur: zwei Argumente) |
| `sm.land()` | Loslassen |
| `sm._carry` (Dict mit `originals`, `matrix`, `pivot`) | Auswahl, Gesamt-Matrix, Greifpunkt |
| `sm._repaint()` | Neu zeichnen |
| `sm.window.scene`, `sm.window.selection.live_preview`, `selection.gumball_pivot` | Vorschau, Gumball nachführen |
| `sm.window.history.discard_checkpoint()` | Undo-Eintrag verwerfen, wenn nichts bewegt wurde |

Weitere interne (nicht als öffentlich dokumentierte) Zugriffe der Plugins, die
bei Updates mitgeprüft werden sollten: `scene.add_listener(fn, kinds=("objects",))`,
`scene.restore` (wird umgehängt), `scene.move`, `scene.replace_shape`,
`scene.batched()`, `scene.model_revision`, `scene.layers._layers` und
`set_locked`, `scene.showing_only`, `scene.visible_objects()`, `scene.block_defs`,
`blackbyrd3d.core.geometry` (Flächen, Kanten, Kurven), `blackbyrd3d.core.user_text`,
`blackbyrd3d.core.scene.GROUP_SEP` und `group_chain`, `blackbyrd3d.commands.base`
(Request-Klassen `TextReq`, `OptionReq`, `SelectReq`).

## Wie die Mitnahme in Blackbyrd3D 0.17.0 abläuft (aus `spacemouse.py`)

- Ein Timer ruft alle 16 ms `move(dt)` auf. Ist etwas gewählt, ruft es
  `self._carry_by(vp, k)`. Der Aufruf geht über das Instanzattribut, deshalb
  wirkt unser Überschreiben auf der Instanz.
- `_carry_by` legt beim ersten Schritt `self._carry` an (`originals`: Objekt-ID
  auf Form, `pivot`, `matrix`) und setzt einen History-Eintrag
  (`history.checkpoint("spacemouse move")`). Danach setzt es in jedem Schritt
  `selection.live_preview` auf die aktuelle Matrix.
- `land()` wird aufgerufen, sobald der Puck zur Ruhe kommt, bei Verbindungsverlust,
  und wenn sich die Auswahl ändert. Es schreibt die Form mit `replace_shape` in
  die Szene und verschiebt den Gumball-Pivot. Bei unveränderter Lage wird der
  History-Eintrag verworfen.
- Die Mitnahme gilt nur, wenn ganze Objekte gewählt sind (`sel.ids`, keine
  `subobjects`), die aktive Ansicht ein Modell ist, die Einstellung
  `spacemouse.selection` an ist und **kein Befehl läuft** (`processor.busy`).

Unser Hook verlässt sich darauf, dass die Originalmethode `_carry_by` zuerst
`_carry` und den History-Eintrag anlegt (wir rufen sie vor der eigenen
Berechnung auf) und dass `land()` den Eintrag verwirft oder füllt.

## Was bei einem Update passieren kann

- **`_carry_by`, `land` oder `_carry` werden umbenannt oder bekommen andere Argumente.**
  Der Hook wirkt nicht mehr: Teile bewegen sich frei, oder `asmcarry` meldet
  einen Fehler. Das Plugin fängt Fehler im Schritt ab und fällt dann auf freie
  Bewegung zurück („asmcarry: Fehler …, Teil bewegt sich frei“). Beim Einschalten
  selbst gibt es noch keine Prüfung.
- **`_carry` bekommt andere Schlüssel.** Dasselbe Verhalten.
- **Die SpaceMouse-Mitnahme wird neu geschrieben.** Der Hook muss neu gebaut
  werden; der Rechenkern bleibt unberührt.

Weil nur `CarryHook` und die Hilfsfunktionen `carry_model` und `carry_commit`
in `kinematik.py` betroffen sind, bleibt der Schaden auf `asmcarry` begrenzt.
`asmdrive` (Antriebe per Befehl) funktioniert unabhängig davon weiter.

## Vorgehen bei jedem Blackbyrd3D-Update

1. **Vorher:** Alles committen und mit einem Tag markieren
   (`git tag vor-update-<Blackbyrd-Version>`), Blackbyrd-Version notieren.
2. **Nach dem Update, Smoke-Test** (jeweils kurz):
   - Start: Im Log steht `Plugins: assembly, kinematik`, ohne Fehlermeldung.
   - `asmskel` auf der Testdatei: Glieder und Gelenke wie vorher.
   - `asmcarry` einschalten, ein Teil wählen, SpaceMouse bewegen: der ganze Arm
     folgt, am Ende erscheint die Statuszeile mit Schrittzahl und Zeiten.
   - Einen Anschlag setzen (`asmstop` zweimal), gegen die Grenze fahren:
     Statuszeile mit `anschlag`.
   - `asmreset`: Arm geht zurück.
   - `asmmate` an zwei Flächen einer Testdatei (prüft Auswahl und Geometrie-API).
3. **Wenn `asmcarry` nicht mehr geht:** In den neuen Quelldateien prüfen, ob
   `SpaceMouseNavigator._carry_by`, `land` und `_carry` noch existieren und
   dieselbe Form haben. Bei Git-Quellen mit `git diff <alte-version>..<neue-version> -- <Pfad>/spacemouse.py`.
   Anpassungen nur in `CarryHook` (`kinematik.py`) machen.
4. **Zwischenlösung:** `asmdrive` für die Antriebe verwenden. Es braucht den
   Hook nicht.

## Empfehlung: offiziellen Hook anfragen

Ein offiziell unterstützter Einstieg würde alle genannten Risiken entfernen. Es
genügt eine kleine, stabile Schnittstelle. Vorschlag für die Anfrage an Jonas:

> Betreff: Plugin-Hook für die SpaceMouse-Mitnahme
>
> Ich entwickle ein Plugin (Assembly/Kinematik). Damit der ganze Arm eines
> Mechanismus der SpaceMouse per inverser Kinematik folgt, ersetze ich bisher
> `SpaceMouseNavigator._carry_by` und `land` auf der Instanz. Das bricht bei
> Umbenennungen. Könnte es einen offiziellen Hook geben, zum Beispiel
>
> - `spacemouse.set_carry_handler(handler)` bzw. ein Entry-Point,
> - `handler.start(carry)` beim Greifen,
> - `handler.step(carry, matrix, pivot)` je Eingabeschritt; Rückgabe: Zuordnung
>   Objekt-ID auf 4x4-Matrix für `live_preview` und optional ein neuer Pivot,
> - `handler.land(carry)` beim Loslassen; Rückgabe `True`, wenn das Plugin die
>   Änderung selbst in die Szene schreibt (ein History-Eintrag),
> - eine Versionskonstante (`SPACEMOUSE_API = 1`) und Feature-Erkennung per
>   `hasattr`.
>
> Die Felder von `carry` (`originals`, `matrix`, `pivot`) sollten dabei stabil
> bleiben. Zusätzlich brauche ich Lese-Zugriff auf `selection`, `scene` und die
> History aus dem Plugin-Kontext.

Da Blackbyrd3D quelloffen (MIT) ist, kann der Vorschlag auch als Issue oder
Pull Request im GitHub-Projekt von Blackbyrd3D gestellt werden. Ein
minimaler Eingriff wäre ein Attribut `carry_handler` am Navigator, das
`_carry_by` und `land` vor ihrer eigenen Arbeit befragen, und eine
Versionskonstante.

Englische Vorlage für ein Issue:

> **Feature request: hook for the SpaceMouse selection carry**
>
> I maintain a plugin (assembly/kinematics, MIT) that makes a whole
> mechanism follow the SpaceMouse through inverse kinematics instead of
> moving one selected part. Today it replaces `SpaceMouseNavigator._carry_by`
> and `land` on the instance and reads `_carry` (`originals`, `matrix`,
> `pivot`), which breaks on any rename (tested with 0.17.0).
>
> Could the navigator offer an official hook, for example
> `navigator.carry_handler` with `start(carry)`, `step(carry, matrix, pivot)`
> returning a `{object_id: 4x4}` live preview (and optionally a new pivot), and
> `land(carry)` returning True if the plugin has written the change itself
> inside the history checkpoint? A constant such as `SPACEMOUSE_API = 1` would
> let plugins detect it. The keys of `carry` should stay stable.

Bis dahin hilft eine kleine Kompatibilitätsprüfung beim Einschalten von
`asmcarry`: `ctx.version` liefert die Programmversion, und ein Vergleich mit
der getesteten Version (0.17.0) sowie ein Test, ob `_carry_by`, `land` und
`_carry` existieren, könnten bei Abweichung eine verständliche Warnung
ausgeben. Sie ist noch nicht eingebaut (siehe `docs/WEITERARBEITEN.md`).
