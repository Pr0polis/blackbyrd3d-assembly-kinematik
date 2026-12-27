"""Beispiel 2: Loch-Balken (zwei Endlöcher, Druckkraft + Schwerkraft).

Ausfuehrung (Entwicklungs-Venv mit PyniteFEA, scipy, matplotlib):

    C:\\Users\\Nutzer\\Blackbyrd3D\\.venv\\Scripts\\python.exe examples\\FEM_HoleBeam\\build_hole_beam.py

Legt einen 1000 x 100 x 20 mm Kastenstab mit zwei R25-Loechern bei x=100 und
x=900 an. Das FEM-Plugin erkennt die beiden Endloecher als Stab-Endpunkte
(Lochmitte zu Lochmitte = 800 mm) und rechnet Stahl S235 mit:

- Druckkraft -0.02 MPa (= N/mm^2), normal zur Platte -> Linienlast -2 N/mm
- Schwerkraft (Selbstgewicht, Faktor 1)
- Fixiert an Anfang i
- 20 Stabelemente

Schreibt Hole_Beam.byrd, Hole_Beam_fem_visual.byrd (mit femvisual-Objekten),
Berichte und Diagramm in diesem Ordner.
"""

from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PLUGINS = os.path.join(REPO, "plugins")
if PLUGINS not in sys.path:
    sys.path.insert(0, PLUGINS)

import _femcore as fem  # noqa: E402
from blackbyrd3d.core import user_text as ut  # noqa: E402
from blackbyrd3d.scripting import Document  # noqa: E402

NAME = "Hole Beam"
L, B, H = 1000.0, 100.0, 20.0
HOLE_X = (100.0, 900.0)
HOLE_R = 25.0
SCALE = 20.0


def main() -> int:
    fem.REPORT_DIR = HERE
    doc = Document()
    geo = doc.geo

    shape = geo.make_box((0.0, 0.0, 0.0), L, B, H)
    for x in HOLE_X:
        cyl = geo.make_cylinder((x, B / 2.0, -10.0), HOLE_R, 40.0,
                                (0.0, 0.0, 1.0))
        shape = geo.boolean_difference(shape, cyl)
    doc.add(shape, name=NAME)
    obj = doc.get(NAME)

    geom = fem.analyze_part(obj)
    material = fem.material_from_preset("Stahl S235")
    study = fem.new_study(material, mesh_elements=20)
    study["loads"].append({
        "kind": "pressure", "axis": "y", "value": -0.02,
    })
    study["loads"].append({"kind": "gravity", "factor": 1.0})
    study["bc"].append({
        "type": "Fixiert", "end": "i",
        "dofs": ["DX", "DY", "DZ", "RX", "RY", "RZ"],
    })

    result = fem.solve_part(obj, study)
    fem.write_report_files(result)
    rel = "examples/FEM_HoleBeam/"
    result["files"] = {
        "json": rel + "Hole_Beam_fem.json",
        "markdown": rel + "Hole_Beam_fem.md",
        "png": rel + "Hole_Beam_fem.png",
    }
    with open(os.path.join(HERE, "Hole_Beam_fem.json"), "w",
              encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    text = obj.user_text
    text = ut.with_value(text, fem.KEY_STUDY,
                         json.dumps(study, ensure_ascii=False,
                                    separators=(",", ":")))
    text = ut.with_value(text, fem.KEY_RESULT,
                         json.dumps(result, ensure_ascii=False,
                                    separators=(",", ":")))
    text = ut.with_value(text, fem.KEY_REPORT, rel + "Hole_Beam_fem.md")
    doc.scene.update(obj.id, user_text=text)
    doc.save(os.path.join(HERE, "Hole_Beam.byrd"))

    info = fem.visualize_result(doc.scene, obj, result, scale=SCALE,
                                hide_original=True)
    fem.set_json(doc.scene, obj.id, "fem.visual", info)
    doc.save(os.path.join(HERE, "Hole_Beam_fem_visual.byrd"))

    r = result["results"]
    print("Hole Beam FEM")
    print(f"  L={fem.fmt_mm(geom['length'])} mm (Lochmitte zu Lochmitte), "
          f"b={fem.fmt_mm(geom['width'])}, h={fem.fmt_mm(geom['thickness'])} mm, "
          f"ratio={geom['area_ratio']:.3f}")
    print(f"  delta={fem.fmt_mm(r['displacement']['max_abs_dy'])} mm, "
          f"M={r['moment']['max_abs_mz_nmm'] / 1000.0:.3f} N*m, "
          f"sigma={r['stresses']['sigma_max_mpa']:.3f} MPa, "
          f"util={r['stresses']['utilization']:.3f}")
    print(f"  visual objects={info['objects']}, max stress={info['max_stress_mpa']:.2f} MPa")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
