"""Open-source FEM helpers for the Blackbyrd3D plugin ``fem.py``.

The command names and the workflow follow the Simulation ribbon of Solid Edge
(Neue Berechnung, Kraft, Druckkraft, Moment, Verschiebung, Schwerkraft,
Bedingung, Vernetzung, Berechnen, Ergebnisse).  Solid Edge itself is proprietary;
the solver used here is PyniteFEA, which is MIT licensed, and the geometry comes
from Blackbyrd3D's own scene objects.

Units are always the Blackbyrd model units in mm, with forces in N and stresses
in MPa (N/mm^2).  A beam-like part is idealised from its actual tessellated
geometry: principal axes, outer width/thickness, pivot holes if present, and
volume.  Holes are used as the beam end points when the two outermost holes are
near the part ends; otherwise the outer ends are used.
"""

from __future__ import annotations

import json
import math
import os
import re
from datetime import datetime
from typing import Any

import numpy as np

from blackbyrd3d.core import geometry as g
from blackbyrd3d.core import mating
from blackbyrd3d.core import user_text as ut

# --------------------------------------------------------------------------
# Constants / material presets
# --------------------------------------------------------------------------

KEY_STUDY = "fem.study"
KEY_RESULT = "fem.result"
KEY_REPORT = "fem.report"

REPORT_DIR = os.path.join(os.path.expanduser("~"), "Documents",
                          "FEM_blackbyrd")

# Material presets in N/mm^2 / kg/m^3, oriented on common steel/aluminium data.
# density is kept in kg/m^3 and converted to weight density (N/mm^3) for Pynite.
MATERIAL_PRESETS = {
    "Stahl S235": {
        "name": "Stahl S235", "E": 210000.0, "nu": 0.30,
        "fy": 235.0, "density": 7850.0,
    },
    "Stahl S355": {
        "name": "Stahl S355", "E": 210000.0, "nu": 0.30,
        "fy": 355.0, "density": 7850.0,
    },
    "Aluminium 6061-T6": {
        "name": "Aluminium 6061-T6", "E": 68900.0, "nu": 0.33,
        "fy": 240.0, "density": 2700.0,
    },
    "Aluminium 6060": {
        "name": "Aluminium 6060", "E": 69000.0, "nu": 0.33,
        "fy": 160.0, "density": 2700.0,
    },
    "Beton C20/25": {
        "name": "Beton C20/25", "E": 28000.0, "nu": 0.20,
        "fy": None, "density": 2500.0,
    },
}

MATERIAL_CHOICES = list(MATERIAL_PRESETS.keys()) + ["Benutzerdefiniert"]

G_ACCELERATION = 9.80665

# --------------------------------------------------------------------------
# user_text / JSON helpers
# --------------------------------------------------------------------------

def _json_dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def get_json(obj, key: str) -> dict | None:
    raw = ut.value_of(obj.user_text, key)
    if not raw:
        return None
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def set_key(scene, obj_id: str, key: str, value: str) -> None:
    obj = scene.get(obj_id)
    if obj is None:
        return
    scene.update(obj_id, user_text=ut.with_value(obj.user_text, key, value))


def set_json(scene, obj_id: str, key: str, data: dict | None) -> None:
    set_key(scene, obj_id, key,
            "" if data is None else _json_dumps(data))


def remove_keys(scene, obj_id: str, keys: tuple[str, ...]) -> int:
    obj = scene.get(obj_id)
    if obj is None:
        return 0
    text = obj.user_text
    removed = 0
    for key in keys:
        if ut.value_of(text, key) is not None:
            removed += 1
        text = ut.with_value(text, key, "")
    if removed:
        scene.update(obj_id, user_text=text)
    return removed


def load_study(obj) -> dict | None:
    return get_json(obj, KEY_STUDY)


def save_study(scene, obj_id: str, study: dict) -> None:
    set_json(scene, obj_id, KEY_STUDY, study)


def load_result(obj) -> dict | None:
    return get_json(obj, KEY_RESULT)


def save_result(scene, obj_id: str, result: dict) -> None:
    set_json(scene, obj_id, KEY_RESULT, result)


def clear_result(scene, obj_id: str) -> None:
    remove_keys(scene, obj_id, (KEY_RESULT, KEY_REPORT))


def clear_all_fem(scene, obj_id: str) -> int:
    obj = scene.get(obj_id)
    if obj is None:
        return 0
    text = obj.user_text
    count = 0
    for key in list((text or {}).keys()):
        if key.lower().startswith("fem."):
            count += 1
            text = ut.with_value(text, key, "")
    if count:
        scene.update(obj_id, user_text=text)
    return count


# --------------------------------------------------------------------------
# Material helpers
# --------------------------------------------------------------------------

def material_from_preset(name: str) -> dict:
    preset = MATERIAL_PRESETS.get(name)
    if preset is None:
        # tolerate a shorter or differently cased name, e.g. "Stahl"
        folded = name.strip().lower()
        for key, val in MATERIAL_PRESETS.items():
            if folded == key.lower() or key.lower().startswith(folded):
                preset = val
                break
    if preset is None:
        raise ValueError(f"Unbekannter Werkstoff '{name}'.")
    return _material_dict(preset["name"], preset["E"], preset["nu"],
                          preset["fy"], preset["density"], custom=False)


def custom_material(E: float, nu: float, fy: float | None,
                    density: float) -> dict:
    return _material_dict("Benutzerdefiniert", E, nu, fy, density, custom=True)


def _material_dict(name: str, E: float, nu: float, fy: float | None,
                   density: float, custom: bool) -> dict:
    E = float(E)
    nu = float(nu)
    density = float(density)
    if E <= 0.0:
        raise ValueError("E muss groesser als 0 sein.")
    if not (-0.99 < nu < 0.499):
        raise ValueError("nu muss zwischen -0.99 und 0.499 liegen.")
    if density <= 0.0:
        raise ValueError("Die Dichte muss groesser als 0 sein.")
    G = E / (2.0 * (1.0 + nu))
    # Weight density in N/mm^3, as Pynite's self-weight uses rho*A directly.
    rho_weight = density * G_ACCELERATION * 1.0e-9
    fy_val = None if fy is None else float(fy)
    if fy_val is not None and fy_val <= 0.0:
        fy_val = None
    return {
        "name": name,
        "preset": name if not custom else "Benutzerdefiniert",
        "custom": bool(custom),
        "E": E,
        "G": G,
        "nu": nu,
        "fy": fy_val,
        "density_kg_m3": density,
        "rho_weight_n_per_mm3": rho_weight,
        "units": "MPa = N/mm^2, density kg/m^3, weight density N/mm^3",
    }


def fmt_mm(value) -> str:
    """Format a length value in mm for documentation: 2 decimals, comma."""
    try:
        return f"{float(value):.2f}".replace(".", ",")
    except Exception:
        return str(value)


def fmt_points(points) -> str:
    """Format a list of coordinates (mm) for documentation: 2 decimals, comma."""
    try:
        return "[" + ", ".join(
            "[" + ", ".join(fmt_mm(c) for c in p) + "]"
            for p in points) + "]"
    except Exception:
        return str(points)


def material_text(material: dict) -> str:
    fy = material.get("fy")
    fy_text = "keine Streckgrenze" if fy is None else f"fy={fy:.0f} MPa"
    return (f"{material.get('name', '?')} (E={material.get('E', 0):.0f} MPa, "
            f"nu={material.get('nu', 0):.2f}, {fy_text}, "
            f"Dichte={material.get('density_kg_m3', 0):.0f} kg/m^3)")


# --------------------------------------------------------------------------
# Study helpers
# --------------------------------------------------------------------------

