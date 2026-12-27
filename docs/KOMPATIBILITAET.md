# Kompatibilität mit Blackbyrd3D

Die Plugins benutzen interne Schnittstellen (siehe `HOOK_SPACEMOUSE.md`). Trage
nach jedem Blackbyrd3D-Update die Ergebnisse des Smoke-Tests ein.

| Datum | Blackbyrd3D Version | Plugin-Version | Start ohne Fehler | asmskel | asmcarry (Hook) | Grenzen (asmstop) | asmreset | asmmate | Bemerkung |
|---|---|---|---|---|---|---|---|---|---|
| 15.12.2026 | 0.17.0 (Python 3.12.10, PySide6 6.12.1, OpenCASCADE 7.9.3.1.1, Windows 11) | 0.1.0 | ja | ja | ja | ja | ja | nicht einzeln geprüft | Erster Stand |
| 27.12.2026 | 0.23.0 (PyInstaller-Ausgabe, Python 3.12, Windows 11 AMD64) | 0.2.0 | ja | – | – | – | – | – | FEM-Plugin live an `solarkinematik 06` geprüft: `femneu`, `femdef`, `femfixiert`, `femkraft`, `femnetz`, `femloesen`, `feminfo`, `femergebnis`, `femliste`; Ergebnisse 18.952 mm, 920.000 N·m, 141.065 MPa |
