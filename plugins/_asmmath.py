"""Rechenkern fuer assembly und kinematik (reine Mathematik, keine Szene).

Constraint-Residuen, Solver, Skelett-Analyse, Antriebe, inverse Kinematik
(ik_pull), Min/Max-Grenzen (joint_state, limit_*, merge_end ...) und die
Aufzeichnung der Bewegungen fuer asmreset (track_offset).
Wird von assembly.py, kinematik.py und _asmcore.py importiert; ein
Unterstrich am Anfang verhindert, dass der Plugin-Lader die Datei selbst
als Plugin laedt.
"""
import json
import math
import time
import numpy as np

PREFIX = "asm.c:"
GROUND = "asm.ground"
UID = "asm.uid"
FIT = "asm.fit"
DUP_OFFSET = 30.0
DUP_FIELDS = ("visible", "color", "material", "linetype",
              "print_width", "section_fill", "hatch_style", "draw_order")


# ------------------------------------------------------------ Mathematik
def _rotvec_matrix(rv):
    x, y, z = float(rv[0]), float(rv[1]), float(rv[2])
    t2 = x * x + y * y + z * z
    if t2 < 1e-24:
        return np.eye(3)
    th = math.sqrt(t2)
    s = math.sin(th) / th
    c = (1.0 - math.cos(th)) / t2
    return np.array([
        [1 - c * (y * y + z * z), c * x * y - s * z, c * x * z + s * y],
        [c * x * y + s * z, 1 - c * (x * x + z * z), c * y * z - s * x],
        [c * x * z - s * y, c * y * z + s * x, 1 - c * (x * x + y * y)]])


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def _closest_on_segments(p, A, B):
    """Naechster Punkt auf einer Menge von Strecken A->B."""
    AB = B - A
    L = np.maximum((AB * AB).sum(axis=1), 1e-18)
    t = np.clip(((p - A) * AB).sum(axis=1) / L, 0.0, 1.0)
    Q = A + t[:, None] * AB
    return Q[int(np.argmin(((Q - p) ** 2).sum(axis=1)))]


_ID3 = np.eye(3)
_Z3 = np.zeros(3)


def _cross(a, b):
    return np.array((a[1] * b[2] - a[2] * b[1],
                     a[2] * b[0] - a[0] * b[2],
                     a[0] * b[1] - a[1] * b[0]))


def _con_res(c, pose, out):
    """Residuum eines Constraints; pose(Körper) -> (R, t, Drehpunkt)."""
    def pt(body, q):
        R, t, cc = pose(body)
        return R @ (q - cc) + cc + t

    def dr(body, d):
        return pose(body)[0] @ d

    pa, da = pt(c["a"], c["pa"]), dr(c["a"], c["da"])
    pb, db = pt(c["b"], c["pb"]), dr(c["b"], c["db"])
    kind = c["kind"]
    if kind == "pp":
        out.extend(pb - pa)
    elif kind == "pl":
        w_ = _cross(pb - pa, da)
        if c.get("value", 0.0) > 1e-12:
            out.append(float(np.linalg.norm(w_)) - c["value"])
        else:
            out.extend(w_)
    elif kind == "pf":
        out.append(float(np.dot(pb - pa, da)) - c["offset"])
    elif kind == "pc":
        Ra, ta, ca = pose(c["a"])
        A = (c["aA"] - ca) @ Ra.T + ca + ta
        B = (c["aB"] - ca) @ Ra.T + ca + ta
        out.extend(pb - _closest_on_segments(pb, A, B))
    elif kind == "plane":
        out.extend(db - da if c.get("dr", 0.0) > 0.5 else db + da)
        out.append(float(np.dot(pb - pa, da)) - c["offset"])
    elif kind == "axis_d":
        out.extend(_cross(da, db))
        if c.get("dr", 0.0):
            out.extend(db - np.sign(c["dr"]) * da)
        w = pb - pa
        out.append(float(np.linalg.norm(w - np.dot(w, da) * da))
                   - c.get("value", 0.0))
    elif kind == "drv_rot":
        ka, ua, ub = dr(c["a"], c["da"]), dr(c["a"], c["ra"]), dr(c["b"], c["rb"])
        out.append(float(np.arctan2(float(np.dot(ka, _cross(ua, ub))),
                                    float(np.dot(ua, ub))))
                   - c.get("value", 0.0))
    elif kind == "drv_lin":
        ka = dr(c["a"], c["da"])
        out.append(float(np.dot(pb - pa, ka)) - c.get("value", 0.0))
    elif kind == "par":
        s_ = c.get("value", 0.0)
        if abs(s_) > 0.5:
            out.extend(db - np.sign(s_) * da)
        else:
            out.extend(_cross(da, db))
    elif kind == "angle":
        out.append(float(np.arctan2(np.linalg.norm(_cross(da, db)),
                                    np.dot(da, db)))
                   - c.get("value", 0.0))
    else:
        out.extend(_cross(da, db))
        if c.get("dr", 0.0):
            out.extend(db - np.sign(c["dr"]) * da)
        out.extend(_cross(pb - pa, da))


def _residuals(x, cons, index, pivots):
    memo = {}

    def pose(body):
        p_ = memo.get(body)
        if p_ is None:
            i = index.get(body)
            if i is None:
                p_ = (_ID3, _Z3, _Z3)
            else:
                p = x[6 * i:6 * i + 6]
                p_ = (_rotvec_matrix(p[3:]), p[:3], pivots[body])
            memo[body] = p_
        return p_

    out = []
    for c in cons:
        _con_res(c, pose, out)
    return np.array(out, float)


def solve_constraints(cons, grounded, tol=1e-6, iters=60, trace=None):
    """cons: Liste von dict(kind,a,b,pa,da,pb,db,offset) in Weltkoordinaten.
    Rueckgabe: (status, dof, {body: 4x4})."""
    bodies = []
    for c in cons:
        for k in ("a", "b"):
            if c[k] not in grounded and c[k] not in bodies:
                bodies.append(c[k])
    if not bodies:
        return "fixed", 0, {}
    index = {b: i for i, b in enumerate(bodies)}
    acc = {b: [] for b in bodies}
    for c in cons:
        acc.get(c["a"], []).append(c["pa"])
        acc.get(c["b"], []).append(c["pb"])
    pivots = {b: np.mean(acc[b], axis=0) for b in bodies}
    x = _initial_guess(cons, bodies, index, pivots, grounded)

    def f(v):
        return _residuals(v, cons, index, pivots)

    r = f(x)
    for _ in range(iters):
        if np.linalg.norm(r) < tol:
            break
        J = np.empty((len(r), len(x)))
        for j in range(len(x)):
            h = np.zeros(len(x)); h[j] = 1e-6
            J[:, j] = (f(x + h) - r) / 1e-6
        dx = np.linalg.lstsq(J, -r, rcond=1e-9)[0]
        step = 1.0
        while step > 1e-4:
            r2 = f(x + step * dx)
            if np.linalg.norm(r2) < np.linalg.norm(r):
                x, r = x + step * dx, r2
                break
            step /= 2
        else:
            break
    J = np.empty((len(r), len(x)))
    for j in range(len(x)):
        h = np.zeros(len(x)); h[j] = 1e-6
        J[:, j] = (f(x + h) - r) / 1e-6
    rank = int(np.linalg.matrix_rank(J, tol=1e-5)) if J.size else 0
    dof = len(x) - rank
    if np.linalg.norm(r) >= max(tol, 1e-5):
        if trace is not None:
            trace.update(x=x, index=index, pivots=pivots)
        return "conflict", dof, {}
    mats = {}
    for b, i in index.items():
        p = x[6 * i:6 * i + 6]
        R = _rotvec_matrix(p[3:])
        m = np.eye(4)
        m[:3, :3] = R
        m[:3, 3] = pivots[b] - R @ pivots[b] + p[:3]
        mats[b] = m
    return ("under" if dof else "fully"), dof, mats


MAX_LEVEL = 6


def level_depth(key, sep):
    """Zahl der Gruppen, in denen eine Ebene liegt (oberste Ebene: 0)."""
    return len(key.split(sep)) if key else 0