def new_study(material: dict, mesh_elements: int = 20) -> dict:
    return {
        "version": 1,
        "units": "mm, N, MPa, rad",
        "material": material,
        "loads": [],
        "bc": [],
        "mesh": {"n": int(mesh_elements)},
    }


def append_load(study: dict, load: dict) -> None:
    study.setdefault("loads", []).append(load)


def append_bc(study: dict, bc: dict) -> None:
    study.setdefault("bc", []).append(bc)


# --------------------------------------------------------------------------
# Geometry analysis from the live Blackbyrd object
# --------------------------------------------------------------------------

def _unit(v) -> np.ndarray:
    arr = np.asarray(v, float)
    n = float(np.linalg.norm(arr))
    if n <= 1e-15:
        raise ValueError("Nullvektor.")
    return arr / n


def _circle_items(shape) -> list[tuple]:
    """Round edges as (radius, foot_on_axis, axis, axis_position)."""
    items = []
    try:
        edges = g.edges_of(shape)
    except Exception:
        return items
    for edge in edges:
        try:
            cc = mating._circle_of(edge)
            if cc is None:
                continue
            c, ax = cc
            c = np.asarray(c, float)
            ax = np.asarray(ax, float)
            ax = _unit(ax)
            pts = np.asarray(g.sample_curve(edge, 7), float)
            radial = (pts - c) - np.outer((pts - c) @ ax, ax)
            r = float(np.mean(np.linalg.norm(radial, axis=1)))
            foot = c - float(c @ ax) * ax
            t = float(c @ ax)
            items.append((r, foot, ax, t))
        except Exception:
            continue
    return items


def _hole_clusters(shape, thickness_axis, width: float) -> list[dict]:
    """Find circular hole mouths and group the two mouths of each hole."""
    items = _circle_items(shape)
    clusters = []
    for r, foot, ax, t in items:
        placed = False
        for cl in clusters:
            if (abs(cl["r"] - r) <= max(0.1, 0.002 * r)
                    and np.linalg.norm(cl["foot"] - foot)
                    <= max(0.1, 0.001 * max(width, 1.0))
                    and abs(float(cl["ax"] @ ax)) > 0.999):
                cl["items"].append((t, foot, ax, r))
                placed = True
                break
        if not placed:
            clusters.append({"r": r, "foot": foot, "ax": ax,
                             "items": [(t, foot, ax, r)]})

    holes = []
    for cl in clusters:
        # Hole mouths normal to the plate faces; exclude rounded-end arcs
        # (typically radius = half the plate width).
        if abs(float(cl["ax"] @ thickness_axis)) < 0.95:
            continue
        if cl["r"] <= 0.005 * width or cl["r"] >= 0.45 * width:
            continue
        ts = [x[0] for x in cl["items"]]
        t_mid = (min(ts) + max(ts)) / 2.0
        center = cl["foot"] + t_mid * cl["ax"]
        holes.append({
            "center": center,
            "radius": float(cl["r"]),
            "axis": np.asarray(cl["ax"], float),
            "mouths": len(cl["items"]),
        })
    return holes


def analyze_part(obj) -> dict:
    """Derive a beam-like FEM idealisation from the object's current geometry."""
    if obj is None:
        raise ValueError("Kein Objekt gewaehlt.")
    if getattr(obj, "kind", None) != "solid":
        raise ValueError(f"{obj.name}: kein Solid (Typ {getattr(obj, 'kind', '?')}).")
    shape = obj.shape
    if shape is None:
        raise ValueError(f"{obj.name}: Objekt hat keine Geometrie.")

    volume = float(g.volume(shape))
    surface_area = float(g.surface_area(shape))
    bbox_min, bbox_max = g.bbox(shape)
    mesh = obj.mesh
    verts = np.asarray(mesh.vertices, dtype=float)
    if len(verts) < 4:
        raise ValueError(f"{obj.name}: zu wenige Mesh-Punkte fuer die Analyse.")

    center_v = verts.mean(axis=0)
    vc = verts - center_v
    try:
        _u, _s, vt = np.linalg.svd(vc, full_matrices=False)
        axes = np.asarray(vt[:3], float)
    except np.linalg.LinAlgError as exc:
        raise ValueError(f"{obj.name}: Geometrie ist entartet ({exc}).")

    proj = vc @ axes.T
    ext = np.ptp(proj, axis=0)
    order = np.argsort(ext)[::-1]
    axes = axes[order]
    ext = np.asarray(ext[order], float)
    if ext[2] <= 1e-6:
        raise ValueError(f"{obj.name}: Querschnitt ist flach/entartet.")

    long_axis0 = _unit(axes[0])
    width_axis0 = np.asarray(axes[1], float)
    thick_axis0 = np.asarray(axes[2], float)

    plate_proj = vc @ long_axis0
    plate_min = float(plate_proj.min())
    plate_max = float(plate_proj.max())
    plate_length = plate_max - plate_min

    holes = _hole_clusters(shape, thick_axis0, float(ext[1]))
    pivot_holes = []
    beam_i = None
    beam_j = None

    if len(holes) >= 2:
        sorted_holes = sorted(holes, key=lambda h: float(h["center"] @ long_axis0))
        low = sorted_holes[0]
        high = sorted_holes[-1]
        low_proj = float((low["center"] - center_v) @ long_axis0)
        high_proj = float((high["center"] - center_v) @ long_axis0)
        span = float(np.linalg.norm(high["center"] - low["center"]))
        near_ends = (abs(low_proj - plate_min) < 0.25 * plate_length
                     and abs(high_proj - plate_max) < 0.25 * plate_length)
        if span >= 0.25 * plate_length and near_ends:
            beam_i = np.asarray(low["center"], float)
            beam_j = np.asarray(high["center"], float)
            pivot_holes = [beam_i, beam_j]

    if beam_i is None or beam_j is None:
        beam_i = center_v + long_axis0 * plate_min
        beam_j = center_v + long_axis0 * plate_max

    beam_vec = beam_j - beam_i
    L = float(np.linalg.norm(beam_vec))
    if L <= 1e-9:
        raise ValueError(f"{obj.name}: Spannweite ist Null.")
    x_axis = beam_vec / L

    # Orthogonal frame: local x = beam axis, local y = plate thickness normal,
    # local z = width axis (right-handed, cross(x, y)).
    w = width_axis0 - float(width_axis0 @ x_axis) * x_axis
    if np.linalg.norm(w) < 1e-6:
        w = np.cross(x_axis, thick_axis0)
    w = _unit(w)

    n = thick_axis0 - float(thick_axis0 @ x_axis) * x_axis \
        - float(thick_axis0 @ w) * w
    if np.linalg.norm(n) < 1e-6:
        n = np.cross(x_axis, w)
    y_axis = _unit(n)
    z_axis = _unit(np.cross(x_axis, y_axis))

    # Cross-section outer dimensions from the actual mesh vertices.
    b = float(np.ptp(verts @ z_axis))
    h = float(np.ptp(verts @ y_axis))
    if b <= 0.0 or h <= 0.0:
        raise ValueError(f"{obj.name}: Querschnittsmaße nicht lesbar.")
    if h > b:
        # Keep width >= thickness; swap local y/z if PCA order was unusual.
        b, h = h, b
        y_axis, z_axis = z_axis, y_axis
        y_axis = -y_axis if float(np.cross(x_axis, y_axis) @ z_axis) < 0 else y_axis
        z_axis = _unit(np.cross(x_axis, y_axis))

    gross_area = b * h
    effective_area = volume / L if volume > 0.0 else gross_area
    ratio = effective_area / gross_area if gross_area > 0.0 else 0.0
    ratio = float(np.clip(ratio, 0.0, 1.0))
    if ratio < 0.05:
        ratio = 0.05

    # Rectangular beam section, with effective-area ratio applied to the outer
    # inertia (conservative approximation for holes/rounded ends).
    Iy = (h * b ** 3 / 12.0) * ratio   # about local y (thickness axis), strong/in-plane
    Iz = (b * h ** 3 / 12.0) * ratio   # about local z (width axis), weak/out-of-plane
    Sy = Iy / (b / 2.0) if b > 0.0 else 0.0
    Sz = Iz / (h / 2.0) if h > 0.0 else 0.0

    # Approximate Saint-Venant torsion constant for a rectangle (long side b,
    # short side h), scaled like the bending inertia.
    a_side = max(b, h)
    t_side = min(b, h)
    if a_side > 0.0 and t_side > 0.0:
        J = (1.0 / 3.0) * a_side * t_side ** 3 * (
            1.0 - 0.63 * (t_side / a_side) *
            (1.0 - t_side ** 4 / (12.0 * a_side ** 4)))
        J *= ratio
    else:
        J = 0.0

    holes_out = [{
        "center": [float(c) for c in h_["center"]],
        "radius": float(h_["radius"]),
        "mouths": int(h_["mouths"]),
    } for h_ in holes]

    return {
        "part": obj.name,
        "length": float(L),
        "width": float(b),
        "thickness": float(h),
        "volume": volume,
        "surface_area": surface_area,
        "gross_area": float(gross_area),
        "effective_area": float(effective_area),
        "area_ratio": float(ratio),
        "beam_i": [float(c) for c in beam_i],
        "beam_j": [float(c) for c in beam_j],
        "x_axis": [float(c) for c in x_axis],
        "y_axis": [float(c) for c in y_axis],
        "z_axis": [float(c) for c in z_axis],
        "holes": holes_out,
        "pivot_holes": [[float(c) for c in p] for p in pivot_holes],
        "hole_count": len(holes_out),
        "bbox": [[float(c) for c in bbox_min],
                 [float(c) for c in bbox_max]],
        "section": {
            "A": float(effective_area),
            "A_gross": float(gross_area),
            "ratio": float(ratio),
            "Iy": float(Iy),
            "Iz": float(Iz),
            "J": float(J),
            "Sy": float(Sy),
            "Sz": float(Sz),
        },
    }


