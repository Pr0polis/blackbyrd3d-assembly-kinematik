# Beispiel: Governor (Fliehkraftregler)
![Governor](Governor.png)
Ein Beispiel fuer das Assembly- und Kinematik-Plugin mit **zwei Schleifen**. Der Slider laeuft auf der Welle, zwei Lenker ziehen die Kugeln nach oben oder unten, und der Rotor dreht sich um die Welle.

Dateien in diesem Ordner:

- `Governor.stp` - die Einzelteile als Geometrie (7 Teile), zum Selbstbauen.
- `Governor.byrd` - das fertig verbaute Modell mit allen Constraints und der Grenze am Slider.

## 1. Fertiges Modell ausprobieren

1. Plugin installieren (siehe Haupt-README), Blackbyrd3D starten.
2. `Governor.byrd` oeffnen.
3. `asmskel` eingeben. Erwartet: 7 Koerper, 7 Glieder, 8 Gelenke, 2 Schleifen, 2 Freiheitsgrade.
4. `asmcarry` einschalten (braucht eine SpaceMouse), ein Teil am Arm waehlen und den Puck bewegen. Ohne SpaceMouse: `asmdrive`, Antrieb waehlen und in Schritten verfahren.

## 2. Selbst zusammenbauen

### Vorbereitung

1. Neues Dokument, `Governor.stp` oeffnen. Es kommen 7 Teile: `Shaft`, `Solid 01`, `Slider`, `Link` (2x), `Sphere_Link` (2x).
2. Falls die Teile als ein Block kommen: `explodeblock`.
3. Die beiden Links und die beiden Kugelteile in `Link(1)`, `Link(2)`, `Sphere_Link(1)`, `Sphere_Link(2)` umbenennen, damit die Meldungen lesbar bleiben.
4. `Shaft` fixieren: Teil sperren (Schloss in der Struktur-Ansicht) oder `asmground`.

### Verbinden mit `asmmate`

`asmmate` fragt nacheinander zwei Flaechen. Zuerst die Flaeche am Teil, das bleibt (A), dann die Flaeche am Teil, das sich bewegt (B). Bei Ebene auf Ebene gibst du den Abstand ein (Enter = nur parallel, 0 = Flaechen liegen aufeinander). Bei Achse auf Achse bedeutet 0: koaxial. Danach Vorschau pruefen (Flip, Offset) und mit Enter abschliessen.

Nach dem Bauplan unten sind es 13 Constraints:

| Bewegtes Teil | Constraint | Partner |
| --- | --- | --- |
| Solid 01 | Ebene, Mate | Shaft |
| Solid 01 | Achse, koaxial | Shaft |
| Solid 01 | Achse, koaxial | Sphere_Link(2) |
| Solid 01 | Ebene, Mate | Sphere_Link(2) |
| Slider | Achse, koaxial | Shaft |
| Slider | Achse, koaxial | Link(1) |
| Slider | Ebene, Mate | Link(2) |
| Link(1) | Ebene, Mate | Slider |
| Link(1) | Ebene, Mate | Sphere_Link(1) |
| Link(2) | Achse, koaxial | Slider |
| Link(2) | Achse, koaxial | Sphere_Link(2) |
| Sphere_Link(1) | Achse, koaxial | Solid 01 |
| Sphere_Link(1) | Achse, koaxial | Link(1) |

Empfohlene Reihenfolge: Solid 01 auf die Shaft, Slider auf die Shaft, dann Link(1), Sphere_Link(1), Link(2) und zuletzt der Rest. Bei den Achsen waehlst du jeweils die Zylinderflaeche des Bolzens und der Bohrung.

Zwischendurch zeigt `asmlist` die Freiheitsgrade je Ebene. Nach dem letzten Constraint muss dort stehen: 13 Constraint(s), 7 Koerper, 0 Freiheitsgrad(e) offen.

### Pruefen

- `asmskel`: 7 Glieder, 8 Gelenke, 2 Schleifen, 2 Freiheitsgrade. Der Slider haengt als Zylindergelenk (Drehen + Schieben) an der Shaft.
- `asmdiag`: keine Widersprueche.
- Hinweis: In `asmlist` steht bei `Sphere_Link(2)` "nicht verbaut". Das ist normal, denn seine Constraints liegen an den Partnerteilen.

## 3. Den Slider begrenzen (Kurzanleitung)

Das Plugin kann den Hub des Sliders nicht direkt begrenzen, weil der Slider ein Zylindergelenk ist. Du begrenzt stattdessen den Winkel des Gelenks Slider-Link(1). Das begrenzt den Slider mittelbar. Du brauchst zwei Endlagen, oben und unten.

### Vorbereitung

1. `asmlimit` zeigt, ob schon Grenzen stehen.
2. Alte Grenzen loeschen: `asmfree`, Slider waehlen, Gelenk 1 waehlen, Option `Both`.
3. Mit `asmcarry` (SpaceMouse) oder `asmdrive` fahren. Nicht mit dem Gumball, der prueft die Grenzen nicht.

### Erste Endlage (oben)

1. Slider in die hoechste erlaubte Lage fahren.
2. `asmstop` eingeben und den **Slider** anklicken.
3. Bei "Gelenk Nummer" **1** eingeben (Slider-Link(1)) und mit Enter bestaetigen.
4. Bei "Anschlag speichern ... (Yes/No)" **Yes**. Der Hinweis "wirkt erst, wenn auch der andere gesetzt ist" ist normal.

### Zweite Endlage (unten)

1. Slider in die tiefste erlaubte Lage fahren.
2. Wieder `asmstop`, Slider anklicken, **1** eingeben, **Yes**.

### Pruefen

- `asmlimit` zeigt bei Slider-Link(1) Min und Max.
- Mit `asmcarry` gegen beide Enden fahren: in der Meldung steht "Anschlaege" mit der Trefferzahl.

### Haeufige Fehler

- Fuer beide Enden dieselbe Nummer (1) waehlen. Die 2 ist nur die Spiegelseite (Link(2)).
- Nur ein Ende gesetzt: dann wirkt die Grenze nicht.
- Dritter Versuch ohne Loeschen: Sind beide Enden gesetzt, ersetzt der neue Wert das naehere Ende. Vorher `asmfree`.
- Gumball benutzt: mit `asmcarry` oder `asmdrive` testen.
- Grenze zeitweise ausschalten: `asmoff`, wieder einschalten: `asmon`. Die Werte bleiben gespeichert.
- Nach dem Setzen das Modell speichern, sonst fehlt die Grenze in `Governor.byrd`.

Ein Anschlag in mm direkt auf dem Hub ist in dieser Version noch nicht moeglich.