def levelize(cons, chains, members, locked, sep, label_of=None,
             max_level=MAX_LEVEL):
    """Constraints nach Ebenen ordnen. Ein Constraint gehört zur innersten
    Gruppe, die beide Teile enthält; dort sind die Kinder dieser Gruppe
    (Untergruppen oder lose Teile) die starren Körper. Constraints darunter
    sind für diese Ebene unsichtbar.
    chains: Objekt-ID -> Gruppenkette, members: Gruppenschlüssel -> IDs,
    locked: gesperrte Objekt-IDs. Rückgabe: (Ebenen, übersprungene)."""
    levels, skipped = {}, 0
    for k in cons:
        ca, cb = chains.get(k["a"], []), chains.get(k["b"], [])
        n = 0
        for x, y in zip(ca, cb):
            if x != y:
                break
            n += 1
        if n > max_level:
            skipped += 1
            continue
        ua = "g:" + sep.join(ca[:n + 1]) if len(ca) > n else k["a"]
        ub = "g:" + sep.join(cb[:n + 1]) if len(cb) > n else k["b"]
        lev = levels.setdefault(sep.join(ca[:n]), {
            "cons": [], "ground": set(), "units": {}, "unit_of": {}})
        q = dict(k)
        q.update(a=ua, b=ub, oa=k["a"], ob=k["b"])
        if label_of is not None:
            if ua.startswith("g:"):
                q["aname"] = label_of(ua[2:])
            if ub.startswith("g:"):
                q["bname"] = label_of(ub[2:])
        lev["cons"].append(q)
        lev["unit_of"][k["a"]] = ua
        lev["unit_of"][k["b"]] = ub
        for u in (ua, ub):
            if u in lev["units"]:
                continue
            ids = members.get(u[2:], []) if u.startswith("g:") else [u]
            lev["units"][u] = ids
            if ids and all(i in locked for i in ids):
                lev["ground"].add(u)
    return levels, skipped


def analyze_skeleton(cons, grounded, tol=1e-4):
    """Kinematisches Gerüst aus den Constraints: Körper ohne Relativbewegung
    werden zu Gliedern, Glieder sind durch Gelenke verbunden. Rechnet mit den
    infinitesimalen Bewegungsmöglichkeiten (Nullraum der Jacobi-Matrix) an
    der aktuellen Lage."""
    bodies = []
    for c in cons:
        for k in ("a", "b"):
            if c[k] not in grounded and c[k] not in bodies:
                bodies.append(c[k])
    if not bodies:
        return None
    index = {b: i for i, b in enumerate(bodies)}
    acc = {}
    for c in cons:
        acc.setdefault(c["a"], []).append(c["pa"])
        acc.setdefault(c["b"], []).append(c["pb"])
    pivots = {b: np.mean(acc[b], axis=0) for b in bodies}
    allp = np.array([p for v in acc.values() for p in v], float)
    L = max(1.0, float(np.ptp(allp, axis=0).max()))
    n = len(bodies)
    D = np.ones(6 * n)
    for i in range(n):
        D[6 * i:6 * i + 3] = L
    x0 = np.zeros(6 * n)
    r0 = _residuals(x0, cons, index, pivots)
    J = np.empty((len(r0), 6 * n))
    for j in range(6 * n):
        h = np.zeros(6 * n)
        h[j] = 1e-6 * D[j]
        J[:, j] = (_residuals(x0 + h, cons, index, pivots) - r0) / 1e-6
    _u, S, Vt = np.linalg.svd(J, full_matrices=True)
    smax = float(S.max()) if S.size else 1.0
    rank = int(np.sum(S > tol * max(smax, 1.0)))
    N = Vt[rank:].T
    k = N.shape[1]
    xm = D[:, None] * N
    tw = {}
    for b, i in index.items():
        t = xm[6 * i:6 * i + 3, :]
        om = xm[6 * i + 3:6 * i + 6, :]
        v0 = t - np.cross(om.T, pivots[b]).T
        tw[b] = np.vstack([v0 / L, om])
    zero = np.zeros((6, k))
    for g_ in grounded:
        tw[g_] = zero
    for c in cons:
        for kk in ("a", "b"):
            tw.setdefault(c[kk], zero)
    reps, link_of = [], {}
    for b in list(tw):
        for li, rep in enumerate(reps):
            if k == 0 or float(np.max(np.abs(tw[b] - rep))) < 1e-3:
                link_of[b] = li
                break
        else:
            reps.append(tw[b])
            link_of[b] = len(reps) - 1
    ground_link = None
    for li, rep in enumerate(reps):
        if k == 0 or float(np.max(np.abs(rep))) < 1e-3:
            ground_link = li
    links = [{"bodies": [], "ground": li == ground_link}
             for li in range(len(reps))]
    for b, li in link_of.items():
        links[li]["bodies"].append(b)
    pairs = set()
    for c in cons:
        la, lb = link_of[c["a"]], link_of[c["b"]]
        if la != lb:
            pairs.add((min(la, lb), max(la, lb)))
    joints = []
    for la, lb in sorted(pairs):
        dl = reps[lb] - reps[la]
        if k == 0:
            continue
        U2, S2, Vt2 = np.linalg.svd(dl, full_matrices=False)
        r = int(np.sum(S2 > 1e-3))
        if r == 0:
            continue
        refs = [(c_["pa"] + c_["pb"]) / 2 for c_ in cons
                if {link_of[c_["a"]], link_of[c_["b"]]} == {la, lb}]
        j = {"a": la, "b": lb, "rank": r, "type": f"Gelenk mit {r} FG",
             "axis": None, "point": None, "row": S2[0] * Vt2[0],
             "ref": np.mean(refs, axis=0) if refs else np.zeros(3)}
        s = U2[:, 0]
        wv, v0 = s[3:6], s[0:3] * L
        if r == 1:
            wn = float(np.linalg.norm(wv))
            if wn < 1e-4:
                j.update(type="Schiebegelenk",
                         axis=v0 / max(np.linalg.norm(v0), 1e-12))
            else:
                ax = wv / wn
                j["axis"] = ax
                j["point"] = np.cross(wv, v0) / wn ** 2
                j["type"] = ("Drehgelenk"
                             if abs(float(np.dot(ax, v0))) / wn < 1e-3 * L
                             else "Schraubgelenk")
        elif r == 2:
            W = U2[3:6, :2]
            sw = np.linalg.svd(W, compute_uv=False)
            if sw[0] > 1e-4 and sw[1] < 1e-4:
                j["type"] = "Zylindergelenk (Drehen + Schieben)"
        joints.append(j)
    loops = max(0, len(joints) - (len(links) - 1))
    return {"links": links, "joints": joints, "dof": k, "loops": loops,
            "bodies": len(bodies) + len(set(grounded) & set(tw)),
            "link_of": link_of, "ground_link": ground_link}


def place_matrix(fa, fb, flip=False, value=None):
    """Vorschau: 4x4, das Teil B (Rahmen fb) zu Teil A (Rahmen fa) stellt.
    value None: nur parallel; Zahl: Abstand (Ebene) bzw. Achsabstand."""
    ka = fa[0]
    pa = np.asarray(fa[1], float)
    na = _unit(np.asarray(fa[2], float))
    pb = np.asarray(fb[1], float)
    nb = _unit(np.asarray(fb[2], float))
    if ka == "plane":
        aim = na if flip else -na
    else:
        aim = na if (float(np.dot(nb, na)) >= 0) != flip else -na
    Rm = _rot_between(nb, aim)
    shift = np.zeros(3)
    if value is not None:
        if ka == "plane":
            shift = float(np.dot(pa + value * na - pb, na)) * na
        else:
            w_ = pa - pb
            w_ = w_ - float(np.dot(w_, na)) * na
            if value > 1e-12:
                if np.linalg.norm(w_) < 1e-9:
                    w_ = np.cross(na, [1.0, 0.0, 0.0])
                    if np.linalg.norm(w_) < 1e-6:
                        w_ = np.cross(na, [0.0, 1.0, 0.0])
                w_ = w_ - _unit(w_) * value
            shift = w_
    M = np.eye(4)
    M[:3, :3] = Rm
    M[:3, 3] = pb + shift - Rm @ pb
    return M


def recenter(items, mats):
    """Nach einem Schritt die Anker der bewegten Glieder nachführen, damit
    der nächste Schritt wieder von Null aus gerechnet wird."""
    for q in items:
        for side, pts, dirs in (("a", ("pa", "aA", "aB"), ("da", "ra")),
                                ("b", ("pb",), ("db", "rb"))):
            m = mats.get(q[side])
            if m is None:
                continue
            Rm, t = m[:3, :3], m[:3, 3]
            for key in pts:
                if key in q:
                    q[key] = Rm @ q[key] + t
            for key in dirs:
                if key in q:
                    q[key] = Rm @ q[key]


def _numeric_jacobian(cons, index, pivots, v, r, offs, touch, D=None):
    """Ableitung der Residuen nach den Körperlagen. Pro Variable wird nur
    die Lage eines Körpers neu gerechnet und nur die Constraints, an denen
    er hängt."""
    n = 6 * len(index)

    def pose_at(vec, b):
        i = index.get(b)
        if i is None:
            return (_ID3, _Z3, _Z3)
        p = vec[6 * i:6 * i + 6]
        return (_rotvec_matrix(p[3:]), p[:3], pivots[b])

    base = {b: pose_at(v, b) for b in index}
    J = np.zeros((int(offs[-1]), n))
    for b, i in index.items():
        for d in range(6):
            j = 6 * i + d
            v2 = v.copy()
            v2[j] += 1e-6
            pb_ = pose_at(v2, b)

            def pose(body, b=b, pb_=pb_):
                if body == b:
                    return pb_
                return base.get(body, (_ID3, _Z3, _Z3))
            for ci in touch[b]:
                out = []
                _con_res(cons[ci], pose, out)
                J[offs[ci]:offs[ci + 1], j] = (
                    np.array(out) - r[offs[ci]:offs[ci + 1]]) / 1e-6
    return J