# --------------------------------------------------------------------------
# Pynite solver
# --------------------------------------------------------------------------

_AXIS_TO_LOAD = {"x": "Fx", "y": "Fy", "z": "Fz"}
_AXIS_TO_DOF = {"x": "DX", "y": "DY", "z": "DZ"}
_AXIS_TO_MOMENT = {"x": "Mx", "y": "My", "z": "Mz"}

_DOF_ORDER = ("DX", "DY", "DZ", "RX", "RY", "RZ")
_BC_DOF_BY_TYPE = {
    "Fixiert": set(_DOF_ORDER),
    "Keine Translation": {"DX", "DY", "DZ"},
    "Gleitend": {"DY"},
    "Drehfixierung": {"RX"},
}


def _node_name_end(end: str, n: int) -> str:
    return "N0" if end == "i" else f"N{n}"


def _node_for_loc(loc: str, L: float, n: int) -> str:
    if loc == "i":
        return "N0"
    if loc == "j":
        return f"N{n}"
    # middle -> nearest generated node
    x_target = 0.5 * L
    best = min(range(n + 1), key=lambda k: abs(k * L / n - x_target))
    return f"N{best}"


def _load_x(loc: str, L: float) -> float:
    if loc == "i":
        return 0.0
    if loc == "j":
        return L
    return 0.5 * L


def _bc_flags(bc_entries: list[dict], n: int) -> dict[str, set]:
    flags = {}
    for entry in bc_entries or []:
        dofs = set(entry.get("dofs") or [])
        if not dofs:
            continue
        end = entry.get("end", "i")
        targets = ["N0", f"N{n}"] if end == "both" else \
            [_node_name_end(end, n)]
        for target in targets:
            flags.setdefault(target, set()).update(dofs)
    return flags


def _apply_load(model, load: dict, geom: dict, L: float, n: int) -> None:
    kind = load.get("kind", "force")
    case = "Last"
    if kind == "force":
        axis = load.get("axis", "y")
        loc = load.get("at", "j")
        value = float(load["value"])
        model.add_member_pt_load("M1", _AXIS_TO_LOAD[axis], value,
                                 _load_x(loc, L), case)
    elif kind == "bearing":
        # Bearing/pin load approximated as a point force normal to the plate
        # at the end node j.
        value = float(load["value"])
        model.add_member_pt_load("M1", "Fy", value, L, case)
    elif kind == "pressure":
        axis = load.get("axis", "y")
        pressure = float(load["value"])
        # Pressure on the plate face -> line load = pressure * width.
        w = pressure * float(geom["width"])
        model.add_member_dist_load("M1", _AXIS_TO_LOAD[axis], w, w,
                                   case=case)
    elif kind == "moment":
        axis = load.get("axis", "z")
        loc = load.get("at", "j")
        value = float(load["value"])
        model.add_member_pt_load("M1", _AXIS_TO_MOMENT[axis], value,
                                 _load_x(loc, L), case)
    elif kind == "disp":
        axis = load.get("axis", "y")
        loc = load.get("at", "j")
        value = float(load["value"])
        node = _node_for_loc(loc, L, n)
        model.def_node_disp(node, _AXIS_TO_DOF[axis], value)
    elif kind == "gravity":
        factor = float(load.get("factor", 1.0))
        # Blackbyrd uses Z up; Pynite model axes are the local beam frame:
        # model X = beam x, model Y = thickness normal, model Z = width.
        g_world = np.array([0.0, 0.0, -1.0], float)
        axes = [np.asarray(geom["x_axis"], float),
                np.asarray(geom["y_axis"], float),
                np.asarray(geom["z_axis"], float)]
        comps = [float(g_world @ ax) for ax in axes]
        for comp, direction in zip(comps, ("FX", "FY", "FZ")):
            val = comp * factor
            if abs(val) > 1e-12:
                model.add_member_self_weight(direction, val, case)
    else:
        raise ValueError(f"Unbekannte Lastart '{kind}'.")


def _array_info(arr) -> dict:
    arr = np.asarray(arr, dtype=float)
    if arr.ndim != 2 or arr.shape[0] < 2:
        raise ValueError("Unerwartete Ergebnisarray-Form.")
    x = arr[0]
    v = arr[1]
    absmax = float(np.max(np.abs(v))) if len(v) else 0.0
    return {
        "x": [float(a) for a in x],
        "values": [float(a) for a in v],
        "min": float(np.min(v)) if len(v) else 0.0,
        "max": float(np.max(v)) if len(v) else 0.0,
        "absmax": absmax,
    }


