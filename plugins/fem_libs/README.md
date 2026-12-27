# Vendored FEM dependencies (cp312)

This folder contains the Python 3.12 wheels used by the installed PyInstaller
build of Blackbyrd3D 0.23.0. `plugins/fem.py` and `plugins/fem_deps.py` put it
on `sys.path` only when the running interpreter is Python 3.12.

Core packages:

- PyniteFEA 3.4.0 (MIT) – 3D frame FEM
- scipy 1.18.1 (BSD-3-Clause)
- matplotlib 3.11.2 (PSF/BSD)
- prettytable 3.19.0 (MIT)
- numpy 2.5.5 (BSD-3-Clause) – included so the plugin is self-contained in a
  plain Python 3.12 process; the installed app also brings its own numpy
- Pillow 13.0.0, fontTools 4.69.1, contourpy 1.4.0, cycler 0.12.1,
  kiwisolver 1.5.1, packaging 26.4, pyparsing 3.3.4, python-dateutil 4.0.0,
  tzdata 2026.6, wcwidth 0.9.6

`plistlib.py` is copied from the Python 3.12 standard library because the
bundled Matplotlib `font_manager` imports it and the PyInstaller app does not
ship that module. `pylab.py` is the small matplotlib compatibility shim.

The wheels were installed with:

```powershell
uv pip install --python-version 3.12 --target . `
  PyniteFEA==3.4.0 scipy prettytable matplotlib
```

Do not use these cp312 binaries from a Python 3.13/3.14 virtualenv; install
the packages normally there (see `docs/FEM.md`).