def _structure(cons, grounded):
    bodies = []
    for c in cons:
        for k in ("a", "b"):
            if c[k] not in grounded and c[k] not in bodies:
                bodies.append(c[k])
    index = {b: i for i, b in enumerate(bodies)}
    touch = {b: [] for b in bodies}
    for ci, c in enumerate(cons):
        for k in ("a", "b"):
            if c[k] in touch and (not touch[c[k]] or touch[c[k]][-1] != ci):
                touch[c[k]].append(ci)
    return bodies, index, touch


def _col_scale(cons, n_bodies):
    pts = [p for c in cons for p in (c["pa"], c["pb"])]
    ext = 1.0
    if pts:
        ext = max(1.0, float(np.ptp(np.array(pts, float), axis=0).max()))
    D = np.ones(6 * n_bodies)
    for i in range(n_bodies):
        D[6 * i:6 * i + 3] = ext
    return D


def prune_constraints(cons, grounded, pivots):
    """Constraints weglassen, die der Bewegung nichts Neues hinzufügen
    (doppelt gesetzte oder durch Schleifen überzählige). Geprüft wird am
    Rang der Ableitung; der Freiheitsgrad bleibt derselbe."""
    bodies, index, touch = _structure(cons, grounded)
    if not bodies:
        return list(cons)
    n = 6 * len(bodies)
    x0 = np.zeros(n)
    sizes = [len(_residuals(x0, [c], index, pivots)) for c in cons]
    offs = np.concatenate([[0], np.cumsum(sizes)]).astype(int)
    r0 = _residuals(x0, cons, index, pivots)
    J = _numeric_jacobian(cons, index, pivots, x0, r0, offs, touch)
    Js = J * _col_scale(cons, len(bodies))[None, :]
    smax = float(np.linalg.norm(Js, 2)) if Js.size else 1.0
    tol = 1e-5 * max(smax, 1e-9)
    Q = np.zeros((0, n))
    keep = []
    for ci in range(len(cons)):
        B = Js[offs[ci]:offs[ci + 1]]
        Bp = B - (B @ Q.T) @ Q if Q.shape[0] else B
        if not Bp.size:
            continue
        _u, S, Vt = np.linalg.svd(Bp, full_matrices=False)
        rk = int(np.sum(S > tol))
        if rk:
            keep.append(ci)
            Q = np.vstack([Q, Vt[:rk]])
    return [cons[i] for i in keep]


def continuation_step(cons, grounded, pivots, jc, tol=1e-8, iters=12):
    """Ein kleiner Schritt: Newton von der aktuellen Lage aus. Die Ableitung
    und ihre Zerlegung werden über mehrere Schritte wiederverwendet (jc) und
    nur bei Bedarf erneuert. Rückgabe: (ok, {Körper: 4x4}, Verspannung)."""
    bodies, index, touch = _structure(cons, grounded)
    if not bodies:
        return True, {}, 0.0
    n = 6 * len(bodies)
    key = tuple((c["a"], c["b"], c["kind"]) for c in cons)
    if jc.get("key") != key:
        jc.clear()
        jc["key"] = key
    if "sizes" not in jc:
        x0 = np.zeros(n)
        jc["sizes"] = [len(_residuals(x0, [c], index, pivots))
                       for c in cons]
        jc["D"] = _col_scale(cons, len(bodies))
    sizes, D = jc["sizes"], jc["D"]
    offs = np.concatenate([[0], np.cumsum(sizes)]).astype(int)

    def f(v):
        return _residuals(v, cons, index, pivots)

    def make(v, r):
        J = _numeric_jacobian(cons, index, pivots, v, r, offs, touch)
        U, S, Vt = np.linalg.svd(J * D[None, :], full_matrices=False)
        kk = int(np.sum(S > 1e-5 * max(float(S.max()), 1e-12)))
        return J, (U[:, :kk], S[:kk], Vt[:kk])

    def run(fac, fresh):
        x = np.zeros(n)
        r = f(x)
        recomputed = fresh
        U, S, Vt = fac
        rr = float(np.linalg.norm(U.T @ r))
        rr0, rr_old, just = rr, rr, fresh
        for it in range(iters):
            if rr < tol:
                break
            dx = D * (Vt.T @ ((U.T @ -r) / S))
            if np.linalg.norm(dx / D) > 1e3:
                return False, x, r, fac, recomputed
            step, accepted = 1.0, False
            while step > 1e-3:
                r2 = f(x + step * dx)
                rr2 = float(np.linalg.norm(U.T @ r2))
                if rr2 < rr:
                    x, r, rr_old, rr, accepted = x + step * dx, r2, rr, rr2, True
                    break
                step /= 2
            if not accepted:
                if just:
                    return False, x, r, fac, recomputed
                _J, fac = make(x, r)
                U, S, Vt = fac
                rr = float(np.linalg.norm(U.T @ r))
                recomputed, just = True, True
                continue
            just = False
            if it >= 3 and rr > 0.5 * rr0:
                return False, x, r, fac, recomputed
            if rr > 0.3 * rr_old:
                _J, fac = make(x, r)
                U, S, Vt = fac
                rr = float(np.linalg.norm(U.T @ r))
                recomputed, just = True, True
        return rr < 1e-7, x, r, fac, recomputed

    fac = jc.get("fac")
    res = None
    if fac is not None and jc.get("age", 99) < 4:
        res = run(fac, False)
    if res is None or not res[0]:
        x0 = np.zeros(n)
        _J, fac = make(x0, f(x0))
        res = run(fac, True)
    ok, x, r, fac, recomputed = res
    if not ok:
        jc.pop("fac", None)
        return False, {}, 0.0
    jc["fac"] = fac
    jc["age"] = 0 if recomputed else jc.get("age", 0) + 1
    tension = (float(np.linalg.norm(r[:int(offs[-2])]))
               if len(cons) > 1 else 0.0)
    mats = {}
    for b, i in index.items():
        p = x[6 * i:6 * i + 6]
        Rm = _rotvec_matrix(p[3:])
        m = np.eye(4)
        m[:3, :3] = Rm
        m[:3, 3] = pivots[b] - Rm @ pivots[b] + p[:3]
        mats[b] = m
    return True, mats, tension


def pick_drivers(joints, dof):
    """Unabhängige Antriebe wählen: erst Schiebegelenke (Zylinder), dann
    Drehgelenke am festen Glied, dann übrige Drehgelenke."""
    cand = [j for j in joints if j["rank"] == 1
            and j["type"] in ("Drehgelenk", "Schiebegelenk")]

    def order(j):
        return 0 if j["type"] == "Schiebegelenk" else 1
    cand.sort(key=order)
    chosen, rows = [], []
    for j in cand:
        trial = rows + [j["row"]]
        if np.linalg.matrix_rank(np.array(trial), tol=1e-6) > len(rows):
            rows = trial
            chosen.append(j)
        if len(chosen) >= dof:
            break
    return chosen


def make_drive(j):
    """Antrieb aus einem Gelenk: Drehwinkel um die Achse oder Hub entlang
    der Richtung, relativ zur aktuellen Stellung."""
    ax = _unit(np.asarray(j["axis"], float))
    ref = np.asarray(j["ref"], float)
    if j["type"] == "Schiebegelenk":
        return {"kind": "drv_lin", "a": j["a"], "b": j["b"], "pa": ref.copy(),
                "pb": ref.copy(), "da": ax.copy(), "db": ax.copy(),
                "unit": "mm"}
    pt = np.asarray(j["point"], float)
    perp = np.cross(ax, [1.0, 0.0, 0.0])
    if np.linalg.norm(perp) < 1e-6:
        perp = np.cross(ax, [0.0, 1.0, 0.0])
    perp = _unit(perp)
    return {"kind": "drv_rot", "a": j["a"], "b": j["b"], "pa": pt.copy(),
            "pb": pt.copy(), "da": ax.copy(), "db": ax.copy(),
            "ra": perp.copy(), "rb": perp.copy(), "unit": "Grad"}