def solve_part(obj, study: dict | None = None) -> dict:
    """Run the Pynite 3D frame analysis and return a result dictionary."""
    if study is None:
        study = load_study(obj)
    if not study:
        raise ValueError("Keine FEM-Berechnung gespeichert; zuerst femneu.")
    geom = analyze_part(obj)
    material = study.get("material")
    if not material:
        raise ValueError("Kein Werkstoff in der Berechnung gesetzt.")

    try:
        from Pynite import FEModel3D
    except Exception as exc:
        raise ValueError(f"PyniteFEA ist nicht installiert: {exc}") from exc

    mesh_n = int((study.get("mesh") or {}).get("n", 20))
    mesh_n = max(1, min(500, mesh_n))
    L = geom["length"]

    model = FEModel3D()
    model.add_material(
        "FEM Material",
        float(material["E"]),
        float(material["G"]),
        float(material["nu"]),
        float(material["rho_weight_n_per_mm3"]),
        fy=material.get("fy"))
    sec = geom["section"]
    model.add_section("FEM Querschnitt", float(sec["A"]),
                      float(sec["Iy"]), float(sec["Iz"]), float(sec["J"]))

    for k in range(mesh_n + 1):
        model.add_node(f"N{k}", L * k / mesh_n, 0.0, 0.0)
    model.add_member("M1", "N0", f"N{mesh_n}",
                     "FEM Material", "FEM Querschnitt")

    flags = _bc_flags(study.get("bc") or [], mesh_n)
    if not flags:
        raise ValueError("Keine Bedingung definiert; z.B. femfixiert oder fembedingung.")
    for node_name, dofs in flags.items():
        model.def_support(
            node_name,
            support_DX="DX" in dofs,
            support_DY="DY" in dofs,
            support_DZ="DZ" in dofs,
            support_RX="RX" in dofs,
            support_RY="RY" in dofs,
            support_RZ="RZ" in dofs,
        )

    loads = study.get("loads") or []
    for load in loads:
        _apply_load(model, load, geom, L, mesh_n)

    model.add_load_combo("FEM", {"Last": 1.0})
    try:
        model.analyze_linear(log=False, check_stability=True,
                             check_statics=False)
    except Exception as exc:
        raise ValueError(f"Pynite-Loesung fehlgeschlagen: {exc}") from exc

    combo = "FEM"
    member = model.members["M1"]
    npts = 51
    d_dx = _array_info(member.deflection_array("dx", npts, combo))
    d_dy = _array_info(member.deflection_array("dy", npts, combo))
    d_dz = _array_info(member.deflection_array("dz", npts, combo))
    m_mz = _array_info(member.moment_array("Mz", npts, combo))
    m_my = _array_info(member.moment_array("My", npts, combo))
    s_fy = _array_info(member.shear_array("Fy", npts, combo))
    s_fz = _array_info(member.shear_array("Fz", npts, combo))
    ax_arr = _array_info(member.axial_array(npts, combo))

    def _abs_of_arr(arr_info: dict) -> float:
        vals = arr_info.get("values") or [0.0]
        return max(abs(float(v)) for v in vals)

    max_abs_dx = _abs_of_arr(d_dx)
    max_abs_dy = _abs_of_arr(d_dy)
    max_abs_dz = _abs_of_arr(d_dz)
    max_abs_mz = _abs_of_arr(m_mz)
    max_abs_my = _abs_of_arr(m_my)
    max_abs_vy = _abs_of_arr(s_fy)
    max_abs_vz = _abs_of_arr(s_fz)
    max_abs_axial = _abs_of_arr(ax_arr)

    # Reactions at supported nodes.
    reactions = {}
    for node_name in flags:
        node = model.nodes[node_name]
        reactions[node_name] = {
            "FX": float(node.RxnFX.get(combo, 0.0)),
            "FY": float(node.RxnFY.get(combo, 0.0)),
            "FZ": float(node.RxnFZ.get(combo, 0.0)),
            "MX": float(node.RxnMX.get(combo, 0.0)),
            "MY": float(node.RxnMY.get(combo, 0.0)),
            "MZ": float(node.RxnMZ.get(combo, 0.0)),
        }

    # End node displacements (model-local axes: X=beam, Y=thickness, Z=width).
    end_disp = {}
    for node_name in ("N0", f"N{mesh_n}"):
        node = model.nodes[node_name]
        end_disp[node_name] = {
            "DX": float(node.DX.get(combo, 0.0)),
            "DY": float(node.DY.get(combo, 0.0)),
            "DZ": float(node.DZ.get(combo, 0.0)),
            "RX": float(node.RX.get(combo, 0.0)),
            "RY": float(node.RY.get(combo, 0.0)),
            "RZ": float(node.RZ.get(combo, 0.0)),
        }

    # Stresses from beam section properties.
    Sy = float(sec.get("Sy", 0.0))
    Sz = float(sec.get("Sz", 0.0))
    A_eff = float(sec.get("A", 0.0))
    A_gross = float(sec.get("A_gross", A_eff))
    sigma_bend_z = max_abs_mz / Sz if Sz > 1e-12 else 0.0   # about width axis (out-of-plane)
    sigma_bend_y = max_abs_my / Sy if Sy > 1e-12 else 0.0   # about thickness axis (in-plane)
    sigma_axial = max_abs_axial / A_eff if A_eff > 1e-12 else 0.0
    sigma_max = sigma_axial + sigma_bend_z + sigma_bend_y
    tau_y = 1.5 * max_abs_vy / A_gross if A_gross > 1e-12 else 0.0
    tau_z = 1.5 * max_abs_vz / A_gross if A_gross > 1e-12 else 0.0
    tau_max = math.sqrt(tau_y * tau_y + tau_z * tau_z)

    fy = material.get("fy")
    utilization = None
    stress_pass = None
    if fy is not None and fy > 0.0:
        utilization = sigma_max / float(fy)
        stress_pass = bool(sigma_max <= float(fy))

    now = datetime.now().isoformat(timespec="seconds")

    result = {
        "version": 1,
        "solved_at": now,
        "part": obj.name,
        "units": "mm, N, MPa, rad",
        "solver": "PyniteFEA 3.4 (MIT, 3D frame)",
        "geometry": geom,
        "material": material,
        "mesh": {"n": mesh_n, "elements": mesh_n},
        "loads": loads,
        "bc": study.get("bc") or [],
        "combo": combo,
        "results": {
            "displacement": {
                "dx": d_dx,
                "dy": d_dy,
                "dz": d_dz,
                "max_abs_dx": max_abs_dx,
                "max_abs_dy": max_abs_dy,
                "max_abs_dz": max_abs_dz,
                "end_nodes": end_disp,
            },
            "moment": {
                "Mz": m_mz,
                "My": m_my,
                "max_abs_mz_nmm": max_abs_mz,
                "max_abs_my_nmm": max_abs_my,
            },
            "shear": {
                "Fy": s_fy,
                "Fz": s_fz,
                "max_abs_fy_n": max_abs_vy,
                "max_abs_fz_n": max_abs_vz,
            },
            "axial": {
                "array": ax_arr,
                "max_abs_n": max_abs_axial,
            },
            "reactions": reactions,
            "stresses": {
                "sigma_bend_z_mpa": sigma_bend_z,
                "sigma_bend_y_mpa": sigma_bend_y,
                "sigma_axial_mpa": sigma_axial,
                "sigma_max_mpa": sigma_max,
                "tau_y_mpa": tau_y,
                "tau_z_mpa": tau_z,
                "tau_max_mpa": tau_max,
                "fy_mpa": fy,
                "utilization": utilization,
                "pass": stress_pass,
            },
        },
    }
    return result


# --------------------------------------------------------------------------
# Report files
# --------------------------------------------------------------------------

def _safe_filename(name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name)).strip("_")
    return safe or "part"


