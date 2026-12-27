"""Erzeugt das einfache FEM-Balken-Beispiel und prueft es gegen die Analytik.

Ausfuehrung (Entwicklungs-Venv mit PyniteFEA, scipy, matplotlib):

    C:\\Users\\Nutzer\\Blackbyrd3D\\.venv\\Scripts\\python.exe examples\\FEM_SimpleBeam\\build_simple_beam.py

Das Skript legt einen 1000 x 100 x 20 mm Kastenstab an, speichert eine
FEM-Studie (Stahl S235, 20 Stabelemente, Fixiert an i, -1000 N lokal Y am
Ende j), rechnet mit PyniteFEA und schreibt `Simple_Beam.byrd`,
`Simple_Beam_fem.md/.json/.png` in diesem Ordner. Es vergleicht die
Ausgabe mit der geschlossenen Kastenbalken-Formel:

    delta = P*L^3 / (3*E*I)     I = b*h^3/12 (Biegung quer zur Platte)
    M     = P*L
    sigma = M / (b*h^2/6)
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PLUGINS = os.path.join(REPO, "plugins")
if PLUGINS not in sys.path:
    sys.path.insert(0, PLUGINS)

import _femcore as fem  # noqa: E402

from blackbyrd3d.core import user_text as ut  # noqa: E402
from blackbyrd3d.scripting import Document  # noqa: E402

NAME = "Simple Beam"
L, B, H = 1000.0, 100.0, 20.0
E_STEEL, FY_STEEL, RHO_STEEL = 210000.0, 235.0, 7850.0
P_LOAD = 1000.0  # N, negativ = -1000 N lokal Y


def main() -> int:
    fem.REPORT_DIR = HERE

    doc = Document()
    geo = doc.geo
    shape = geo.make_box((0.0, 0.0, 0.0), L, B, H)
    doc.add(shape, name=NAME)
    obj = doc.get(NAME)

    geom = fem.analyze_part(obj)
    material = fem.material_from_preset("Stahl S235")
    study = fem.new_study(material, mesh_elements=20)
    study["loads"].append({
        "kind": "force", "axis": "y", "at": "j", "value": -P_LOAD,
    })
    study["bc"].append({
        "type": "Fixiert", "end": "i",
        "dofs": ["DX", "DY", "DZ", "RX", "RY", "RZ"],
    })

    result = fem.solve_part(obj, study)
    files = fem.write_report_files(result)

    # portable paths for the example folder (write_report_files used HERE)
    rel = "examples/FEM_SimpleBeam/"
    result["files"] = {
        "json": rel + "Simple_Beam_fem.json",
        "markdown": rel + "Simple_Beam_fem.md",
        "png": rel + "Simple_Beam_fem.png",
    }
    with open(os.path.join(HERE, "Simple_Beam_fem.json"), "w",
              encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    text = obj.user_text
    text = ut.with_value(text, fem.KEY_STUDY,
                         json.dumps(study, ensure_ascii=False,
                                    separators=(",", ":")))
    text = ut.with_value(text, fem.KEY_RESULT,
                         json.dumps(result, ensure_ascii=False,
                                    separators=(",", ":")))
    text = ut.with_value(text, fem.KEY_REPORT, rel + "Simple_Beam_fem.md")
    doc.scene.update(obj.id, user_text=text)

    byrd_path = os.path.join(HERE, "Simple_Beam.byrd")
    doc.save(byrd_path)

    res = result["results"]
    d = res["displacement"]["max_abs_dy"]
    m = res["moment"]["max_abs_mz_nmm"] / 1000.0  # N*m
    sigma = res["stresses"]["sigma_max_mpa"]
    util = res["stresses"]["utilization"]

    # analytical cantilever values (mm, N, MPa)
    A = B * H
    Iz = B * H ** 3 / 12.0
    Iy = H * B ** 3 / 12.0
    delta_exact = P_LOAD * L ** 3 / (3.0 * E_STEEL * Iz)
    moment_exact_nmm = P_LOAD * L
    sigma_exact = moment_exact_nmm / (B * H ** 2 / 6.0)
    util_exact = sigma_exact / FY_STEEL

    err = max(
        abs(d - delta_exact) / delta_exact,
        abs(m * 1000.0 - moment_exact_nmm) / moment_exact_nmm,
        abs(sigma - sigma_exact) / sigma_exact,
    )

    print("Simple Beam FEM proof")
    print(f"  L x b x h = {fem.fmt_mm(geom['length'])} x {fem.fmt_mm(geom['width'])} x "
          f"{fem.fmt_mm(geom['thickness'])} mm")
    print(f"  A = {geom['section']['A']:.2f} mm^2, Iz = {Iz:.2f}, Iy = {Iy:.2f} mm^4")
    print(f"  FEM  delta = {fem.fmt_mm(d)} mm   | analytical = {fem.fmt_mm(delta_exact)} mm")
    print(f"  FEM  M     = {m:.6f} N*m  | analytical = {moment_exact_nmm / 1000.0:.6f} N*m")
    print(f"  FEM  sigma = {sigma:.6f} MPa | analytical = {sigma_exact:.6f} MPa")
    print(f"  FEM  util  = {util:.6f}     | analytical = {util_exact:.6f}")
    print(f"  max relative error = {err:.3e}")
    print(f"  files: {byrd_path}")
    print(f"          {files['markdown']}")
    print(f"          {files['json']}")
    print(f"          {files['png']}")
    assert err < 1e-6, f"Analytical check failed: {err}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