def drive_move(st, drv, target, h):
    """Antrieb um `target` ändern (mm bzw. Grad), in kleinen Schritten.
    Rückgabe: (erreichte Änderung, 'ok', 'grenze', 'spannung' oder
    'anschlag'). 'anschlag' = eine gesetzte Min/Max-Grenze (Name in
    st['limit_hit']) hat den Schritt gestoppt."""
    scale = np.pi / 180.0 if drv["unit"] == "Grad" else 1.0
    sign = 1.0 if target >= 0 else -1.0
    left, done_, step = abs(target), 0.0, h
    reason = "grenze"
    st["limit_hit"] = None
    lims = st.get("limits") or []
    base = float(np.linalg.norm(_residuals(np.zeros(0), st["all"], {}, {})))
    jc = st.setdefault("jc", {})
    while left > 1e-9:
        reason = "grenze"
        s = min(step, left)
        dc = dict(drv)
        dc["value"] = sign * s * scale
        ok, mats, _t = continuation_step(st["cons"] + [dc], st["ground"],
                                         st["pivots"], jc)
        hit = None
        if ok:
            trial = [dict(q) for q in st["all"]]
            recenter(trial, mats)
            tension = float(np.linalg.norm(
                _residuals(np.zeros(0), trial, {}, {})))
            if tension > max(2.0 * base, base + 1e-3):
                ok = False
                reason = "spannung"
        if ok and lims:
            ok, hit = limits_ok(st, lims, mats, limits_now(st, lims))
            if not ok:
                reason = "anschlag"
                st["limit_hit"] = hit
        if ok:
            alld = st.get("drivers") or [drv]
            recenter(st["all"] + alld, mats)
            for dd in alld:
                dd["pb"] = dd["pa"].copy()
                dd["db"] = dd["da"].copy()
                if "rb" in dd:
                    dd["rb"] = dd["ra"].copy()
            for lk, m in mats.items():
                st["mats"][lk] = m @ st["mats"].get(lk, np.eye(4))
                st["pivots"][lk] = m[:3, :3] @ st["pivots"][lk] + m[:3, 3]
            if lims:
                limits_ratchet(st, lims)
            done_ += sign * s
            left -= s
            step = min(h, step * 1.5)
        else:
            jc.pop("fac", None)
            step = s / 2
            if step < (h / 512 if reason == "anschlag" else h / 16):
                return done_, reason
    st["limit_hit"] = None
    return done_, "ok"


def build_drive_model(cons, grounded):
    """Gerüst + Antriebe für die Bewegung: (Analyse, Zustand, Antriebe)."""
    res = analyze_skeleton(cons, grounded)
    if res is None or res["ground_link"] is None or res["dof"] == 0:
        return None
    lo = res["link_of"]
    lcons = []
    for k in cons:
        la, lb = lo[k["a"]], lo[k["b"]]
        if la == lb:
            continue
        q = {key: (v.copy() if isinstance(v, np.ndarray) else v)
             for key, v in k.items()}
        q.update(a=la, b=lb)
        lcons.append(q)
    acc = {}
    for q in lcons:
        acc.setdefault(q["a"], []).append(q["pa"])
        acc.setdefault(q["b"], []).append(q["pb"])
    pivots = {b: np.mean(v, axis=0) for b, v in acc.items()}
    ground = {res["ground_link"]}
    pruned = prune_constraints(lcons, ground, pivots)
    drivers = [dict(make_drive(j), joint=j)
               for j in pick_drivers(res["joints"], res["dof"])]
    st = {"all": lcons, "cons": pruned, "ground": ground, "mats": {},
          "drivers": drivers, "pivots": pivots, "jc": {}}
    return res, st, drivers


def _cross_mat(v):
    return np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]],
                     [-v[1], v[0], 0.0]])


def grip_position(st, link, grip0):
    """Aktuelle Weltlage eines Greifpunkts (Ursprungslage grip0) am Glied."""
    m = st["mats"].get(link)
    g = np.asarray(grip0, float)
    return g if m is None else m[:3, :3] @ g + m[:3, 3]


def _apply_mats(st, mats):
    """Ein gelöster Schritt wird zum neuen Ausgangszustand (wie asmdrive)."""
    alld = st.get("drivers") or []
    recenter(st["all"] + alld, mats)
    for dd in alld:
        dd["pb"] = dd["pa"].copy()
        dd["db"] = dd["da"].copy()
        if "rb" in dd:
            dd["rb"] = dd["ra"].copy()
    for lk, m in mats.items():
        st["mats"][lk] = m @ st["mats"].get(lk, np.eye(4))
        st["pivots"][lk] = m[:3, :3] @ st["pivots"][lk] + m[:3, 3]


def ik_pull(st, link, grip0, target, rot_step=None, use_pos=True,
            max_iter=8, budget=0.05, tol=0.02, max_rot=0.05):
    """Greifpunkt und/oder Orientierung eines Glieds zum Ziel führen
    (inverse Kinematik). Der Zug läuft im Nullraum der Constraints, also nur
    entlang der Freiheitsgrade; danach folgt die Korrektur auf die
    Constraints. Verlangt wird nur, was angegeben ist: `target` (Punkt, wenn
    use_pos) und `rot_step` (Drehung als Rotationsvektor in der Welt, wenn
    nicht None); was nicht verlangt wird, darf sich frei einstellen.
    Rückgabe: (Restfehler in mm, 'ok' | 'grenze' | 'spannung' | 'fest')."""
    t_start = time.perf_counter()
    cons, ground, pivots = st["cons"], st["ground"], st["pivots"]
    bodies, index, touch = _structure(cons, ground)
    target = np.asarray(target, float)
    use_rot = rot_step is not None
    if link not in index or not (use_pos or use_rot):
        return 0.0, "fest" if link not in index else "ok"
    nb = len(bodies)
    n = 6 * nb
    ik = st.setdefault("ik", {})
    key = tuple((c["a"], c["b"], c["kind"]) for c in cons)
    if ik.get("key") != key:
        ik.clear()
        ik["key"] = key
        x0 = np.zeros(n)
        ik["sizes"] = [len(_residuals(x0, [c], index, pivots)) for c in cons]
        ik["D"] = _col_scale(cons, nb)
    sizes, D = ik["sizes"], ik["D"]
    offs = np.concatenate([[0], np.cumsum(sizes)]).astype(int)
    lscale = max(0.25 * float(D[0]), 1.0)
    base = float(np.linalg.norm(_residuals(np.zeros(0), st["all"], {}, {})))
    lims = st.get("limits") or []
    hit = None
    st["limit_hit"] = None
    m0 = st["mats"].get(link)
    r_target = (_rotvec_matrix(np.asarray(rot_step, float))
                @ (np.eye(3) if m0 is None else m0[:3, :3])) if use_rot \
        else None

    def task_error():
        parts = []
        if use_pos:
            parts.append(target - grip_position(st, link, grip0))
        if use_rot:
            mm = st["mats"].get(link)
            rc = np.eye(3) if mm is None else mm[:3, :3]
            parts.append(lscale * _matrix_rotvec(r_target @ rc.T))
        return np.concatenate(parts)

    status = "ok"
    e = task_error()
    dist = float(np.linalg.norm(e))
    for it in range(max_iter):
        e = task_error()
        dist = float(np.linalg.norm(e))
        if dist < tol:
            break
        if it > 0 and time.perf_counter() - t_start > budget:
            break
        p = grip_position(st, link, grip0)
        x0 = np.zeros(n)
        r0 = _residuals(x0, cons, index, pivots)
        J = _numeric_jacobian(cons, index, pivots, x0, r0, offs, touch)
        U, S, Vt = np.linalg.svd(J * D[None, :], full_matrices=True)
        kk = int(np.sum(S > 1e-5 * max(float(S.max()), 1e-12))) if S.size else 0
        N = Vt[kk:].T
        if N.shape[1] == 0:
            return dist, "grenze"
        i = index[link]
        rows = []
        if use_pos:
            Jp = np.zeros((3, n))
            Jp[:, 6 * i:6 * i + 3] = np.eye(3)
            Jp[:, 6 * i + 3:6 * i + 6] = -_cross_mat(p - pivots[link])
            rows.append(Jp)
        if use_rot:
            Jr = np.zeros((3, n))
            Jr[:, 6 * i + 3:6 * i + 6] = lscale * np.eye(3)
            rows.append(Jr)
        Am = (np.vstack(rows) * D[None, :]) @ N
        Ua, Sa, Vta = np.linalg.svd(Am, full_matrices=False)
        lam = 0.05 * max(float(Sa.max()), 1e-9)
        el = e * min(1.0, 50.0 / dist)
        y = Vta.T @ ((Sa / (Sa ** 2 + lam ** 2)) * (Ua.T @ el))
        dx = D * (N @ y)
        ls = []
        if lims:
            ls = [limit_eval(st, L, index, pivots, n) for L in lims]
            act = {}
            for _round in range(len(lims) + 1):
                new = False
                for k, ev in enumerate(ls):
                    if ev is None or k in act:
                        continue
                    u_, lb_, ub_, g_ = ev
                    du = float(g_ @ dx)
                    if du > 1e-12 and u_ + du > ub_ + 1e-9:
                        act[k], new = max(ub_ - u_, 0.0), True
                    elif du < -1e-12 and u_ + du < lb_ - 1e-9:
                        act[k], new = min(lb_ - u_, 0.0), True
                if not new:
                    break
                C = np.array([(ls[k][3] * D) @ N for k in act])
                y = _constrained_ls(Am, el, C, np.array(list(act.values())))
                dx = D * (N @ y)
            if act:
                hit = lims[next(iter(act))]["label"]
        rot = max(float(np.linalg.norm(dx[6 * j + 3:6 * j + 6]))
                  for j in range(nb))
        dx *= min(1.0, max_rot / max(rot, 1e-12))
        Uk, Sk, Vk = U[:, :kk], S[:kk], Vt[:kk]
        accepted = False
        blocked = None
        mats = {}
        before = [None if e_ is None else e_[:3] for e_ in ls]
        for _try in range(3):
            x = dx.copy()
            rr = 1.0
            for _ in range(4):
                r = _residuals(x, cons, index, pivots)
                rr = float(np.linalg.norm(Uk.T @ r))
                if rr < 1e-7:
                    break
                x = x - D * (Vk.T @ ((Uk.T @ r) / Sk))
            if rr < 1e-6:
                mats = {}
                for b, j in index.items():
                    q = x[6 * j:6 * j + 6]
                    Rm = _rotvec_matrix(q[3:])
                    m = np.eye(4)
                    m[:3, :3] = Rm
                    m[:3, 3] = pivots[b] - Rm @ pivots[b] + q[:3]
                    mats[b] = m
                if lims:
                    ok_l, nm = limits_ok(st, lims, mats, before)
                    if not ok_l:
                        blocked = nm
                        dx = dx * 0.5
                        continue
                accepted = True
                break
            dx = dx * 0.5
        if not accepted:
            if blocked:
                status, hit = "anschlag", blocked
            else:
                status = "spannung"
            break
        trial = [dict(q) for q in st["all"]]
        recenter(trial, mats)
        tension = float(np.linalg.norm(_residuals(np.zeros(0), trial, {}, {})))
        if tension > max(2.0 * base, base + 1e-3):
            status = "spannung"
            break
        _apply_mats(st, mats)
        if lims:
            limits_ratchet(st, lims)
        dnew = float(np.linalg.norm(task_error()))
        if dist - dnew < 1e-4:
            dist = dnew
            status = "grenze" if dnew > tol else "ok"
            if status == "grenze" and hit:
                status = "anschlag"
            break
        dist = dnew
    else:
        dist = float(np.linalg.norm(task_error()))
    st["limit_hit"] = hit if status == "anschlag" else None
    return dist, status






