"""Gemeinsame Hilfen fuer assembly.py und kinematik.py (mit Szenenbezug).

Laden der Constraints aus dem user_text, Ebenen, Halten/Bewegen von Teilen,
Auswahl und der gemeinsame Zustand `state`. Beide Plugins importieren diese
Datei; weil Python sie nur einmal laedt, teilen sie sich `state`, `orphans`
und die Szene. Ein Unterstrich am Anfang verhindert, dass der Plugin-Lader
die Datei selbst als Plugin laedt.
"""
import json
import math
import time
from contextlib import contextmanager

import numpy as np

from _asmmath import *      # noqa: F401,F403
from blackbyrd3d.commands import base

state = {"auto": True, "busy": False, "suppress": False,
         "rev": -1, "warn_rev": -2}
orphans = []
members_cache = {}
_scene = [None]


def set_scene(scene):
    """Jedes Plugin meldet beim Start die Szene (fuer level_label)."""
    _scene[0] = scene


def geo():
    from blackbyrd3d.core import geometry as g
    return g


def frame_of(obj, idx):
    g = geo()
    faces = g.faces_of(obj.shape)
    if not (0 <= idx < len(faces)):
        return None
    f = g.mate_frame(faces[idx])
    if f is None:
        return None
    return f[0], np.array(f[1], float), np.array(f[2], float)


def edge_kind(edge):
    from OCP.GeomAbs import GeomAbs_CurveType as T
    t = geo().occ.edge_adaptor(edge).GetType()
    if t == T.GeomAbs_Line:
        return "line"
    return "circle" if t == T.GeomAbs_Circle else "curve"


def curve_pts(obj):
    g = geo()
    try:
        pts = g.curve_points(obj.shape)
    except Exception:                       # noqa: BLE001
        pts = []
    if not pts:
        pts = g.vertex_points(obj.shape)
    if not pts:
        raise KeyError("Punkt nicht lesbar")
    return pts


def point_of(obj, desc):
    """Punkt am Objekt: p<i> Ecke/Kurvenpunkt, m<i> Kantenmitte,
    c<i> Kreismittelpunkt der Kante i."""
    g = geo()
    kind, i = desc[0], int(desc[1:])
    if kind == "p":
        return np.array(curve_pts(obj)[i], float)
    if kind == "s":
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        face = g.faces_of(obj.shape)[i]
        sph = BRepAdaptor_Surface(face).Sphere()
        return np.array(g.pnt_tuple(sph.Location()), float)
    edge = g.edges_of(obj.shape)[i]
    if kind == "m":
        return np.array(g.sample_curve(edge, 21)[10], float)
    if kind == "c":
        ad = g.occ.edge_adaptor(edge)
        return np.array(g.pnt_tuple(ad.Circle().Location()), float)
    raise KeyError("Unbekannter Punkt " + desc)


def element_of(obj, desc):
    """Ziel-Element am Objekt: Punkt, Linie, Kurve oder Ebene."""
    g = geo()
    kind = desc[0]
    if kind in "pmcs":
        return {"role": "point", "p": point_of(obj, desc)}
    if kind == "f":
        fr = frame_of(obj, int(desc[1:]))
        if fr is None or fr[0] != "plane":
            raise KeyError("Fläche ist nicht eben")
        return {"role": "plane", "p": fr[1], "n": _unit(fr[2])}
    edges = g.edges_of(obj.shape)
    use = [edges[int(desc[1:])]] if kind == "e" else edges
    if not use:
        raise KeyError("Keine Kurve")
    if len(use) == 1 and edge_kind(use[0]) == "line":
        mid, d = g.edge_line(use[0])
        return {"role": "line", "p": np.array(mid, float),
                "d": _unit(d)}
    A, B = [], []
    for e_ in use:
        pts = np.array(g.sample_curve(e_, 200), float)
        A.append(pts[:-1])
        B.append(pts[1:])
    A, B = np.vstack(A), np.vstack(B)
    return {"role": "curve", "p": A.mean(axis=0), "A": A, "B": B}


