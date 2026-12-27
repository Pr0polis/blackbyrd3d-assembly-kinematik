"""Runtime dependency path for the FEM plugin in the installed Blackbyrd app.

The installed PyInstaller build carries its own Python 3.12 runtime, so the
vendored wheels under ``fem_libs`` (next to this file) are put on ``sys.path``.
This tiny plugin is loaded by the ``plugins`` command just like the FEM plugin;
it is harmless on a fresh start where ``fem.py`` also adds the same path.
"""

import os
import sys


def blackbyrd3d_plugin(ctx):
    here = os.path.dirname(os.path.abspath(__file__))
    libs = os.path.join(here, "fem_libs")
    # The vendored wheels are cp312 wheels for the installed PyInstaller app.
    # A development Python (e.g. 3.14) uses its own installed dependencies.
    if (os.path.isdir(libs) and sys.version_info[:2] == (3, 12)
            and libs not in sys.path):
        sys.path.insert(0, libs)