def anchors_of(cons):
    """Je Teil die Weltlage seiner Constraint-Anker (Punkt + Richtung);
    ändert sie sich, wurde das Teil bewegt."""
    acc = {}
    for k in cons:
        acc.setdefault(k["a"], []).append(np.concatenate([k["pa"], k["da"]]))
        acc.setdefault(k["b"], []).append(np.concatenate([k["pb"], k["db"]]))
    return {b: np.array(v, float) for b, v in acc.items()}


def moved_parts(old, now, grounded, tol=1e-6):
    """Teile, deren Anker sich seit dem letzten Lösen verschoben haben."""
    return {b for b, v in now.items()
            if b not in grounded and b in old and old[b].shape == v.shape
            and not np.allclose(old[b], v, atol=tol)}


def follow_ground(cons, grounded, driven):
    """(fest, mitgeführt): mitgeführt ist alles, was über Constraints an den
    bewegten Teilen hängt, ohne durch feste oder bewegte Teile zu laufen;
    alles andere bleibt, wo es ist."""
    adj = {}
    for k in cons:
        adj.setdefault(k["a"], set()).add(k["b"])
        adj.setdefault(k["b"], set()).add(k["a"])
    seen, follow, todo = set(driven), set(), list(driven)
    while todo:
        for n in adj.get(todo.pop(), ()):
            if n not in seen and n not in grounded:
                seen.add(n)
                follow.add(n)
                todo.append(n)
    return set(adj) - follow, follow


def _live(cons, gs):
    """Constraints, an denen noch ein bewegliches Teil hängt."""
    return [k for k in cons if not (k["a"] in gs and k["b"] in gs)]


def diagnose(cons, g):
    """Textzeilen: welche Gruppen beweglicher Teile sich widersprechen,
    welche Constraints am schlechtesten passen und welche einzeln
    weggelassen den Widerspruch lösen würden."""
    lv = _live(cons, g)
    names = {}
    for k in cons:
        names[k["a"]] = k.get("aname", k["a"])
        names[k["b"]] = k.get("bname", k["b"])
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for k in lv:
        free = [b for b in (k["a"], k["b"]) if b not in g]
        for b in free[1:]:
            parent[find(b)] = find(free[0])
        find(free[0])
    groups = {}
    for k in lv:
        free = [b for b in (k["a"], k["b"]) if b not in g]
        groups.setdefault(find(free[0]), []).append(k)
    out, bad = [], 0
    for gk, grp in groups.items():
        trace = {}
        status, _dof, _m = solve_constraints(grp, g, trace=trace)
        if status != "conflict":
            continue
        bad += 1
        free = sorted({names[b] for k in grp for b in (k["a"], k["b"])
                       if b not in g})
        out.append(f"Widerspruch bei: {', '.join(free)} "
                   f"({len(grp)} Constraint(s))")
        res = []
        for k in grp:
            r = _residuals(trace["x"], [k], trace["index"], trace["pivots"])
            res.append((float(np.linalg.norm(r)), k))
        res.sort(key=lambda e: -e[0])
        out.append("  Am schlechtesten erfüllt (Rest in mm bzw. Bogenmaß):")
        for val, k in res[:4]:
            out.append(f"    {val:.4g}  {k['label']}")
        fixers = []
        if len(grp) > 1:
            for k in grp:
                rest = [q for q in grp if q is not k]
                if solve_constraints(rest, g)[0] != "conflict":
                    fixers.append(k["label"])
        if fixers:
            out.append("  Ohne eines davon lösbar:")
            out.extend("    " + t for t in fixers)
        else:
            out.append("  Kein einzelner Constraint allein ist schuld.")
    head = (f"{len(groups)} Gruppe(n) beweglicher Teile, "
            f"{bad} mit Widerspruch.")
    return [head] + out


def body_dofs(cons, grounded):
    """Freiheitsgrade je Teil, wenn alle anderen Teile an ihrem Platz bleiben."""
    bodies = []
    for c in cons:
        for k in ("a", "b"):
            if c[k] not in grounded and c[k] not in bodies:
                bodies.append(c[k])
    if not bodies:
        return {}
    index = {b: i for i, b in enumerate(bodies)}
    acc = {b: [] for b in bodies}
    for c in cons:
        acc.get(c["a"], []).append(c["pa"])
        acc.get(c["b"], []).append(c["pb"])
    pivots = {b: np.mean(acc[b], axis=0) for b in bodies}
    x = np.zeros(6 * len(bodies))
    r = _residuals(x, cons, index, pivots)
    J = np.empty((len(r), len(x)))
    for j in range(len(x)):
        h = np.zeros(len(x)); h[j] = 1e-6
        J[:, j] = (_residuals(x + h, cons, index, pivots) - r) / 1e-6
    return {b: 6 - int(np.linalg.matrix_rank(J[:, 6 * i:6 * i + 6], tol=1e-5))
            for b, i in index.items()}


def _rot_between(a, b):
    a, b = _unit(a), _unit(b)
    v = np.cross(a, b); c = float(np.dot(a, b)); s = np.linalg.norm(v)
    if s < 1e-12:
        if c > 0:
            return np.eye(3)
        p = np.cross(a, [1, 0, 0])
        if np.linalg.norm(p) < 1e-6:
            p = np.cross(a, [0, 1, 0])
        p /= np.linalg.norm(p)
        return 2 * np.outer(p, p) - np.eye(3)
    k = v / s
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + s * K + (1 - c) * K @ K


def _matrix_rotvec(R):
    c = (np.trace(R) - 1) / 2
    th = float(np.arccos(np.clip(c, -1, 1)))
    if th < 1e-9:
        return np.zeros(3)
    if np.pi - th < 1e-6:
        B = (R + np.eye(3)) / 2
        k = np.sqrt(np.maximum(np.diag(B), 0))
        i = int(np.argmax(k))
        k[i] = max(k[i], 1e-12)
        for j in range(3):
            if j != i:
                k[j] = np.copysign(k[j], B[i, j])
        return _unit(k) * th
    k = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    return _unit(k) * th