def _write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_report_files(result: dict) -> dict:
    """Write JSON, Markdown and a PNG diagram for a result dictionary."""
    base = _safe_filename(result.get("part", "part")) + "_fem"
    os.makedirs(REPORT_DIR, exist_ok=True)
    json_path = os.path.join(REPORT_DIR, base + ".json")
    md_path = os.path.join(REPORT_DIR, base + ".md")
    png_path = os.path.join(REPORT_DIR, base + ".png")

    _write_text(json_path, json.dumps(result, ensure_ascii=False, indent=2))
    _write_text(md_path, format_markdown_report(result))
    try:
        _write_chart_png(result, png_path)
    except Exception as exc:
        png_path = f"(Diagramm nicht gezeichnet: {exc})"

    result.setdefault("files", {})
    result["files"] = {"json": json_path, "markdown": md_path, "png": png_path}
    # keep the JSON file updated with its own file links
    _write_text(json_path, json.dumps(result, ensure_ascii=False, indent=2))
    return result["files"]


def _write_chart_png(result: dict, path: str) -> None:
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    r = result["results"]
    x = np.asarray(r["displacement"]["dy"]["x"], float)
    dy = np.asarray(r["displacement"]["dy"]["values"], float)
    dz = np.asarray(r["displacement"]["dz"]["values"], float)
    mz = np.asarray(r["moment"]["Mz"]["values"], float)
    my = np.asarray(r["moment"]["My"]["values"], float)

    fig = Figure(figsize=(10, 6.2), dpi=120)
    FigureCanvasAgg(fig)
    ax1 = fig.add_subplot(2, 1, 1)
    ax1.plot(x, dy, label="dy: quer zur Platte (Y)")
    ax1.plot(x, dz, label="dz: in der Ebene (Z)")
    ax1.set_title(f"FEM-Durchbiegung – {result.get('part', '')}")
    ax1.set_xlabel("x entlang des Balkens [mm]")
    ax1.set_ylabel("Durchbiegung [mm]")
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=8)

    ax2 = fig.add_subplot(2, 1, 2)
    ax2.plot(x, mz, label="Mz: Moment um Breite (quer)")
    ax2.plot(x, my, label="My: Moment um Dicke (in Ebene)")
    ax2.set_title("FEM-Schnittgrößen – Moment [N·mm]")
    ax2.set_xlabel("x entlang des Balkens [mm]")
    ax2.set_ylabel("Moment [N·mm]")
    ax2.grid(True, alpha=0.3)
    ax2.legend(fontsize=8)

    fig.tight_layout()
    fig.savefig(path, format="png", dpi=120)
    fig.clear()


