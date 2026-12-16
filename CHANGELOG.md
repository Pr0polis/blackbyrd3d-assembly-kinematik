# Änderungen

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