def _initial_guess(cons, bodies, index, pivots, grounded):
    """Startwert: jedes freie Teil per Einzelconstraint grob ausrichten.
    Noetig, weil eine 180-Grad-Drehung vom Nullpunkt aus nicht gefunden wird.
    Arbeitet in beide Richtungen: ist A fest und B frei, wird B ausgerichtet,
    ist B fest und A frei, wird A ausgerichtet."""
    x = np.zeros(6 * len(bodies))
    done = set(grounded)

    def pose(body):
        i = index.get(body)
        if i is None:
            return np.eye(3), np.zeros(3), pivots.get(body, np.zeros(3))
        p = x[6 * i:6 * i + 6]
        return _rotvec_matrix(p[3:]), p[:3], pivots[body]

    def world(body, q):
        R_, t_, c_ = pose(body)
        return R_ @ (q - c_) + c_ + t_

    for _ in range(len(cons) + 1):
        moved = False
        for c in cons:
            if c["kind"] == "angle" or c["a"] not in index and c["b"] not in index:
                continue
            a, b = c["a"], c["b"]
            if c["kind"] in ("pp", "pl", "pc", "pf"):
                if a in done and b not in done and b in index:
                    mover, sgn = b, 1
                elif b in done and a not in done and a in index:
                    mover, sgn = a, -1
                else:
                    continue
                pa_w, pb_w = world(a, c["pa"]), world(b, c["pb"])
                Ra_ = pose(a)[0]
                da_w = Ra_ @ c["da"]
                kd = c["kind"]
                if kd == "pp":
                    t = sgn * (pa_w - pb_w)
                elif kd == "pf":
                    if sgn > 0:
                        t = (np.dot(pa_w - pb_w, da_w) + c["offset"]) * da_w
                    else:
                        t = (np.dot(pb_w - pa_w, da_w) - c["offset"]) * da_w
                elif kd == "pl":
                    w_ = sgn * (pa_w - pb_w)
                    perp = w_ - np.dot(w_, da_w) * da_w
                    val = c.get("value", 0.0)
                    if val > 1e-12 and np.linalg.norm(perp) > 1e-9:
                        perp = perp - _unit(perp) * val
                    t = perp
                else:
                    Rr, tr, cr = pose(a)
                    A = (c["aA"] - cr) @ Rr.T + cr + tr
                    B = (c["aB"] - cr) @ Rr.T + cr + tr
                    q = _closest_on_segments(pb_w, A, B)
                    t = sgn * (q - pb_w)
                k = index[mover]
                x[6 * k:6 * k + 3] = t
                done.add(mover)
                moved = True
                continue
            if a in done and b not in done and b in index:
                Ra, ta, ca = pose(a)
                pa = Ra @ (c["pa"] - ca) + ca + ta
                da = Ra @ c["da"]
                if c["kind"] == "plane":
                    target = da if c.get("dr", 0.0) > 0.5 else -da
                elif c["kind"] == "par" and abs(c.get("value", 0.0)) > 0.5:
                    target = da * np.sign(c["value"])
                elif c["kind"] != "par" and c.get("dr", 0.0):
                    target = da * np.sign(c["dr"])
                else:
                    target = da if np.dot(da, c["db"]) >= 0 else -da
                R = _rot_between(c["db"], target)
                cb = pivots[b]
                pb = R @ (c["pb"] - cb) + cb
                d = pa - pb
                if c["kind"] == "plane":
                    t = (np.dot(d, da) + c["offset"]) * da
                elif c["kind"] == "par":
                    t = np.zeros(3)
                elif c["kind"] == "axis_d":
                    perp = d - np.dot(d, da) * da
                    if np.linalg.norm(perp) < 1e-9:
                        perp = np.cross(da, [1, 0, 0])
                        if np.linalg.norm(perp) < 1e-6:
                            perp = np.cross(da, [0, 1, 0])
                    t = perp - _unit(perp) * c.get("value", 0.0)
                else:
                    t = d - np.dot(d, da) * da
                k, mover = index[b], b
            elif b in done and a not in done and a in index:
                Rb, tb, cb = pose(b)
                pb = Rb @ (c["pb"] - cb) + cb + tb
                db = Rb @ c["db"]
                if c["kind"] == "plane":
                    target = db if c.get("dr", 0.0) > 0.5 else -db
                elif c["kind"] == "par" and abs(c.get("value", 0.0)) > 0.5:
                    target = db * np.sign(c["value"])
                elif c["kind"] != "par" and c.get("dr", 0.0):
                    target = db * np.sign(c["dr"])
                else:
                    target = db if np.dot(c["da"], db) >= 0 else -db
                R = _rot_between(c["da"], target)
                ca = pivots[a]
                pa = R @ (c["pa"] - ca) + ca
                d = pb - pa
                if c["kind"] == "plane":
                    t = (np.dot(d, target) - c["offset"]) * target
                elif c["kind"] == "par":
                    t = np.zeros(3)
                elif c["kind"] == "axis_d":
                    perp = d - np.dot(d, target) * target
                    if np.linalg.norm(perp) < 1e-9:
                        perp = np.cross(target, [1, 0, 0])
                        if np.linalg.norm(perp) < 1e-6:
                            perp = np.cross(target, [0, 1, 0])
                    t = perp - _unit(perp) * c.get("value", 0.0)
                else:
                    t = d - np.dot(d, target) * target
                k, mover = index[a], a
            else:
                continue
            x[6 * k:6 * k + 3] = t
            x[6 * k + 3:6 * k + 6] = _matrix_rotvec(R)
            done.add(mover)
            moved = True
        if not moved:
            break
    return x


# --------------------------------------------------------------- Plugin
# ------------------------------------------------------------ Grenzen
LIM = "asm.lim:"
OFF = "asm.off"
_TWO_PI = 2.0 * math.pi
LIM_EPS_ROT = 2e-4          # rad
LIM_EPS_LIN = 2e-3          # mm


def _wrap(x):
    """Winkel in (-pi, pi]."""
    return x - _TWO_PI * math.ceil((x - math.pi) / _TWO_PI)


def _link_anchors(st, link):
    out = []
    for q in st["all"]:
        if q["a"] == link:
            out.append(np.asarray(q["pa"], float))
        if q["b"] == link:
            out.append(np.asarray(q["pb"], float))
    return out


def _joint_frame(st, j):
    """Achse und Punkt des Gelenks in der aktuellen Lage (mit Glied a)."""
    ax = np.asarray(j["axis"], float)
    pt = np.asarray(j["point"] if j["point"] is not None else j["ref"],
                    float)
    m = st["mats"].get(j["a"])
    if m is not None:
        ax = m[:3, :3] @ ax
        pt = m[:3, :3] @ pt + m[:3, 3]
    return _unit(ax), pt


def _measure_anchor(anchors, ax, pt):
    """Der am weitesten von der Achse entfernte Anker (Radius, Punkt)."""
    best = None
    for p in anchors:
        w = p - pt
        w = w - float(np.dot(w, ax)) * ax
        r = float(np.linalg.norm(w))
        if best is None or r > best[0] + 1e-9:
            best = (r, p)
    return best


def joint_state(st, j):
    """Koordinate q des Gelenks samt Achse und Messpunkten, oder None.
    Drehgelenk: Winkel b gegen a in rad (-pi, pi]; Schiebegelenk: Hub in
    mm. fp = Maße, von denen der Nullpunkt abhängt."""
    if j.get("axis") is None or j["type"] not in (
            "Drehgelenk", "Schiebegelenk"):
        return None
    ax, pt = _joint_frame(st, j)
    A, B = _link_anchors(st, j["a"]), _link_anchors(st, j["b"])
    if not A or not B:
        return None
    ma, mb = _measure_anchor(A, ax, pt), _measure_anchor(B, ax, pt)
    if j["type"] == "Schiebegelenk":
        q = float(np.dot(mb[1] - ma[1], ax))
    else:
        thr = 2e-3 * max(ma[0], mb[0])
        if ma[0] <= thr or mb[0] <= thr or max(ma[0], mb[0]) < 1e-6:
            return None

        def perp(p):
            w = p - pt
            return _unit(w - float(np.dot(w, ax)) * ax)
        ua, ub = perp(ma[1]), perp(mb[1])
        q = math.atan2(float(np.dot(ax, np.cross(ua, ub))),
                       float(np.dot(ua, ub)))
    return {"q": q, "ax": ax, "pt": pt, "pa": ma[1], "pb": mb[1],
            "fp": [round(ma[0], 2), round(mb[0], 2)]}


def joint_coord(st, j):
    s_ = joint_state(st, j)
    return None if s_ is None else (s_["q"], s_["fp"])


def lim_inside(lim, q, tol=0.0):
    """Liegt q im erlaubten Bereich (beide Grenzen gesetzt)?"""
    lo, hi = lim.get("lo"), lim.get("hi")
    if lim["t"] == "lin":
        return ((lo is None or q >= lo - tol)
                and (hi is None or q <= hi + tol))
    if lo is not None and hi is not None:
        return (q - lo) % _TWO_PI <= (hi - lo) % _TWO_PI + tol
    return True