def format_markdown_report(result: dict) -> str:
    geom = result.get("geometry") or {}
    mat = result.get("material") or {}
    res = result.get("results") or {}
    disp = res.get("displacement") or {}
    mom = res.get("moment") or {}
    shear = res.get("shear") or {}
    ax_ = res.get("axial") or {}
    st = res.get("stresses") or {}
    lines = [
        f"# FEM-Berechnung – {result.get('part', '')}",
        "",
        f"Stand: {result.get('solved_at', '')}  ",
        f"Rechenkern: {result.get('solver', '')}  ",
        "",
        "## Modell / Geometrie",
        "",
        f"- Spannweite zwischen den Enden: **{fmt_mm(geom.get('length', 0))} mm**",
        f"- Querschnitt (Außenmaße): **{fmt_mm(geom.get('width', 0))} × {fmt_mm(geom.get('thickness', 0))} mm**",
        f"- Volumen: {geom.get('volume', 0):.2f} mm³",
        f"- Effektive Querschnittsfläche aus Volumen/L: {geom.get('effective_area', 0):.2f} mm² "
        f"(Außenfläche {geom.get('gross_area', 0):.2f} mm², Verhältnis {geom.get('area_ratio', 0):.3f})",
        f"- Erkannte Löcher: {geom.get('hole_count', 0)}",
        f"- Endpunkte aus Lochmitte: {fmt_points(geom.get('pivot_holes', []))}",
        f"- Werkstoff: {material_text(mat)}",
        f"- Vernetzung: {result.get('mesh', {}).get('n', 0)} Stabelemente",
        "",
        "## Lasten und Bedingungen",
        "",
    ]
    loads = result.get("loads") or []
    if loads:
        lines.append("### Lasten")
        for i, load in enumerate(loads, 1):
            lines.append(f"- {i}: {format_load(load)}")
    else:
        lines.append("### Lasten\n\n- Keine Lasten definiert (Null-Last oder nur Verschiebung).")
    lines.append("")
    bcs = result.get("bc") or []
    if bcs:
        lines.append("### Bedingungen")
        for i, bc in enumerate(bcs, 1):
            lines.append(f"- {i}: {format_bc(bc)}")
    else:
        lines.append("### Bedingungen\n\n- Keine Bedingungen definiert.")
    lines += [
        "",
        "## Ergebnisse",
        "",
        f"- max. Durchbiegung quer zur Platte (Y): **{fmt_mm(disp.get('max_abs_dy', 0))} mm**",
        f"- max. Durchbiegung in der Ebene (Z): **{fmt_mm(disp.get('max_abs_dz', 0))} mm**",
        f"- max. Längsverschiebung (X): {fmt_mm(disp.get('max_abs_dx', 0))} mm",
        f"- max. |Moment| um die Breitenachse (Mz, Biegung quer): **{mom.get('max_abs_mz_nmm', 0) / 1000.0:.3f} N·m** "
        f"({mom.get('max_abs_mz_nmm', 0):.0f} N·mm)",
        f"- max. |Moment| um die Dickenachse (My, Biegung in Ebene): {mom.get('max_abs_my_nmm', 0) / 1000.0:.3f} N·m",
        f"- max. Querkraft Fy: {shear.get('max_abs_fy_n', 0):.2f} N; Fz: {shear.get('max_abs_fz_n', 0):.2f} N",
        f"- max. Axialkraft: {ax_.get('max_abs_n', 0):.2f} N",
        f"- max. Biegespannung um Breite (quer): {st.get('sigma_bend_z_mpa', 0):.3f} MPa",
        f"- max. Biegespannung um Dicke (in Ebene): {st.get('sigma_bend_y_mpa', 0):.3f} MPa",
        f"- max. Axialspannung: {st.get('sigma_axial_mpa', 0):.3f} MPa",
        f"- konservative max. Normalspannung (Zug + beide Biegungen): **{st.get('sigma_max_mpa', 0):.3f} MPa**",
        f"- max. Schätzschubspannung (1.5·V/A): {st.get('tau_max_mpa', 0):.3f} MPa",
    ]
    fy = st.get("fy_mpa")
    if fy is not None:
        util = st.get("utilization")
        lines.append(f"- Streckgrenze fy = {fy:.0f} MPa; Ausnutzung = "
                     f"{util:.3f}" if util is not None else
                     f"- Streckgrenze fy = {fy:.0f} MPa")
        if util is not None:
            lines.append(f"- Nachweis: **{'ok' if st.get('pass') else 'ueberlastet'}** "
                         f"(sigma_max / fy = {util:.3f})")
    lines += [
        "",
        "### Auflagerreaktionen",
        "",
    ]
    reactions = res.get("reactions") or {}
    for node, vals in reactions.items():
        lines.append(f"- {node}: FX={vals.get('FX', 0):.2f} N, FY={vals.get('FY', 0):.2f} N, "
                     f"FZ={vals.get('FZ', 0):.2f} N; MX={vals.get('MX', 0)/1000.0:.3f} N·m, "
                     f"MY={vals.get('MY', 0)/1000.0:.3f} N·m, MZ={vals.get('MZ', 0)/1000.0:.3f} N·m")
    lines += [
        "",
        "## Hinweise",
        "",
        "- 3D-Stab-/Rahmenmodell (Pynite, MIT). Es löst die Außenmaße als dünnwandigen "
        "Rechteckquerschnitt; die Fläche wird über das aus der Geometrie gemessene "
        "Volumen/L effektiv korrigiert.",
        "- Loch-Kerbwirkung, Kontakt und nichtlineare Effekte sind nicht enthalten.",
        "- Einheiten: mm, N, MPa (N/mm²), N·mm, rad.",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Formatting helpers used by the plugin commands
# --------------------------------------------------------------------------

def format_geometry(geom: dict) -> str:
    lines = [
        f"FEM-Geometrie für '{geom.get('part', '?')}' (aktuelle Lage):",
        f"  Spannweite: {fmt_mm(geom.get('length', 0))} mm"
        + (" (Lochmitte zu Lochmitte)" if geom.get("pivot_holes") else " (außen)"),
        f"  Querschnitt (Außenmaße): b × h = {fmt_mm(geom.get('width', 0))} × "
        f"{fmt_mm(geom.get('thickness', 0))} mm",
        f"  Volumen: {geom.get('volume', 0):.2f} mm³; Oberfläche: {geom.get('surface_area', 0):.2f} mm²",
        f"  Effektive Fläche (Volumen/L): {geom.get('effective_area', 0):.2f} mm²; "
        f"Außenfläche b*h: {geom.get('gross_area', 0):.2f} mm²; Verhältnis {geom.get('area_ratio', 0):.3f}",
        f"  Erkannte Löcher: {geom.get('hole_count', 0)}"
        + ("; davon Endpunkte: " + str(len(geom.get("pivot_holes") or [])))
        if geom.get("pivot_holes") else "",
        f"  Achse X (Länge): {[round(v, 4) for v in geom.get('x_axis', [])]}",
        f"  Achse Y (Dicke/Normal): {[round(v, 4) for v in geom.get('y_axis', [])]}",
        f"  Achse Z (Breite): {[round(v, 4) for v in geom.get('z_axis', [])]}",
        f"  Querschnitt: A={geom.get('section', {}).get('A', 0):.1f} mm², "
        f"Iy={geom.get('section', {}).get('Iy', 0):.0f} mm⁴, "
        f"Iz={geom.get('section', {}).get('Iz', 0):.0f} mm⁴, "
        f"J={geom.get('section', {}).get('J', 0):.0f} mm⁴",
        "  Hinweis: 3D-Stab-/Rahmenideal (Pynite). Kerben an Löchern sind nicht aufgelöst.",
    ]
    return "\n".join(line for line in lines if line is not None)


def format_load(load: dict) -> str:
    kind = load.get("kind", "force")
    if kind == "force":
        axis = load.get("axis", "y")
        loc = load.get("at", "j")
        return (f"Kraft {load.get('value', 0):.2f} N, lokal {axis.upper()}, "
                f"Angriffspunkt {loc}")
    if kind == "pressure":
        return (f"Druckkraft {load.get('value', 0):.4f} MPa = N/mm² "
                f"normal zur Platte (lokal {load.get('axis', 'y').upper()}); "
                f"Linienlast = p × Breite (in der Lösung: "
                f"{load.get('value', 0):.4f} × b N/mm)")
    if kind == "moment":
        return (f"Moment {load.get('value', 0):.2f} N·mm, lokal "
                f"{load.get('axis', 'z').upper()}, Angriffspunkt {load.get('at', 'j')}")
    if kind == "disp":
        return (f"Verschiebung {fmt_mm(load.get('value', 0))} mm, lokal "
                f"{load.get('axis', 'y').upper()}, Ort {load.get('at', 'j')}")
    if kind == "bearing":
        return (f"Tragende Last {load.get('value', 0):.2f} N (Lagerlast am Loch, "
                f"als Punktkraft lokal Y am Ende j)")
    if kind == "gravity":
        return f"Schwerkraft (Erdgravitation, Faktor {load.get('factor', 1.0):.3f}, Richtung global -Z)"
    return str(load)


def format_bc(bc: dict) -> str:
    kind = bc.get("type", "?")
    end = bc.get("end", "i")
    end_text = {"i": "Anfang (i)", "j": "Ende (j)", "both": "beide Enden"}.get(end, end)
    dofs = ", ".join(bc.get("dofs") or [])
    extra = ""
    if kind == "Zylindrisch":
        extra = f", Achse {bc.get('axis', 'y')}"
    return f"{kind} an {end_text}; feste DOFs: {dofs}{extra}"


def format_study(study: dict) -> str:
    lines = [
        "FEM-Berechnung (Einstellungen):",
        f"  Werkstoff: {material_text(study.get('material') or {})}",
        f"  Vernetzung: {(study.get('mesh') or {}).get('n', 20)} Stabelemente",
    ]
    loads = study.get("loads") or []
    if loads:
        lines.append(f"  Lasten ({len(loads)}):")
        for i, load in enumerate(loads, 1):
            lines.append(f"    {i}: {format_load(load)}")
    else:
        lines.append("  Lasten: keine")
    bcs = study.get("bc") or []
    if bcs:
        lines.append(f"  Bedingungen ({len(bcs)}):")
        for i, bc in enumerate(bcs, 1):
            lines.append(f"    {i}: {format_bc(bc)}")
    else:
        lines.append("  Bedingungen: keine")
    return "\n".join(lines)


def format_result_summary(result: dict) -> str:
    geom = result.get("geometry") or {}
    mat = result.get("material") or {}
    res = result.get("results") or {}
    disp = res.get("displacement") or {}
    mom = res.get("moment") or {}
    shear = res.get("shear") or {}
    ax_ = res.get("axial") or {}
    st = res.get("stresses") or {}
    files = result.get("files") or {}
    lines = [
        f"FEM-Ergebnis – {result.get('part', '?')} ({result.get('solved_at', '')})",
        f"  Spannweite L={fmt_mm(geom.get('length', 0))} mm; Querschnitt b×h="
        f"{fmt_mm(geom.get('width', 0))}×{fmt_mm(geom.get('thickness', 0))} mm; "
        f"A_eff={geom.get('effective_area', 0):.1f} mm² (Verhältnis {geom.get('area_ratio', 0):.3f})",
        f"  Werkstoff: {material_text(mat)}",
        f"  Vernetzung: {(result.get('mesh') or {}).get('n', 0)} Stabelemente",
        f"  max. Durchbiegung: quer Y = {fmt_mm(disp.get('max_abs_dy', 0))} mm, "
        f"in Ebene Z = {fmt_mm(disp.get('max_abs_dz', 0))} mm, längs X = {fmt_mm(disp.get('max_abs_dx', 0))} mm",
        f"  max. |Moment|: Mz (um Breite) = {mom.get('max_abs_mz_nmm', 0) / 1000.0:.3f} N·m; "
        f"My (um Dicke) = {mom.get('max_abs_my_nmm', 0) / 1000.0:.3f} N·m",
        f"  max. Querkraft: Fy = {shear.get('max_abs_fy_n', 0):.2f} N; Fz = {shear.get('max_abs_fz_n', 0):.2f} N; "
        f"Axial = {ax_.get('max_abs_n', 0):.2f} N",
        f"  max. Spannung: Biegung quer {st.get('sigma_bend_z_mpa', 0):.3f} MPa, "
        f"Biegung in Ebene {st.get('sigma_bend_y_mpa', 0):.3f} MPa, "
        f"axial {st.get('sigma_axial_mpa', 0):.3f} MPa; konservativ max = {st.get('sigma_max_mpa', 0):.3f} MPa",
    ]
    fy = st.get("fy_mpa")
    if fy is not None:
        util = st.get("utilization")
        lines.append(f"  Streckgrenze fy={fy:.0f} MPa; "
                     f"Ausnutzung={util:.3f}; Nachweis={'ok' if st.get('pass') else 'ueberlastet'}")
    reactions = res.get("reactions") or {}
    for node, vals in reactions.items():
        lines.append(f"  Auflager {node}: FX={vals.get('FX', 0):.2f} N, FY={vals.get('FY', 0):.2f} N, "
                     f"FZ={vals.get('FZ', 0):.2f} N, MX={vals.get('MX', 0)/1000.0:.3f} N·m, "
                     f"MY={vals.get('MY', 0)/1000.0:.3f} N·m, MZ={vals.get('MZ', 0)/1000.0:.3f} N·m")
    if files:
        lines.append(f"  Dateien: JSON={files.get('json', '')}, MD={files.get('markdown', '')}, PNG={files.get('png', '')}")
    return "\n".join(lines)


def result_summary_dict(result: dict) -> dict:
    """Compact summary suitable for user_text / quick display."""
    geom = result.get("geometry") or {}
    res = result.get("results") or {}
    disp = res.get("displacement") or {}
    mom = res.get("moment") or {}
    shear = res.get("shear") or {}
    ax_ = res.get("axial") or {}
    st = res.get("stresses") or {}
    return {
        "solved_at": result.get("solved_at"),
        "part": result.get("part"),
        "length": geom.get("length"),
        "width": geom.get("width"),
        "thickness": geom.get("thickness"),
        "max_dy": disp.get("max_abs_dy"),
        "max_dz": disp.get("max_abs_dz"),
        "max_dx": disp.get("max_abs_dx"),
        "max_mz_nmm": mom.get("max_abs_mz_nmm"),
        "max_my_nmm": mom.get("max_abs_my_nmm"),
        "max_fy_n": shear.get("max_abs_fy_n"),
        "max_fz_n": shear.get("max_abs_fz_n"),
        "max_axial_n": ax_.get("max_abs_n"),
        "sigma_max_mpa": st.get("sigma_max_mpa"),
        "utilization": st.get("utilization"),
        "pass": st.get("pass"),
    }


# --------------------------------------------------------------------------
# Parsing helpers for command prompts
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# Result visualisation in Blackbyrd (deformed, coloured beam mesh + legend)
# --------------------------------------------------------------------------

# Low (blue/purple) to high (red), similar to a Solid Edge result legend.
STRESS_BIN_COLORS = [
    (0.32, 0.00, 0.65), (0.10, 0.00, 1.00), (0.00, 0.35, 1.00),
    (0.00, 0.75, 1.00), (0.00, 1.00, 0.70), (0.00, 1.00, 0.15),
    (0.30, 1.00, 0.00), (0.85, 1.00, 0.00), (1.00, 0.80, 0.00),
    (1.00, 0.45, 0.00), (1.00, 0.15, 0.00), (0.65, 0.00, 0.00),
]


def stress_field_from_result(result: dict) -> tuple[np.ndarray, np.ndarray]:
    """Return (x [mm], conservative normal stress [MPa]) along the beam."""
    r = result.get("results") or {}
    geom = result.get("geometry") or {}
    sec = geom.get("section") or {}
    x = np.asarray((r.get("displacement") or {}).get("dy", {}).get("x", []),
                   dtype=float)
    mz = np.asarray((r.get("moment") or {}).get("Mz", {}).get("values", []),
                    dtype=float)
    my = np.asarray((r.get("moment") or {}).get("My", {}).get("values", []),
                    dtype=float)
    axial = np.asarray((r.get("axial") or {}).get("array", {}).get("values", []),
                       dtype=float)
    n = min(len(x), len(mz), len(my), len(axial))
    if n == 0:
        raise ValueError("Ergebnis enthaelt keine Spannungsarrays.")
    x = x[:n]
    sz = float(sec.get("Sz", 0.0))
    sy = float(sec.get("Sy", 0.0))
    area = float(sec.get("A", 0.0))
    sigma_z = np.abs(mz[:n]) / sz if sz > 1e-12 else np.zeros(n)
    sigma_y = np.abs(my[:n]) / sy if sy > 1e-12 else np.zeros(n)
    sigma_ax = np.abs(axial[:n]) / area if area > 1e-12 else np.zeros(n)
    # conservative normal stress: axial + both bending components
    return x, sigma_z + sigma_y + sigma_ax


def visualize_result(scene, obj, result: dict, scale: float = 20.0,
                     hide_original: bool = True,
                     layer_name: str = "FEM Ergebnis") -> dict:
    """Create a deformed, stress-coloured beam mesh and a colour legend.

    The mesh is built in the local beam frame from the solved result arrays:
    a rectangular cross-section (width x thickness) along the beam length,
    subdivided at every result sample. Each segment gets the colour of its
    conservative normal stress (axial + bending components), in 12 bins from
    blue (low) to red (high), with triangulated faces like a Solid Edge result
    plot. A small colour bar and labels are placed beside the deformed beam.
    The original part can be hidden so the result reads like a result view.
    """
    from blackbyrd3d.core.mesh import MeshShape

    if not result or not result.get("geometry"):
        raise ValueError("Kein FEM-Ergebnis gespeichert; zuerst femloesen.")
    geom = result["geometry"]
    r = result.get("results") or {}
    disp = r.get("displacement") or {}
    dy_arr = np.asarray((disp.get("dy") or {}).get("values", []), dtype=float)
    dx_arr = np.asarray((disp.get("dx") or {}).get("values", []), dtype=float)
    dz_arr = np.asarray((disp.get("dz") or {}).get("values", []), dtype=float)
    x_arr, sigma = stress_field_from_result(result)
    n = min(len(x_arr), len(dy_arr), len(dx_arr), len(dz_arr), len(sigma))
    if n < 2:
        raise ValueError("Zu wenige Ergebnisarrays fuer das Ergebnisbild.")
    x_arr = x_arr[:n]
    dy_arr = dy_arr[:n]
    dx_arr = dx_arr[:n]
    dz_arr = dz_arr[:n]
    sigma = sigma[:n]
    scale = float(scale)
    if abs(scale) < 1e-9:
        scale = 1.0

    beam_i = np.asarray(geom["beam_i"], dtype=float)
    x_axis = np.asarray(geom["x_axis"], dtype=float)
    y_axis = np.asarray(geom["y_axis"], dtype=float)
    z_axis = np.asarray(geom["z_axis"], dtype=float)
    b = float(geom.get("width", 0.0))
    h = float(geom.get("thickness", 0.0))
    if b <= 0.0 or h <= 0.0:
        raise ValueError("Querschnittsmaße fehlen im Ergebnis.")

    # Local cross-section corners (y = thickness, z = width), in a winding
    # that gives outward normals for the closed beam mesh below.
    y_h = h / 2.0
    z_h = b / 2.0
    corners_yz = [
        (-y_h, -z_h),  # c0: y-, z-
        (-y_h, +z_h),  # c1: y-, z+
        (+y_h, +z_h),  # c2: y+, z+
        (+y_h, -z_h),  # c3: y+, z-
    ]

    def slice_points(k: int) -> np.ndarray:
        lx = float(x_arr[k]) + scale * float(dx_arr[k])
        ly = scale * float(dy_arr[k])
        lz = scale * float(dz_arr[k])
        center = beam_i + lx * x_axis + ly * y_axis + lz * z_axis
        return np.asarray([
            center + y * y_axis + z * z_axis for y, z in corners_yz
        ], dtype=float)

    max_sigma = float(np.max(sigma))
    denom = max_sigma if max_sigma > 1e-12 else 1.0
    n_bins = len(STRESS_BIN_COLORS)

    def bin_of(value: float) -> int:
        return int(np.clip(np.floor(float(value) / denom * n_bins),
                           0, n_bins - 1))

    bin_vertices = [[] for _ in range(n_bins)]
    bin_triangles = [[] for _ in range(n_bins)]
    bin_counts = [0] * n_bins          # vertex count already in each bin
    first_seg = None                   # (bin, base) of the first segment
    last_seg = None                    # (bin, base) of the last segment

    # Faces around the beam perimeter, as triangle pairs for each segment.
    for k in range(n - 1):
        s_mid = 0.5 * (float(sigma[k]) + float(sigma[k + 1]))
        bi = bin_of(s_mid)
        p0 = slice_points(k)
        p1 = slice_points(k + 1)
        # vertices 0..3 = slice k corners, 4..7 = slice k+1 corners
        verts = np.vstack((p0, p1))
        base = bin_counts[bi]
        bin_counts[bi] += 8
        bin_vertices[bi].append(verts)
        if k == 0:
            first_seg = (bi, base)
        if k == n - 2:
            last_seg = (bi, base)
        # bottom (y-), top (y+), left (z-), right (z+)
        tri = [
            (0, 4, 5), (0, 5, 1),   # bottom
            (2, 6, 7), (2, 7, 3),   # top
            (3, 7, 4), (3, 4, 0),   # left
            (1, 5, 6), (1, 6, 2),   # right
        ]
        bin_triangles[bi].extend((base + a, base + b, base + c)
                                 for a, b, c in tri)

    # End caps: start at slice 0 and end at slice n-1 (same colours as end
    # segments); cap triangles reuse the segment's slice vertices.
    if first_seg is not None:
        bi0, base0 = first_seg
        bin_triangles[bi0].extend([
            (base0 + 0, base0 + 1, base0 + 2),
            (base0 + 0, base0 + 2, base0 + 3),
        ])
    if last_seg is not None:
        bi1, base1 = last_seg
        # slice 1 of the last segment: indices base1 + 4..7
        bin_triangles[bi1].extend([
            (base1 + 5, base1 + 4, base1 + 7),
            (base1 + 5, base1 + 7, base1 + 6),
        ])

    # Materialise meshes per colour bin (empty bins skipped).
    all_world = []
    meshes = []
    for i in range(n_bins):
        if not bin_vertices[i]:
            continue
        verts = np.vstack(bin_vertices[i])
        tris = np.asarray(bin_triangles[i], dtype=np.int64)
        if len(tris) == 0:
            continue
        mesh = MeshShape(verts, tris, faceted=True)
        all_world.append(verts)
        meshes.append((i, mesh, verts, tris))

    if not all_world:
        raise ValueError("Kein Ergebnisnetz erzeugt.")
    world = np.vstack(all_world)
    bbox_min = world.min(axis=0)
    bbox_max = world.max(axis=0)

    layers = scene.layers
    layer = layers.find_by_name(layer_name)
    if layer is None:
        layer = layers.create(layer_name, color=(0.85, 0.85, 0.85))
    layer_id = layer.id
    # clear old result objects on this layer so repeated femvisual refreshes
    old_ids = [o.id for o in scene.all() if o.layer_id == layer_id]
    if old_ids:
        scene.remove_many(old_ids)
    try:
        layers.set_visible(layer_id, True)
    except Exception:
        pass

    created = []
    with scene.batched():
        for bin_idx, mesh, verts, tris in meshes:
            name = f"{obj.name} FEM Spannung {bin_idx + 1:02d}"
            try:
                ob = scene.add(mesh, name=name, layer_id=layer_id,
                               color=tuple(STRESS_BIN_COLORS[bin_idx]))
                created.append(ob)
            except Exception:
                pass

        # Colour legend beside the deformed beam (in the world XY plane at
        # the beam's z level, so it reads in the current viewport).
        max_dim = float(np.max(bbox_max - bbox_min))
        unit = max(5.0, 0.03 * max_dim)
        box_w = 2.0 * unit
        bin_h = unit
        box_thick = max(1.0, 0.15 * unit)
        bar_x = float(bbox_max[0]) + 2.0 * unit
        bar_y = float(bbox_min[1])
        bar_z = float(bbox_min[2])
        for i in range(n_bins):
            box = g.make_box((bar_x, bar_y + i * bin_h, bar_z),
                             box_w, bin_h * 0.95, box_thick)
            try:
                ob = scene.add(box, name=f"{obj.name} FEM Farbe {i + 1:02d}",
                               layer_id=layer_id,
                               color=tuple(STRESS_BIN_COLORS[i]))
                created.append(ob)
            except Exception:
                pass

        # Labels and title (best effort; font creation may be unavailable).
        try:
            from blackbyrd3d.core.text_object import TextShape
        except Exception:
            TextShape = None
        label_color = (0.95, 0.95, 0.95)
        label_h = max(3.0, 0.45 * unit)
        title_h = max(4.0, 0.65 * unit)
        title = (f"FEM – {obj.name} – Spannung [MPa] – "
                 f"verformt ×{scale:g}")
        if TextShape is not None:
            try:
                title_shape = TextShape(
                    title, title_h, font_family="sans",
                    origin=(bar_x, bar_y + n_bins * bin_h + 2.0 * unit,
                            bar_z))
                ob = scene.add(title_shape,
                               name=f"{obj.name} FEM Titel",
                               layer_id=layer_id, color=label_color)
                created.append(ob)
            except Exception:
                pass
            for i in range(n_bins):
                value = max_sigma * (i + 0.5) / n_bins
                label = f"{value:.2f}"
                try:
                    label_shape = TextShape(
                        label, label_h, font_family="sans",
                        origin=(bar_x + box_w + 0.5 * unit,
                                bar_y + i * bin_h + 0.2 * bin_h,
                                bar_z))
                    ob = scene.add(label_shape,
                                   name=f"{obj.name} FEM Label {i + 1:02d}",
                                   layer_id=layer_id, color=label_color)
                    created.append(ob)
                except Exception:
                    pass
            # maximum value line above the bar
            try:
                max_shape = TextShape(
                    f"Max {max_sigma:.2f} MPa", label_h,
                    font_family="sans",
                    origin=(bar_x, bar_y - 1.8 * label_h, bar_z))
                ob = scene.add(max_shape, name=f"{obj.name} FEM Max",
                               layer_id=layer_id, color=label_color)
                created.append(ob)
            except Exception:
                pass

        if hide_original:
            scene.update(obj.id, visible=False)
        else:
            scene.update(obj.id, visible=True)

    return {
        "layer": layer_name,
        "scale": scale,
        "bins": n_bins,
        "max_stress_mpa": max_sigma,
        "objects": len(created),
        "bbox": [[float(v) for v in bbox_min],
                 [float(v) for v in bbox_max]],
        "original_hidden": bool(hide_original),
    }


def parse_dofs(text: str) -> list[str]:
    tokens = [t for t in re.split(r"[\s,;]+", str(text or "").strip()) if t]
    out = []
    valid = set(_DOF_ORDER)
    for token in tokens:
        up = token.upper()
        if up not in valid:
            raise ValueError(f"Unbekannter Freiheitsgrad '{token}' "
                             "(erlaubt: DX,DY,DZ,RX,RY,RZ).")
        if up not in out:
            out.append(up)
    return out


def cylindrical_dofs(axis: str) -> list[str]:
    """Fix translations and all rotations except the rotation about `axis`."""
    axis = axis.lower()
    if axis not in ("x", "y", "z"):
        raise ValueError("Achse muss x, y oder z sein.")
    rotation = {"x": "RX", "y": "RY", "z": "RZ"}[axis]
    return [d for d in _DOF_ORDER if d != rotation]