def join_con(a, o, d):
    ea = element_of(a, d["fa"])
    pb = point_of(o, d["fb"])
    dist = float(d.get("o", 0.0))
    zero = np.zeros(3)
    con = dict(a=a.id, b=o.id, pa=ea["p"], da=zero, pb=pb, db=zero,
               offset=0.0, value=0.0)
    role = ea["role"]
    if role == "point":
        con["kind"], info = "pp", "Verbinden: Punkt auf Punkt"
    elif role == "line":
        con.update(kind="pl", da=ea["d"], value=dist)
        info = "Verbinden: Punkt auf Linie" + (
            f", Abstand {dist:g} mm" if dist else "")
    elif role == "plane":
        con.update(kind="pf", da=ea["n"], offset=dist)
        info = "Verbinden: Punkt auf Fläche" + (
            f", Abstand {dist:g} mm" if dist else "")
    else:
        con.update(kind="pc", aA=ea["A"], aB=ea["B"])
        info = "Verbinden: Punkt auf Kurve"
    con.update(info=info, aname=a.name, bname=o.name,
               label=f"{a.name} <- {o.name} [{info}]")
    return con


def select(c, req):
    """SelectReq, bei der auch gesperrte Objekte wählbar sind."""
    sc_ = c.scene
    prev = sc_.showing_only
    try:
        sc_.showing_only = frozenset(
            o.id for o in sc_.visible_objects())
    except Exception:                       # noqa: BLE001
        prev = None
    relock = []
    try:
        lay = sc_.layers
        for lid, la in list(lay._layers.items()):
            if la.locked:
                relock.append(lid)
                lay.set_locked(lid, False)
    except Exception:                       # noqa: BLE001
        pass
    try:
        return (yield req)
    finally:
        sc_.showing_only = prev
        for lid in relock:
            try:
                sc_.layers.set_locked(lid, True)
            except Exception:               # noqa: BLE001
                pass


@contextmanager
def hold(scene):
    """Änderungen bündeln; der Auto-Listener ignoriert sie."""
    prev = state["busy"]
    state["busy"] = True
    try:
        with scene.batched():
            yield
    finally:
        state["busy"] = prev
        state["rev"] = getattr(scene, "model_revision", -1)


def display_names(scene):
    """Anzeigename je Objekt; gleichnamige Teile werden durchnummeriert
    (name(1), name(2) ...), damit man sie auseinanderhält."""
    count, seen, out = {}, {}, {}
    objs = list(scene.all())
    for o in objs:
        count[o.name] = count.get(o.name, 0) + 1
    for o in objs:
        if count[o.name] > 1:
            seen[o.name] = seen.get(o.name, 0) + 1
            out[o.id] = f"{o.name}({seen[o.name]})"
        else:
            out[o.id] = o.name
    return out


def orphan_note(c):
    if orphans:
        c.echo(f"{len(orphans)} verwaiste Constraint(s) (Partner "
               f"gelöscht); asmclean entfernt sie.")


def load(scene):
    """Alle Constraints aus user_text + Menge der fixierten Teile."""
    cons, grounded, errors = [], set(), []
    orphans.clear()
    from blackbyrd3d.core import user_text as ut
    dn = display_names(scene)
    by_uid = {}
    for o in scene.all():
        u = ut.value_of(o.user_text, UID)
        if u:
            by_uid[u] = o
    for o in scene.all():
        if getattr(o, "locked", False):
            grounded.add(o.id)          # gesperrt = fest im Raum
        for k, v in (o.user_text or {}).items():
            kl = k.lower()
            if kl == GROUND and v:
                grounded.add(o.id)
            elif kl.startswith(PREFIX):
                try:
                    d = json.loads(v)
                    a = by_uid.get(d["a"])
                    if a is None:
                        raise KeyError("Partner fehlt")
                    if d.get("t") == "join":
                        jc = join_con(a, o, d)
                        an, bn = dn.get(a.id, a.name), dn.get(o.id, o.name)
                        jc.update(aname=an, bname=bn,
                                  label=f"{an} <- {bn} [{jc['info']}]")
                        cons.append(jc)
                        continue
                    fa = frame_of(a, d["fa"]); fb = frame_of(o, d["fb"])
                    if fa is None or fb is None:
                        raise KeyError("Fläche passt nicht mehr")
                    typ = d.get("t", "mate")
                    val = float(d.get("v", 0.0))
                    off, value = float(d.get("o", 0.0)), 0.0
                    dr = float(d.get("dr", 0.0))
                    if typ == "par":
                        kind, value = "par", float(np.sign(val))
                        info = ("Parallel, gegenüber" if val < -0.5 else
                                "Parallel, gleiche Richtung"
                                if val > 0.5 else "Parallel")
                    elif typ == "angle":
                        kind, value = "angle", np.radians(val)
                        info = f"Winkel {val:g} Grad"
                    elif typ == "dist":
                        if fa[0] != fb[0]:
                            raise KeyError("Abstand: gleiche Flächenart nötig")
                        if fa[0] == "plane":
                            kind, off = "plane", val
                        else:
                            kind, value = "axis_d", val
                        info = f"Abstand {val:g} mm"
                    else:
                        if fa[0] != fb[0]:
                            raise KeyError("Flächenart passt nicht mehr")
                        kind = fa[0]
                        info = ("Koaxial" if kind == "axis" else
                                "Mate" if abs(off) < 1e-12
                                else f"Mate, Abstand {off:g} mm")
                    if dr and kind in ("plane", "axis", "axis_d"):
                        info += (", gleiche Richtung" if kind == "plane"
                                 else ", Richtung gedreht")
                    an, bn = dn.get(a.id, a.name), dn.get(o.id, o.name)
                    cons.append(dict(kind=kind, a=a.id, b=o.id, dr=dr,
                                     pa=fa[1], da=_unit(fa[2]),
                                     pb=fb[1], db=_unit(fb[2]),
                                     offset=off, value=value,
                                     info=info, aname=an, bname=bn,
                                     label=f"{an} <- {bn} [{info}]"))
                except Exception as e:      # noqa: BLE001
                    if "Partner fehlt" in str(e):
                        orphans.append((o.id, k))
                    else:
                        errors.append(f"{dn.get(o.id, o.name)} {k}: {e}")
    return cons, grounded, errors