def lim_key(ua, ub):
    """Schluessel aus den UID-Listen; kleinere Liste = Glied A."""
    ua, ub = sorted(ua), sorted(ub)
    swap = (len(ub), ub) < (len(ua), ua)
    if swap:
        ua, ub = ub, ua
    import hashlib
    h = hashlib.sha1(json.dumps([ua, ub]).encode()).hexdigest()[:10]
    return LIM + h, ua, ub, swap


def lim_to_joint(data, swap):
    """Gespeicherte Grenzen (kanonische Richtung) in Richtung des Gelenks."""
    lo, hi = data.get("lo"), data.get("hi")
    if swap:
        lo, hi = (None if hi is None else -hi), (None if lo is None else -lo)
    return lo, hi


def lim_fp_same(a, b, tol=0.05):
    return (len(a) == len(b)
            and all(abs(x - y) <= tol for x, y in zip(a, b)))


def read_limits(scene, ut):
    """Alle gespeicherten Grenzen: Schluessel -> (Objekt-ID, Daten)."""
    out = {}
    for o in scene.all():
        for k, v in (o.user_text or {}).items():
            if not k.lower().startswith(LIM) or not v:
                continue
            try:
                out[k] = (o.id, json.loads(v))
            except ValueError:
                out[k] = (o.id, None)
    return out


def write_limit(scene, ut, oid, key, data):
    """Grenze speichern; data None = aufheben."""
    o = scene.get(oid)
    if o is None:
        return False
    val = "" if data is None else json.dumps(data)
    scene.update(oid, user_text=ut.with_value(o.user_text, key, val))
    return True


def find_limit(inf, stored):
    """Gespeicherte Grenze zu einem Gelenk. Erst der Schluessel; sonst
    gilt sie auch, wenn beide Glieder inzwischen größer sind (Glieder
    verschmelzen in Totpunkten) und die gespeicherten Teile darin liegen.
    Rückgabe dict(key, oid, data, swap, exact) oder None."""
    if inf.get("t") is None:
        return None
    rec = stored.get(inf["key"])
    if rec is not None and rec[1] is not None and rec[1].get("t") == inf["t"]:
        return {"key": inf["key"], "oid": rec[0], "data": rec[1],
                "swap": inf["swap"], "exact": True}
    la, lb = set(inf["ula"]), set(inf["ulb"])
    for k, (oid, d) in stored.items():
        if d is None or d.get("t") != inf["t"]:
            continue
        sa, sb = set(d.get("a", [])), set(d.get("b", []))
        if not (sa or sb):
            continue
        if sa <= la and sb <= lb:
            return {"key": k, "oid": oid, "data": d, "swap": False,
                    "exact": False}
        if sa <= lb and sb <= la:
            return {"key": k, "oid": oid, "data": d, "swap": True,
                    "exact": False}
    return None


def lim_status(inf, stored):
    """'neu', 'gueltig' oder 'veraltet' für ein Gelenk gegen den Speicher."""
    f = find_limit(inf, stored)
    if f is None:
        return "neu"
    if f["exact"] and not lim_fp_same(f["data"].get("fp", []), inf["fp"]):
        return "veraltet"
    return "gueltig"


def valid_limits(inf, stored):
    """(lo, hi, aus) der gültigen gespeicherten Grenzen, Richtung Gelenk."""
    f = find_limit(inf, stored)
    if f is None or lim_status(inf, stored) != "gueltig":
        return None, None, False
    lo, hi = lim_to_joint(f["data"], f["swap"])
    return lo, hi, bool(f["data"].get("off"))


def lim_text(lo, hi, rot, off=False):
    f = (lambda v: f"{math.degrees(v):.1f}°") if rot else (
        lambda v: f"{v:.1f} mm")
    if lo is None and hi is None:
        return "keine Grenzen"
    t = (f"Min {f(lo)}" if lo is not None else "Min frei") + ", " + (
        f"Max {f(hi)}" if hi is not None else "Max frei")
    if lo is None or hi is None:
        t = ("ein Anschlag gesetzt: " + (f(lo) if lo is not None else f(hi))
             + " (wirkt erst, wenn auch der andere gesetzt ist)")
    return t + (" [AUS]" if off else "")


def level_infos(lkey, lev, res, st, uid_of):
    """Gelenke einer Ebene mit Schluessel, Wert und Fingerabdruck."""
    names = {}
    for q in lev["cons"]:
        names[q["a"]] = q["aname"]
        names[q["b"]] = q["bname"]
    uids = []
    for lk in res["links"]:
        ids = [oid for b in lk["bodies"]
               for oid in lev["units"].get(b, [b])]
        uids.append((ids, sorted({uid_of[i] for i in ids if uid_of.get(i)})))

    def lab(i):
        nm = [names.get(b, b) for b in res["links"][i]["bodies"]]
        return f"Glied {i + 1} ({nm[0]})" if nm else f"Glied {i + 1}"
    out = []
    for j in res["joints"]:
        info = {"level": lkey, "res": res, "st": st, "j": j,
                "ids_a": set(uids[j["a"]][0]), "ids_b": set(uids[j["b"]][0]),
                "ula": uids[j["a"]][1], "ulb": uids[j["b"]][1],
                "label": f"{lab(j['a'])} - {lab(j['b'])}",
                "t": None, "coord": None}
        cs = joint_state(st, j)
        if cs is not None and (info["ula"] or info["ulb"]):
            key, ca, cb, swap = lim_key(info["ula"], info["ulb"])
            fp = cs["fp"][::-1] if swap else cs["fp"]
            info.update(t="rot" if j["type"] == "Drehgelenk" else "lin",
                        coord=cs["q"], key=key, ua=ca, ub=cb, swap=swap,
                        fp=fp, oid=_pick_oid(uids, j, info["ula"], ca))
        out.append(info)
    return out


def collect_limit_infos(levels, uid_of, ground_fn):
    """Alle begrenzbaren Gelenke aller Ebenen."""
    out = []
    for lkey in sorted(levels, key=lambda k: -len(levels[k]["cons"])):
        lev = levels[lkey]
        lc = lev["cons"]
        mdl = build_drive_model(lc, ground_fn(lc, lev["ground"]))
        if mdl is None:
            continue
        res, st, _drv = mdl
        out.extend(level_infos(lkey, lev, res, st, uid_of))
    return out


def limit_entries(infos, stored):
    """Wirksame Grenzen (gültig, eingeschaltet) in Richtung des Gelenks."""
    out = []
    for inf in infos:
        f = find_limit(inf, stored)
        if f is None or lim_status(inf, stored) != "gueltig":
            continue
        if f["data"].get("off"):
            continue
        lo, hi = lim_to_joint(f["data"], f["swap"])
        if lo is None or hi is None:
            continue
        out.append({"j": inf["j"], "t": inf["t"], "lo": lo, "hi": hi,
                    "label": inf["label"]})
    return out


def limit_u(L, q):
    """Lage von q im erlaubten Bereich: (u, untere, obere Schranke);
    erlaubt ist untere <= u <= obere."""
    if L["t"] == "lin":
        return (q, -math.inf if L["lo"] is None else L["lo"],
                math.inf if L["hi"] is None else L["hi"])
    w = (L["hi"] - L["lo"]) % _TWO_PI
    s = (q - L["lo"]) % _TWO_PI
    if s > w and (_TWO_PI - s) < (s - w):
        s -= _TWO_PI
    return s, 0.0, w


def _viol(u, lb, ub):
    return max(lb - u, 0.0, u - ub)


def limit_eval(st, L, index, pivots, n):
    """(u, lb, ub, g): Lage im Bereich und Ableitung nach dem Zustand x."""
    s_ = joint_state(st, L["j"])
    if s_ is None:
        return None
    u, lb, ub = limit_u(L, s_["q"])
    ax, j = s_["ax"], L["j"]
    ia, ib = index.get(j["a"]), index.get(j["b"])
    g = np.zeros(n)
    if L["t"] == "rot":
        if ia is not None:
            g[6 * ia + 3:6 * ia + 6] -= ax
        if ib is not None:
            g[6 * ib + 3:6 * ib + 6] += ax
    else:
        d = s_["pb"] - s_["pa"]
        if ib is not None:
            g[6 * ib:6 * ib + 3] += ax
            g[6 * ib + 3:6 * ib + 6] += np.cross(
                s_["pb"] - pivots[j["b"]], ax)
        if ia is not None:
            g[6 * ia:6 * ia + 3] -= ax
            g[6 * ia + 3:6 * ia + 6] += (
                -np.cross(s_["pa"] - pivots[j["a"]], ax)
                + np.cross(ax, d))
    return u, lb, ub, g


