"""Beispiel 3: Verjüngter Balken (Kraft + Moment + Schwerkraft).

Ausfuehrung (Entwicklungs-Venv mit PyniteFEA, scipy, matplotlib):

    C:\\Users\\Nutzer\\Blackbyrd3D\\.venv\\Scripts\\python.exe examples\\FEM_TaperedBeam\\build_tapered_beam.py

Legt einen verjuengten Kastenstab an: 1200 mm lang, Breite 120 mm am festen
Ende bis 60 mm am freien Ende, 25 mm dick. Die effektive Flaeche aus Volumen/L
ist 2250 mm^2; das Verhaeltnis 0.750 korrigiert die Biegeinertien konservativ.
Werkstoff Stahl S355; Lasten -800 N quer, -300000 N*mm Moment um die
Breitenachse, Schwerkraft; Fixiert an Anfang i; 20 Stabelemente.

Schreibt Tapered_Beam.byrd, Tapered_Beam_fem_visual.byrd, Berichte und
Diagramm in diesem Ordner.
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

NAME = "Tapered Beam"
L = 1200.0
W_ROOT, W_TIP, H = 120.0, 60.0, 25.0
SCALE = 20.0


def main() -> int:
    fem.REPORT_DIR = HERE
    doc = Document()
    geo = doc.geo

    # closed trapezoid in the XY plane, extruded in Z
    pts = [(0.0, -W_ROOT / 2.0, 0.0), (L, -W_TIP / 2.0, 0.0),
           (L, W_TIP / 2.0, 0.0), (0.0, W_ROOT / 2.0, 0.0)]
    profile = geo.make_polyline(pts, closed=True)
    shape = geo.extrude(profile, (0.0, 0.0, 1.0), H, cap=True)
    doc.add(shape, name=NAME)
    obj = doc.get(NAME)

    geom = fem.analyze_part(obj)
    material = fem.material_from_preset("Stahl S355")
    study = fem.new_study(material, mesh_elements=20)
    study["loads"].append({
        "kind": "force", "axis": "y", "at": "j", "value": -800.0,
    })
    study["loads"].append({
        "kind": "moment", "axis": "z", "at": "j", "value": -300000.0,
    })
    study["loads"].append({"kind": "gravity", "factor": 1.0})
    study["bc"].append({
        "type": "Fixiert", "end": "i",
        "dofs": ["DX", "DY", "DZ", "RX", "RY", "RZ"],
    })

    result = fem.solve_part(obj, study)
    fem.write_report_files(result)
    rel = "examples/FEM_TaperedBeam/"
    result["files"] = {
        "json": rel + "Tapered_Beam_fem.json",
        "markdown": rel + "Tapered_Beam_fem.md",
        "png": rel + "Tapered_Beam_fem.png",
    }
    with open(os.path.join(HERE, "Tapered_Beam_fem.json"), "w",
              encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    text = obj.user_text
    text = ut.with_value(text, fem.KEY_STUDY,
                         json.dumps(study, ensure_ascii=False,
                                    separators=(",", ":")))
    text = ut.with_value(text, fem.KEY_RESULT,
                         json.dumps(result, ensure_ascii=False,
                                    separators=(",", ":")))
    text = ut.with_value(text, fem.KEY_REPORT, rel + "Tapered_Beam_fem.md")
    doc.scene.update(obj.id, user_text=text)
    doc.save(os.path.join(HERE, "Tapered_Beam.byrd"))

    info = fem.visualize_result(doc.scene, obj, result, scale=SCALE,
                                hide_original=True)
    fem.set_json(doc.scene, obj.id, "fem.visual", info)
    doc.save(os.path.join(HERE, "Tapered_Beam_fem_visual.byrd"))

    r = result["results"]
    print("Tapered Beam FEM")
    print(f"  L={fem.fmt_mm(geom['length'])} mm, b_root={fem.fmt_mm(geom['width'])}, "
          f"h={fem.fmt_mm(geom['thickness'])} mm, ratio={geom['area_ratio']:.3f}")
    print(f"  delta={fem.fmt_mm(r['displacement']['max_abs_dy'])} mm, "
          f"M={r['moment']['max_abs_mz_nmm'] / 1000.0:.3f} N*m, "
          f"sigma={r['stresses']['sigma_max_mpa']:.3f} MPa, "
          f"util={r['stresses']['utilization']:.3f}")
    print(f"  visual objects={info['objects']}, max stress={info['max_stress_mpa']:.2f} MPa")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