def effective_ground(cons, grounded):
    """Pro zusammenhängender Baugruppe: fixierte/gesperrte Teile, sonst
    die Wurzeln (Teile, die nie als B auftreten)."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for k in cons:
        parent[find(k["a"])] = find(k["b"])
    comps = {}
    for k in cons:
        comps.setdefault(find(k["a"]), []).append(k)
    result = set()
    for group in comps.values():
        bodies = {k["a"] for k in group} | {k["b"] for k in group}
        fixed = bodies & set(grounded)
        if fixed:
            result |= fixed
            continue
        bs = {k["b"] for k in group}
        roots = {k["a"] for k in group if k["a"] not in bs}
        result |= roots or {group[0]["a"]}
    return result


def level_label(key):
    sc = _scene[0]
    ids = members_cache.get(key) or []
    names = set()
    for i_ in ids:
        o = sc.get(i_) if sc is not None else None
        bid = getattr(o, "block_id", None)
        if bid and bid in getattr(sc, "block_defs", {}):
            names.add(sc.block_defs[bid]["name"])
    if len(names) == 1:
        return next(iter(names))
    return "Gruppe"


def build_levels(scene, cons, grounded):
    from blackbyrd3d.core.scene import GROUP_SEP, group_chain
    chains, members = {}, {}
    for o in scene.all():
        ch = group_chain(o.group_id)
        chains[o.id] = ch
        for d in range(1, len(ch) + 1):
            members.setdefault(GROUP_SEP.join(ch[:d]), []).append(o.id)
    members_cache.clear()
    members_cache.update(members)
    return levelize(cons, chains, members, grounded, GROUP_SEP,
                    level_label)


def level_sep():
    from blackbyrd3d.core.scene import GROUP_SEP
    return GROUP_SEP


def move_ids(scene, ids, m):
    mv = getattr(scene, "move", None)
    if mv is not None:
        try:
            mv(list(ids), m)
            return
        except Exception:                   # noqa: BLE001
            pass
    gm = geo()
    for oid in ids:
        o = scene.get(oid)
        if o is not None:
            scene.replace_shape(oid, gm.apply_matrix(o.shape, m))


def current_snap(scene):
    try:
        cons, grounded, _e = load(scene)
        levels, _s = build_levels(scene, cons, grounded)
        return {k: anchors_of(v["cons"]) for k, v in levels.items()}
    except Exception:                       # noqa: BLE001
        return {}


__all__ = ['geo', 'frame_of', 'edge_kind', 'curve_pts', 'point_of', 'element_of', 'join_con', 'select', 'hold', 'display_names', 'orphan_note', 'load', 'effective_ground', 'level_label', 'build_levels', 'level_sep', 'move_ids', 'current_snap', 'state', 'orphans', 'members_cache', 'base', '_scene', 'set_scene']