def limits_after(st, limits, mats):
    """Lage im Bereich (u, lb, ub) nach den Schritt-Matrizen mats."""
    trial = [dict(q) for q in st["all"]]
    recenter(trial, mats)
    tm = dict(st["mats"])
    for lk, m in mats.items():
        tm[lk] = m @ st["mats"].get(lk, np.eye(4))
    tmp = {"all": trial, "mats": tm}
    out = []
    for L in limits:
        s_ = joint_state(tmp, L["j"])
        out.append(None if s_ is None else limit_u(L, s_["q"]))
    return out


def limits_ok(st, limits, mats, before):
    """Verletzt der Schritt eine Grenze? Erlaubt ist, was nicht über die
    Verletzung am Anfang (L['allow'], sinkt mit jedem Schritt nach innen)
    plus Toleranz hinausgeht. Rückgabe (ok, Name des Gelenks)."""
    if not limits:
        return True, None
    after = limits_after(st, limits, mats)
    for L, b0, a1 in zip(limits, before, after):
        if b0 is None or a1 is None:
            continue
        eps = LIM_EPS_ROT if L["t"] == "rot" else LIM_EPS_LIN
        allow = L.setdefault("allow", _viol(*b0))
        if _viol(*a1) > allow + eps:
            return False, L["label"]
    return True, None


def limits_ratchet(st, limits):
    """Nach einem angenommenen Schritt: erlaubte Verletzung nur noch
    nach unten anpassen (wer innen ist, kommt nicht mehr hinaus)."""
    for L in limits:
        s_ = joint_state(st, L["j"])
        if s_ is None:
            continue
        v = _viol(*limit_u(L, s_["q"]))
        L["allow"] = min(L.get("allow", v), v)


def limits_now(st, limits):
    out = []
    for L in limits:
        s_ = joint_state(st, L["j"])
        out.append(None if s_ is None else limit_u(L, s_["q"]))
    return out


def merge_end(t, lo, hi, side, q):
    """Neues Ende (side 'Min' oder 'Max') in die Grenzen einfügen.
    Die Reihenfolge ist egal: Hub = kleinerer Wert ist Min; Winkel =
    kürzerer Bogen von Min nach Max. Sind beide Grenzen schon gesetzt,
    ersetzt der neue Wert das nähere Ende. Rückgabe (lo, hi, Hinweis, ok)."""
    note = ""
    if lo is not None and hi is not None:
        if t == "lin":
            dlo, dhi = abs(q - lo), abs(q - hi)
        else:
            dlo, dhi = abs(_wrap(q - lo)), abs(_wrap(q - hi))
        side = "Min" if dlo <= dhi else "Max"
        note = (f"Beide Grenzen gesetzt: das nähere Ende ({side}) wird "
                f"ersetzt. ")
    if side == "Min":
        lo = q
    else:
        hi = q
    if lo is not None and hi is not None:
        if t == "lin":
            if abs(hi - lo) < 1e-3:
                return lo, hi, "Min und Max liegen auf derselben Stellung.", False
            if lo > hi:
                lo, hi = hi, lo
        else:
            arc = (hi - lo) % _TWO_PI
            if arc < 1e-4 or arc > _TWO_PI - 1e-4:
                return lo, hi, "Min und Max liegen auf derselben Stellung.", False
            if arc > math.pi:
                lo, hi = hi, lo
                arc = _TWO_PI - arc
                note += (f"Bereich {math.degrees(arc):.1f}° (der kürzere "
                         f"Bogen zwischen beiden Stellungen).")
    return lo, hi, note, True


def infos_for_selection(infos, ids):
    """Begrenzbare Gelenke des Glieds, das die gewählten Teile enthält."""
    ids = set(ids)
    for inf in infos:
        for side in ("a", "b"):
            if ids and ids <= inf["ids_" + side]:
                lvl, link = inf["level"], inf["j"][side]
                cands = [i for i in infos
                         if i["level"] == lvl and i["t"] is not None
                         and link in (i["j"]["a"], i["j"]["b"])]
                return link, cands
    return None, []


def store_limit(scene, ut, hold_fn, stored, inf, lo, hi, off=None):
    """Grenzen (Richtung des Gelenks) am Gelenk speichern; beide None =
    aufheben. off True/False schaltet die Grenzen ab/an, None lässt es.
    False, wenn kein Teil zum Speichern da ist."""
    if inf["oid"] is None:
        return False
    old = find_limit(inf, stored)
    if off is None:
        off = bool(old and old["data"].get("off"))
    lo_c, hi_c = lim_to_joint({"lo": lo, "hi": hi}, inf["swap"])
    d = {"t": inf["t"], "a": inf["ua"], "b": inf["ub"], "fp": inf["fp"]}
    if lo_c is not None:
        d["lo"] = lo_c
    if hi_c is not None:
        d["hi"] = hi_c
    if off:
        d["off"] = 1
    with hold_fn(scene):
        if old is not None and old["key"] != inf["key"]:
            write_limit(scene, ut, old["oid"], old["key"], None)
        for k, (oid, _d) in list(stored.items()):
            if k == inf["key"] and oid != inf["oid"]:
                write_limit(scene, ut, oid, k, None)
        write_limit(scene, ut, inf["oid"], inf["key"],
                    d if ("lo" in d or "hi" in d) else None)
    return True


def _pick_oid(uids, j, ua, ca):
    ids = uids[j["a"]][0] if ua == ca else uids[j["b"]][0]
    other = uids[j["b"]][0] if ua == ca else uids[j["a"]][0]
    return (ids or other or [None])[0]


def _damped_ls(A, e, rel=0.05):
    U, S, Vt = np.linalg.svd(A, full_matrices=False)
    lam = rel * max(float(S.max()) if S.size else 0.0, 1e-9)
    return Vt.T @ ((S / (S ** 2 + lam ** 2)) * (U.T @ e))


def _constrained_ls(A, e, C, h):
    """min |A y - e| unter C y = h (Gleichungen, Rangmangel erlaubt)."""
    Uc, Sc, Vct = np.linalg.svd(C, full_matrices=True)
    r = int(np.sum(Sc > 1e-9 * max(float(Sc.max()), 1e-12))) if Sc.size else 0
    yp = (Vct[:r].T @ ((Uc[:, :r].T @ h) / Sc[:r])) if r else np.zeros(
        C.shape[1])
    Z = Vct[r:].T
    if Z.shape[1] == 0:
        return yp
    return yp + Z @ _damped_ls(A @ Z, e - A @ yp)


def track_offset(scene, ut, ids, m):
    """Merkt die Bewegung (Matrix m) je Teil für asmreset."""
    for oid in ids:
        o = scene.get(oid)
        if o is None:
            continue
        raw = ut.value_of(o.user_text, OFF)
        try:
            T = np.array(json.loads(raw), float).reshape(4, 4) if raw \
                else np.eye(4)
        except ValueError:
            T = np.eye(4)
        T = m @ T
        val = "" if np.allclose(T, np.eye(4), atol=1e-9) else json.dumps(
            [float(v) for v in T.reshape(-1)])
        scene.update(oid, user_text=ut.with_value(o.user_text, OFF, val))


__all__ = ['DUP_FIELDS', 'DUP_OFFSET', 'FIT', 'GROUND', 'LIM', 'LIM_EPS_LIN', 'LIM_EPS_ROT', 'MAX_LEVEL', 'OFF', 'PREFIX', 'UID', '_ID3', '_TWO_PI', '_Z3', '_apply_mats', '_closest_on_segments', '_col_scale', '_con_res', '_constrained_ls', '_cross', '_cross_mat', '_damped_ls', '_initial_guess', '_joint_frame', '_link_anchors', '_live', '_matrix_rotvec', '_measure_anchor', '_numeric_jacobian', '_pick_oid', '_residuals', '_rot_between', '_rotvec_matrix', '_structure', '_unit', '_viol', '_wrap', 'analyze_skeleton', 'anchors_of', 'body_dofs', 'build_drive_model', 'collect_limit_infos', 'continuation_step', 'diagnose', 'drive_move', 'find_limit', 'follow_ground', 'grip_position', 'ik_pull', 'infos_for_selection', 'joint_coord', 'joint_state', 'json', 'level_depth', 'level_infos', 'levelize', 'lim_fp_same', 'lim_inside', 'lim_key', 'lim_status', 'lim_text', 'lim_to_joint', 'limit_entries', 'limit_eval', 'limit_u', 'limits_after', 'limits_now', 'limits_ok', 'limits_ratchet', 'make_drive', 'math', 'merge_end', 'moved_parts', 'np', 'pick_drivers', 'place_matrix', 'prune_constraints', 'read_limits', 'recenter', 'solve_constraints', 'store_limit', 'time', 'track_offset', 'valid_limits', 'write_limit']
