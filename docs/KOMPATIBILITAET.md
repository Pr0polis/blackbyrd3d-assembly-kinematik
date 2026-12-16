# Kompatibilität mit Blackbyrd3D

Die Plugins benutzen interne Schnittstellen (siehe `HOOK_SPACEMOUSE.md`). Trage
nach jedem Blackbyrd3D-Update die Ergebnisse des Smoke-Tests ein.

| Datum | Blackbyrd3D Version | Plugin-Version | Start ohne Fehler | asmskel | asmcarry (Hook) | Grenzen (asmstop) | asmreset | asmmate | Bemerkung |
|---|---|---|---|---|---|---|---|---|---|
| 15.12.2026 | 0.17.0 (Python 3.12.10, PySide6 6.12.1, OpenCASCADE 7.9.3.1.1, Windows 11) | 0.1.0 | ja | ja | ja | ja | ja | nicht einzeln geprüft | Erster Stand |
