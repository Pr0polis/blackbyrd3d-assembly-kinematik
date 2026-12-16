"""Blackbyrd3D-Plugin assembly: Teile verbauen (Constraints).

Ablegen in ~/.blackbyrd3d/plugins/ zusammen mit _asmmath.py, _asmcore.py
und kinematik.py (Skelett, Antriebe, Mitnahme, Grenzen).
Constraints liegen als user_text am bewegten Teil: Schluessel "asm.c:..."
(JSON), fixierte Teile tragen "asm.ground" = "1", jedes Teil "asm.uid".
Undo und Speichern gehen damit ueber die normale Szene.
Befehle: asmmate, asmjoin, asmangle, asmdiag, asmsolve, asmauto, asmlist,
asminfo, asmteach, asmfit, asmdup, asmground, asmclear, asmclean, asmwatch
"""
import json
import math
import os
import sys
import time

import numpy as np

_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:
    sys.path.insert(0, _here)

from _asmmath import *      # noqa: E402,F401,F403
from _asmcore import *      # noqa: E402,F401,F403
import _asmcore as _core    # noqa: E402


def blackbyrd3d_plugin(ctx):
    _core.set_scene(ctx.scene)

    def is_sphere(obj, fidx):
        try:
            from OCP.BRepAdaptor import BRepAdaptor_Surface
            from OCP.GeomAbs import GeomAbs_SurfaceType as T
            face = geo().faces_of(obj.shape)[fidx]
            return BRepAdaptor_Surface(face).GetType() == T.GeomAbs_Sphere
        except Exception:                       # noqa: BLE001
            return False

    def point_desc_from_edge(obj, eidx, click):
        """Kreis/Bogen: Mittelpunkt. Sonst Ende oder Mitte, je nachdem,
        was dem Klick am nächsten liegt."""
        g = geo()
        edge = g.edges_of(obj.shape)[eidx]
        if edge_kind(edge) == "circle":
            return f"c{eidx}"
        p0, p1 = g.curve_endpoints(edge)
        mid = np.array(g.sample_curve(edge, 21)[10], float)
        if click is None:
            return f"m{eidx}"
        ck = np.array(click, float)
        cands = [(np.array(p0, float), True), (np.array(p1, float), True),
                 (mid, False)]
        pt, is_end = min(cands, key=lambda e: np.linalg.norm(e[0] - ck))
        if is_end:
            cp = np.array(g.curve_points(obj.shape), float)
            dd = np.linalg.norm(cp - pt, axis=1)
            j = int(np.argmin(dd))
            if dd[j] < 1e-5:
                return f"p{j}"
        return f"m{eidx}"

    def pick_element(c, prompt, as_point, marked=()):
        """Eine Fläche, Kante, Kurve oder einen Punkt wählen. Kanten
        zählen als Punkt (as_point) oder als Linie/Kurve; das Stichwort
        Punkt bzw. Linie schaltet beim Wählen um."""
        g = geo()
        mode = "point" if as_point else "curve"
        while True:
            hint = ("Kante = Punkt, Stichwort Linie" if mode == "point"
                    else "Kante = Linie, Stichwort Punkt")
            res = yield from select(c, base.SelectReq(
                f"{prompt} ({hint})", max_count=1, want_face=True,
                want_edge=True, want_point=True, allow_preselected=False,
                gumball=False, marked=tuple(marked),
                extra_options=("Punkt", "Linie")))
            items = [res] if isinstance(res, str) else list(res)
            if items and isinstance(items[0], str):
                mode = "point" if items[0].lower().startswith("p") else "curve"
                continue
            if not items:
                raise ValueError("Nichts gewählt")
            obj = items[0]
            break
        eidx = c.pick_edges.get(obj.id)
        fidx = c.pick_faces.get(obj.id)
        click = c.pick_points.get(obj.id)
        try:
            has_faces = bool(g.faces_of(obj.shape))
        except Exception:                       # noqa: BLE001
            has_faces = False
        marks = []
        if has_faces and eidx is not None:
            if mode == "point":
                desc = point_desc_from_edge(obj, int(eidx), click)
            else:
                desc = f"e{int(eidx)}"
            marks = [(obj.id, "edge", int(eidx))]
        elif has_faces and fidx is not None:
            desc = (f"s{int(fidx)}" if is_sphere(obj, int(fidx))
                    else f"f{int(fidx)}")
            marks = [(obj.id, "face", int(fidx))]
        elif has_faces:
            raise ValueError("Es wurde keine Fläche oder Kante getroffen")
        else:
            try:
                pts = curve_pts(obj)
            except KeyError:
                raise ValueError("Dieses Objekt hat keinen lesbaren Punkt")
            try:
                no_edges = not g.edges_of(obj.shape)
            except Exception:                   # noqa: BLE001
                no_edges = True
            if getattr(obj, "kind", "") == "point" or no_edges:
                desc = "p0"
            elif mode == "point":
                if click is None:
                    j = 0
                else:
                    ck = np.array(click, float)
                    j = int(np.argmin(np.linalg.norm(
                        np.array(pts, float) - ck, axis=1)))
                desc = f"p{j}"
            else:
                desc = "o"
        try:
            role = element_of(obj, desc)["role"]
        except (KeyError, IndexError, ValueError) as e_:
            raise ValueError(str(e_))
        return {"obj": obj, "desc": desc, "role": role, "mark": marks}

    def unmark(c):
        try:
            c.selection.set_subobjects([])
        except Exception:                       # noqa: BLE001
            pass

    def pick(c, prompt, marked=()):
        """Fläche wählen; bereits gewählte Flächen (marked) bleiben
        hervorgehoben, damit man sie beim nächsten Klick sieht."""
        objs = yield from select(c, base.SelectReq(
            prompt, want_face=True, max_count=1, allow_preselected=False,
            gumball=False, marked=tuple(marked)))
        obj = list(objs)[0]
        idx = c.pick_faces.get(obj.id)
        if idx is None:
            raise ValueError("Es wurde keine Fläche getroffen")
        fr = frame_of(obj, idx)
        if fr is None:
            raise ValueError("Fläche ist weder eben noch Zylinder/Kegel")
        return obj, idx, fr

    def drop_orphans(scene, items):
        """Constraints entfernen, deren Partner gelöscht wurde."""
        from blackbyrd3d.core import user_text as ut
        by_obj, n = {}, 0
        for oid, key in items:
            by_obj.setdefault(oid, []).append(key)
        with hold(scene):
            for oid, keys in by_obj.items():
                o = scene.get(oid)
                if o is None:
                    continue
                t = o.user_text
                for key in keys:
                    t = ut.with_value(t, key, "")
                    n += 1
                scene.update(oid, user_text=t)
        return n

    def normalize(scene):
        """Kopien erkennen (gleiche UID mehrfach): Kopie bekommt neue UID,
        behält den Fit, verliert Fixierung und Constraints; zeigen die
        Constraints auf ebenfalls mitkopierte Teile, werden sie umgehängt."""
        import uuid
        from blackbyrd3d.core import user_text as ut
        by = {}
        for o in scene.all():
            u = ut.value_of(o.user_text, UID)
            if u:
                by.setdefault(u, []).append(o)
        dups = {u: lst[1:] for u, lst in by.items() if len(lst) > 1}
        if not dups:
            return False
        news, remap = {}, {}
        for u, copies in dups.items():
            for o in copies:
                news[o.id] = uuid.uuid4().hex[:12]
            if len(copies) == 1:
                remap[u] = news[copies[0].id]
        with hold(scene):
            for copies in dups.values():
                for o in copies:
                    t = ut.with_value(o.user_text, UID, news[o.id])
                    for k, v in list((t or {}).items()):
                        kl = k.lower()
                        if kl == GROUND:
                            t = ut.with_value(t, k, "")
                        elif kl.startswith(PREFIX):
                            t = ut.with_value(t, k, "")
                            try:
                                d = json.loads(v)
                                new_a = remap.get(d["a"])
                                if new_a:
                                    p = k[len(PREFIX):].split(":")
                                    p[0] = new_a
                                    d["a"] = new_a
                                    t = ut.with_value(
                                        t, PREFIX + ":".join(p),
                                        json.dumps(d))
                            except Exception:   # noqa: BLE001
                                pass
                    scene.update(o.id, user_text=t)
        return True

    def mover_ground(cons, uid):
        """Alle Teile fest außer uid und dem, was an ihm hängt (Teile, für
        die uid die Fläche A liefert, z. B. eine Mutter auf der Schraube)."""
        moving, todo = {uid}, [uid]
        while todo:
            x = todo.pop()
            for k in cons:
                if k["a"] == x and k["b"] not in moving:
                    moving.add(k["b"])
                    todo.append(k["b"])
        bodies = {k["a"] for k in cons} | {k["b"] for k in cons}
        return bodies - moving

    def level_violated(lev):
        r = _residuals(np.zeros(0), lev["cons"], {}, {})
        return r.size > 0 and float(np.max(np.abs(r))) >= 1e-5

    def solve_one(lev, mover, oldlev):
        """Eine Ebene lösen. Rückgabe: (Status, Freiheitsgrade, Matrizen,
        Zahl der gerechneten Constraints)."""
        lc, gu = lev["cons"], lev["ground"]
        mu = lev["unit_of"].get(mover) if mover else None
        if (mu is not None and mu not in gu
                and any(mu in (q["a"], q["b"]) for q in lc)):
            mg = mover_ground(lc, mu) | (set(gu) - {mu})
            lv = _live(lc, mg)
            if lv:
                st, dof, mats = solve_constraints(lv, mg)
                if st != "conflict" and any(
                        not np.allclose(m, np.eye(4), atol=1e-9)
                        for m in mats.values()):
                    return st, dof, mats, len(lv)
        if oldlev:
            moved = moved_parts(oldlev, anchors_of(lc), gu)
            if moved:
                gs, follow = follow_ground(lc, gu, moved)
                if follow or any(u.startswith("g:") for u in moved):
                    lv = _live(lc, gs)
                    if not lv:
                        return "fixed", 0, {}, 0
                    st, dof, mats = solve_constraints(lv, gs)
                    if st != "conflict":
                        return st, dof, mats, len(lv)
        g = effective_ground(lc, gu)
        lv = _live(lc, g)
        if not lv:
            return "fixed", 0, {}, 0
        st, dof, mats = solve_constraints(lv, g)
        return st, dof, (mats if st != "conflict" else {}), len(lv)

    def run_solve(c, quiet=False, mover=None, auto=False, oldmap=None):
        """Ebenenweise lösen, die tiefste Ebene zuerst: innerhalb eines
        Blocks rechnet nur seine Ebene, darüber ist er ein starrer Körper."""
        normalize(c.scene)
        sc_ = c.scene
        sep = level_sep()
        done, conflicts = set(), []
        total_n = total_dof = 0
        applied = False
        skipped = 0
        first = True
        for _ in range(2 * (MAX_LEVEL + 1)):
            cons, grounded, errors = load(sc_)
            if first and orphans and not auto:
                n_or = drop_orphans(sc_, list(orphans))
                if not quiet:
                    c.echo(f"{n_or} verwaiste Constraint(s) entfernt "
                           f"(Partner gelöscht).")
                cons, grounded, errors = load(sc_)
            if first and not quiet:
                for e in errors:
                    c.echo("Übersprungen: " + e)
            if not cons:
                if first and not quiet:
                    c.echo("Keine Constraints vorhanden.")
                return False
            first = False
            levels, skipped = build_levels(sc_, cons, grounded)
            pick = None
            for k in sorted(levels, key=lambda k_: -level_depth(k_, sep)):
                if k in done:
                    continue
                lev = levels[k]
                if mover is not None and not any(
                        mover in (q["oa"], q["ob"]) for q in lev["cons"]):
                    done.add(k)
                    continue
                if auto and not level_violated(lev):
                    done.add(k)
                    continue
                pick = k
                break
            if pick is None:
                break
            done.add(pick)
            lev = levels[pick]
            st, dof, mats, n = solve_one(
                lev, mover, (oldmap or {}).get(pick) if auto else None)
            if st == "conflict":
                conflicts.append(level_label(pick) if pick else
                                 "oberste Ebene")
                continue
            total_n += n
            total_dof += dof
            moved_any = [(u, m) for u, m in mats.items()
                         if not np.allclose(m, np.eye(4), atol=1e-9)]
            if moved_any:
                with hold(sc_):
                    for u, m in moved_any:
                        move_ids(sc_, lev["units"][u], m)
                applied = True
                oldmap = {}
        state["snap"] = current_snap(sc_)
        if conflicts:
            rev = getattr(sc_, "model_revision", 0)
            if not quiet or state["warn_rev"] != rev:
                c.echo("Constraints widersprechen sich oder sind "
                       "überbestimmt in: " + ", ".join(conflicts)
                       + "; dort nichts verändert (asmdiag zeigt, welche).")
                state["warn_rev"] = rev
            return applied
        if not quiet:
            if not total_n and not applied:
                c.echo("Alle betroffenen Teile sind fest; "
                       "nichts zu bewegen.")
                return False
            txt = (f"{total_dof} Freiheitsgrad(e) offen" if total_dof
                   else "voll bestimmt")
            extra = (f" ({skipped} Constraint(s) tiefer als {MAX_LEVEL} "
                     f"Ebenen nicht gerechnet)" if skipped else "")
            c.echo(f"Gelöst: {total_n} Constraint(s), {txt}.{extra}")
        return True

    def store(c, a, ia, b, ib, tag, typ, value=0.0, offset=0.0, dr=0.0):
        """Constraint am Teil B speichern; gleiches Paar+Tag ersetzt das alte."""
        import uuid
        from blackbyrd3d.core import user_text as ut

        def ensure_uid(obj):
            cur = c.scene.get(obj.id)
            u = ut.value_of(cur.user_text, UID)
            if not u:
                u = uuid.uuid4().hex[:12]
                c.scene.update(obj.id, user_text=ut.with_value(
                    cur.user_text, UID, u))
            return u

        with hold(c.scene):
            ua = ensure_uid(a)
            ensure_uid(b)
            cur = c.scene.get(b.id)
            key = f"{PREFIX}{ua}:{ia}:{ib}:{tag}"
            data = {"t": typ, "a": ua, "fa": ia, "fb": ib,
                    "v": value, "o": offset}
            if dr:
                data["dr"] = dr
            val = json.dumps(data)
            c.scene.update(b.id, user_text=ut.with_value(cur.user_text,
                                                         key, val))

    def current(fa, fb, what):
        (ka, pa, da), (kb, pb, db) = fa, fb
        da, db = _unit(da), _unit(db)
        if what == "angle":
            return float(np.degrees(np.arctan2(
                np.linalg.norm(np.cross(da, db)), np.dot(da, db))))
        w = pb - pa
        if ka == "plane":
            return float(np.dot(w, da))
        return float(np.linalg.norm(w - np.dot(w, da) * da))

    def ask_value(c, prompt, default):
        txt = yield base.TextReq(f"{prompt} (Enter = {default:.3f})",
                                 default=f"{default:.3f}")
        try:
            return float(str(txt).replace(",", ".").strip())
        except ValueError:
            raise ValueError("Keine Zahl eingegeben")

    def two_faces(c):
        a, ia, fa = yield from pick(c, "Fläche am festen Teil A")
        b, ib, fb = yield from pick(c, "Fläche am zu bewegenden Teil B",
                                    marked=[(a.id, "face", ia)])
        if a.id == b.id:
            unmark(c)
            raise ValueError("Teil A und B sind dasselbe Objekt.")
        try:
            c.selection.set_subobjects(
                [(a.id, "face", ia), (b.id, "face", ib)])
        except Exception:                       # noqa: BLE001
            pass
        return a, ia, fa, b, ib, fb

    def ask_gap(c, flat):
        """Abstand abfragen: Zahl (Ebene: auch negativ), Enter = nur
        parallel. Bei Achsen: 0 = koaxial, Zahl = Achsabstand."""
        txt = yield base.TextReq(
            "Abstand in mm (Zahl, auch negativ; Enter = nur parallel)"
            if flat else
            "Achsabstand in mm (0 = koaxial; Enter = nur parallel)",
            default="")
        t_ = str(txt or "").replace(",", ".").strip()
        if not t_:
            return None
        try:
            v = float(t_)
        except ValueError:
            raise ValueError("Keine Zahl eingegeben")
        if not flat and v < 0:
            raise ValueError("Der Achsabstand kann nicht negativ sein.")
        return v

    def moving_ids(scene, a, b):
        """Objekte, die mitwandern: die Untergruppe von B auf der Ebene,
        auf der A und B sich trennen, sonst B allein."""
        from blackbyrd3d.core.scene import GROUP_SEP, group_chain
        ca, cb = group_chain(a.group_id), group_chain(b.group_id)
        n = 0
        for x_, y_ in zip(ca, cb):
            if x_ != y_:
                break
            n += 1
        if len(cb) > n:
            key = GROUP_SEP.join(cb[:n + 1])
            return [o.id for o in scene.all() if o.group_id and (
                o.group_id == key or o.group_id.startswith(key + GROUP_SEP))]
        return [b.id]

    @ctx.command("asmmate")
    def cmd_asmmate(c):
        """Fläche B zu Fläche A: Abstand eingeben (auch negativ), Enter =
        nur parallel; Achsen: 0 = koaxial. Danach Vorschau mit Flip,
        Offset (Abstand ändern) und Done (Enter)."""
        cur = [np.eye(4)]
        ids = []
        done = False
        try:
            try:
                a, ia, fa, b, ib, fb = yield from two_faces(c)
                if fa[0] != fb[0]:
                    raise ValueError(
                        "Ebene mit Ebene oder Achse mit Achse wählen.")
                flat = fa[0] == "plane"
                value = yield from ask_gap(c, flat)
            except ValueError as e:
                c.echo(str(e))
                return
            ids = moving_ids(c.scene, c.scene.get(a.id), c.scene.get(b.id))
            flip = False

            def show():
                m = place_matrix(fa, fb, flip, value)
                delta = m @ np.linalg.inv(cur[0])
                if not np.allclose(delta, np.eye(4), atol=1e-12):
                    with hold(c.scene):
                        move_ids(c.scene, ids, delta)
                cur[0] = m

            show()
            while True:
                if value is None:
                    what = "Parallel"
                elif flat:
                    what = f"Abstand {value:g} mm"
                else:
                    what = ("Koaxial" if value < 1e-12
                            else f"Achsabstand {value:g} mm")
                if flip:
                    what += ", gedreht"
                choice = yield base.OptionReq(
                    f"{what}, Enter = übernehmen",
                    options=["Flip", "Offset", "Done"], default="Done")
                if choice == "Done":
                    done = True
                    break
                if choice == "Flip":
                    flip = not flip
                elif choice == "Offset":
                    try:
                        value = yield from ask_gap(c, flat)
                    except ValueError as e:
                        c.echo(str(e))
                show()
        finally:
            if not np.allclose(cur[0], np.eye(4), atol=1e-12):
                with hold(c.scene):
                    move_ids(c.scene, ids, np.linalg.inv(cur[0]))
            unmark(c)
        if not done:
            return
        nb_, na_ = _unit(fb[2]), _unit(fa[2])
        dr = 0.0
        if flat:
            dr = 1.0 if flip else 0.0
        elif flip:
            dr = 1.0 if (float(np.dot(nb_, na_)) >= 0) != flip else -1.0
        if value is None:
            sign = (1.0 if flip else -1.0) if flat else dr
            store(c, a, ia, b, ib, "pos", "par", sign)
        elif flat or value < 1e-12:
            store(c, a, ia, b, ib, "pos", "mate",
                  offset=value if flat else 0.0, dr=dr)
        else:
            store(c, a, ia, b, ib, "pos", "dist", value, dr=dr)
        run_solve(c, mover=b.id)

    @ctx.command("asmjoin")
    def cmd_asmjoin(c):
        """Verbinden: einen Punkt am zu verbauenden Teil auf einen Punkt,
        eine Linie/Kurve oder eine Fläche des anderen Teils legen. Erst den
        Punkt am losen Teil wählen (Kante: Ende, Mitte oder Kreismitte),
        dann das Ziel; die Reihenfolge darf auch umgekehrt sein."""
        try:
            e1 = yield from pick_element(
                c, "Punkt am zu verbauenden Teil wählen", True)
            e2 = yield from pick_element(
                c, "Ziel wählen: Punkt, Kante/Kurve oder Fläche",
                e1["role"] != "point", marked=e1["mark"])
            if e1["role"] == "point":
                pe, ee = e1, e2
            elif e2["role"] == "point":
                pe, ee = e2, e1
            else:
                raise ValueError("Ein Element muss ein Punkt sein.")
            if pe["obj"].id == ee["obj"].id:
                raise ValueError("Beide Elemente liegen am selben Teil.")
            try:
                c.selection.set_subobjects(e1["mark"] + e2["mark"])
            except Exception:                   # noqa: BLE001
                pass
            dist = 0.0
            if ee["role"] in ("line", "plane"):
                dist = yield from ask_value(
                    c, "Abstand in mm", 0.0)
        except ValueError as e_:
            unmark(c)
            c.echo(str(e_))
            return
        unmark(c)
        store(c, ee["obj"], ee["desc"], pe["obj"], pe["desc"], "join",
              "join", offset=dist)
        run_solve(c, mover=pe["obj"].id)

    @ctx.command("asmdiag", mutates=False)
    def cmd_asmdiag(c):
        """Widersprüche suchen: zeigt, welche Constraints sich nicht
        gemeinsam erfüllen lassen."""
        cons, grounded, errors = load(c.scene)
        for e_ in errors:
            c.echo("Fehler: " + e_)
        orphan_note(c)
        if not cons:
            c.echo("Keine Constraints vorhanden.")
            yield from ()
            return
        levels, skipped = build_levels(c.scene, cons, grounded)
        sep = level_sep()
        for key in sorted(levels, key=lambda k: level_depth(k, sep)):
            lev = levels[key]
            lines = diagnose(lev["cons"],
                             effective_ground(lev["cons"], lev["ground"]))
            name = level_label(key) if key else "Oberste Ebene"
            c.echo(f"[{name}] " + lines[0])
            for line in lines[1:]:
                c.echo(line)
        if skipped:
            c.echo(f"{skipped} Constraint(s) tiefer als {MAX_LEVEL} "
                   f"Ebenen nicht gerechnet.")
        yield from ()

    @ctx.command("asmangle")
    def cmd_asmangle(c):
        """Winkel zwischen den Richtungen (Flächennormale bzw. Achse)."""
        try:
            a, ia, fa, b, ib, fb = yield from two_faces(c)
            v = yield from ask_value(c, "Winkel in Grad (0..180)",
                                     current(fa, fb, "angle"))
        except ValueError as e:
            unmark(c)
            c.echo(str(e)); return
        unmark(c)
        if not (0 <= v <= 180):
            c.echo("Winkel muss zwischen 0 und 180 Grad liegen."); return
        store(c, a, ia, b, ib, "ang", "angle", v)
        run_solve(c, mover=b.id)

    @ctx.command("asmwatch", mutates=False)
    def cmd_asmwatch(c):
        """Zählt die Änderungsmeldungen der Szene, zum Beispiel bei einer
        SpaceMouse-Bewegung. Einmal starten, bewegen, erneut aufrufen."""
        wt = state.get("watch")
        if wt is None:
            state["watch"] = {"n": 0, "first": None, "last": None}
            c.echo("Zählung gestartet: jetzt bewegen (z. B. mit der "
                   "SpaceMouse), danach asmwatch erneut.")
        else:
            state["watch"] = None
            if not wt["n"]:
                c.echo("Keine Änderungsmeldungen empfangen.")
            else:
                span = max((wt["last"] - wt["first"]), 1e-3)
                c.echo(f"{wt['n']} Meldung(en) in {span:.2f} s "
                       f"(etwa {wt['n'] / span:.0f} pro Sekunde).")
        yield from ()

    @ctx.command("asmclean")
    def cmd_asmclean(c):
        """Verwaiste Constraints entfernen (Partner wurde gelöscht)."""
        load(c.scene)
        if not orphans:
            c.echo("Keine verwaisten Constraints.")
        else:
            n = drop_orphans(c.scene, list(orphans))
            c.echo(f"{n} verwaiste Constraint(s) entfernt.")
        yield from ()

    @ctx.command("asmsolve")
    def cmd_asmsolve(c):
        """Alle gespeicherten Constraints neu lösen."""
        run_solve(c)
        yield from ()

    def fit_of(o):
        from blackbyrd3d.core import user_text as ut
        raw = ut.value_of(o.user_text, FIT)
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return None

    def fit_text(fit):
        names = {"axis": "Achse", "plane": "Ebene"}
        parts = []
        for s_ in fit:
            if s_.get("t") == "join":
                parts.append("Verbinden auf " + {
                    "point": "Punkt", "curve": "Linie/Kurve",
                    "plane": "Fläche"}.get(s_.get("k"), "?"))
                continue
            t = names.get(s_.get("k"), "?")
            if s_.get("t") == "par":
                t += " parallel"
            elif s_.get("t") == "angle":
                t += f" Winkel {s_.get('v', 0):g}"
            elif abs(s_.get("o", 0.0)) > 1e-12:
                t += f" Abstand {s_['o']:g}"
            parts.append(t)
        return " + ".join(parts)

    def level_summary(c):
        cons, grounded, _e = load(c.scene)
        levels, skipped = build_levels(c.scene, cons, grounded)
        if not levels:
            return
        sep = level_sep()
        c.echo("Ebenen (Unterbaugruppen sind starr):")
        for key in sorted(levels, key=lambda k: level_depth(k, sep)):
            lev = levels[key]
            lc = lev["cons"]
            dofs = body_dofs(lc, effective_ground(lc, lev["ground"]))
            bodies = {q["a"] for q in lc} | {q["b"] for q in lc}
            name = level_label(key) if key else "Oberste Ebene"
            c.echo(f"  {name} (Tiefe {level_depth(key, sep)}): "
                   f"{len(lc)} Constraint(s), {len(bodies)} Körper, "
                   f"{sum(dofs.values())} Freiheitsgrad(e) offen")
        if skipped:
            c.echo(f"  {skipped} Constraint(s) tiefer als {MAX_LEVEL} "
                   f"Ebenen werden nicht gerechnet.")

    def part_report(c, ids=None):
        cons, grounded, errors = load(c.scene)
        for e_ in errors:
            c.echo("Fehler: " + e_)
        orphan_note(c)
        dn = display_names(c.scene)
        g = effective_ground(cons, grounded)
        dofs = body_dofs(cons, g)
        mine, carries = {}, {}
        for k in cons:
            mine.setdefault(k["b"], []).append(k)
            carries[k["a"]] = carries.get(k["a"], 0) + 1
        shown = 0
        for o in c.scene.all():
            fit = fit_of(o)
            if o.id not in mine and o.id not in carries and not fit:
                continue
            if ids is not None and o.id not in ids:
                continue
            if o.id in g:
                st = "fest"
            elif o.id in mine:
                st = f"{dofs.get(o.id, 6)} Freiheitsgrad(e)"
            else:
                st = "nicht verbaut"
            extra = f", trägt {carries[o.id]}" if o.id in carries else ""
            c.echo(f"{dn.get(o.id, o.name)} [{o.id}]: {st}{extra}")
            for k in mine.get(o.id, []):
                kn = {"pp": "join", "pl": "join", "pc": "join",
                      "pf": "join"}.get(k["kind"], k["kind"])
                c.echo(f"    {kn}: {k['aname']} [{k['info']}]")
            if fit:
                c.echo(f"    Fit: {fit_text(fit)}")
            shown += 1
        if not shown:
            c.echo("Keine Constraints oder Fits.")

    @ctx.command("asmlist", mutates=False)
    def cmd_asmlist(c):
        """Alle Teile mit ihren Constraints, Fit und Freiheitsgraden."""
        part_report(c)
        level_summary(c)
        yield from ()

    @ctx.command("asminfo", mutates=False)
    def cmd_asminfo(c):
        """Constraints, Fit und Freiheitsgrade der gewählten Teile."""
        objs = yield from select(c, base.SelectReq("Teile wählen"))
        part_report(c, {o.id for o in objs})

    def strip_constraints(c, b):
        from blackbyrd3d.core import user_text as ut
        with hold(c.scene):
            cur = c.scene.get(b.id)
            t = cur.user_text
            for k in list((t or {}).keys()):
                if k.lower().startswith(PREFIX):
                    t = ut.with_value(t, k, "")
            c.scene.update(b.id, user_text=t)

    @ctx.command("asmteach")
    def cmd_asmteach(c):
        """Fit lernen: die Constraints eines verbauten Teils als Vorlage
        am Teil speichern (Kopien erben sie)."""
        from blackbyrd3d.core import user_text as ut
        objs = yield from select(c, base.SelectReq("Verbautes Teil wählen"))
        for o in objs:
            cur = c.scene.get(o.id)
            slots = []
            for k, v in (cur.user_text or {}).items():
                if not k.lower().startswith(PREFIX):
                    continue
                d = json.loads(v)
                if d.get("t") == "join":
                    ao = obj_by_uid(c, d["a"])
                    try:
                        point_of(cur, d["fb"])
                        role = element_of(ao, d["fa"])["role"]
                    except Exception:           # noqa: BLE001
                        continue
                    slot = {"t": "join", "j": "pt", "fb": d["fb"],
                            "k": "curve" if role == "line" else role,
                            "v": 0.0, "o": d.get("o", 0.0)}
                    if slot not in slots:
                        slots.append(slot)
                    continue
                fr = frame_of(cur, d["fb"])
                if fr is None:
                    continue
                v_ = d.get("v", 0.0)
                if d.get("t") == "par" and fr[0] != "plane":
                    v_ = 0.0
                slots.append({"t": d.get("t", "mate"), "fb": d["fb"],
                              "k": fr[0], "v": v_, "o": d.get("o", 0.0),
                              "dr": (d.get("dr", 0.0)
                                     if fr[0] == "plane" else 0.0)})
            # Constraints, bei denen dieses Teil Teil A ist, liegen am
            # Partner gespeichert; Ebene, Achse, Abstand und Winkel sind
            # in beiden Rollen gleich.
            uid = ut.value_of(cur.user_text, UID)
            if uid:
                for other in c.scene.all():
                    if other.id == o.id:
                        continue
                    for k, v in (other.user_text or {}).items():
                        if not k.lower().startswith(PREFIX):
                            continue
                        try:
                            d = json.loads(v)
                        except ValueError:
                            continue
                        if d.get("a") != uid:
                            continue
                        if d.get("t") == "join":
                            try:
                                element_of(cur, d["fa"])
                            except Exception:   # noqa: BLE001
                                continue
                            slot = {"t": "join", "j": "el", "fb": d["fa"],
                                    "k": "point", "v": 0.0,
                                    "o": d.get("o", 0.0)}
                            if slot not in slots:
                                slots.append(slot)
                            continue
                        fr = frame_of(cur, d["fa"])
                        if fr is None:
                            continue
                        slot = {"t": d.get("t", "mate"), "fb": d["fa"],
                                "k": fr[0], "v": d.get("v", 0.0),
                                "o": d.get("o", 0.0)}
                        if slot not in slots:
                            slots.append(slot)
            if not slots:
                c.echo(f"{o.name}: keine Constraints zum Lernen.")
                continue
            with hold(c.scene):
                c.scene.update(o.id, user_text=ut.with_value(
                    cur.user_text, FIT, json.dumps(slots)))
            c.echo(f"{o.name}: Fit gelernt ({fit_text(slots)}).")

    def obj_by_uid(c, uid):
        from blackbyrd3d.core import user_text as ut
        for o_ in c.scene.all():
            if ut.value_of(o_.user_text, UID) == uid:
                return o_
        return None

    def same_fit_geometry(o, b, fit):
        """Hat Teil b dieselbe Geometrie an den Fit-Flächen wie o?"""
        g = geo()
        joins = [s_ for s_ in fit if s_.get("t") == "join"]
        fit = [s_ for s_ in fit if s_.get("t") != "join"]
        try:
            if len(g.faces_of(o.shape)) != len(g.faces_of(b.shape)):
                return False
            for s_ in joins:
                for part in (o, b):
                    if s_.get("j") == "el":
                        element_of(part, s_["fb"])
                    else:
                        point_of(part, s_["fb"])
            fo = [frame_of(o, s_["fb"]) for s_ in fit]
            fb_ = [frame_of(b, s_["fb"]) for s_ in fit]
        except Exception:                       # noqa: BLE001
            return False
        if any(x is None for x in fo + fb_):
            return False
        if any(x[0] != y[0] for x, y in zip(fo, fb_)):
            return False
        for i in range(len(fit)):
            for j in range(i + 1, len(fit)):
                di = float(np.dot(_unit(fo[i][2]), _unit(fo[j][2])))
                dj = float(np.dot(_unit(fb_[i][2]), _unit(fb_[j][2])))
                if abs(di - dj) > 1e-3:
                    return False
                if abs(np.linalg.norm(fo[i][1] - fo[j][1])
                       - np.linalg.norm(fb_[i][1] - fb_[j][1])) > 1e-3:
                    return False
        return True

    def find_fit(c, b):
        """Fit des Teils; fehlt er (z. B. nach Einfügen), den eines
        geometrisch gleichen Teils übernehmen und am Teil speichern."""
        from blackbyrd3d.core import user_text as ut
        fit = fit_of(c.scene.get(b.id))
        if fit:
            return fit, None
        for o in c.scene.all():
            if o.id == b.id:
                continue
            other = fit_of(o)
            if other and same_fit_geometry(o, b, other):
                with hold(c.scene):
                    cur = c.scene.get(b.id)
                    c.scene.update(b.id, user_text=ut.with_value(
                        cur.user_text, FIT, json.dumps(other)))
                return other, o
        return None, None

    @ctx.command("asmfit")
    def cmd_asmfit(c):
        """Teil mit gelerntem Fit verbauen: Zielflächen wählen (Reihenfolge
        egal), z. B. Bohrungsachse und Auflagefläche."""
        objs = yield from select(c, base.SelectReq(
            "Zu verbauendes Teil wählen (z. B. die Schrauben-Kopie)",
            max_count=1, keep=True))
        b = list(objs)[0]
        fit, src = find_fit(c, b)
        if not fit:
            c.echo(f"{b.name}: kein Fit und kein gleiches Teil mit Fit "
                   "gefunden. Erst ein gleiches Teil mit asmmate verbauen "
                   "und mit asmteach lernen.")
            return
        if src is not None:
            c.echo(f"{b.name}: Fit von {src.name} [{src.id}] übernommen "
                   f"({fit_text(fit)}).")
        names = {"axis": "Achse", "plane": "Ebene"}
        joins = [s_ for s_ in fit if s_.get("t") == "join"]
        fit = [s_ for s_ in fit if s_.get("t") != "join"]
        todo = list(range(len(fit)))
        assign = []
        jassign = []
        marks = []
        try:
            for i in range(len(fit)):
                want = ", ".join(sorted({names.get(fit[j]["k"], "?")
                                         for j in todo}))
                t, idx, fr = yield from pick(
                    c, f"Zielfläche {i + 1} von {len(fit)} ({want})",
                    marked=marks)
                marks.append((t.id, "face", idx))
                if t.id == b.id:
                    raise ValueError("Zielfläche liegt am Teil selbst.")
                j = next((j for j in todo
                          if fit[j].get("t") in ("angle", "par")
                          or fit[j]["k"] == fr[0]), None)
                if j is None:
                    raise ValueError("Diese Flächenart wird vom Fit nicht "
                                     "gebraucht.")
                todo.remove(j)
                assign.append((j, t, idx))
            for s_ in joins:
                what = {"point": "Punkt", "curve": "Linie/Kurve",
                        "plane": "Fläche"}[s_["k"]]
                e2 = yield from pick_element(
                    c, f"Ziel für Verbinden ({what})",
                    s_["k"] == "point", marked=marks)
                if e2["obj"].id == b.id:
                    raise ValueError("Ziel liegt am Teil selbst.")
                role = "curve" if e2["role"] == "line" else e2["role"]
                if role != s_["k"]:
                    raise ValueError(f"Hier wird ein(e) {what} gebraucht.")
                marks.extend(e2["mark"])
                jassign.append((s_, e2))
        except ValueError as e_:
            unmark(c)
            c.echo(str(e_))
            return
        unmark(c)
        strip_constraints(c, b)
        for j, t, idx in assign:
            s_ = fit[j]
            typ = s_.get("t", "mate")
            store(c, t, idx, b, s_["fb"],
                  "ang" if typ == "angle" else "par" if typ == "par"
                  else "pos", typ, value=s_.get("v", 0.0),
                  offset=s_.get("o", 0.0), dr=s_.get("dr", 0.0))
        for s_, e2 in jassign:
            if s_.get("j") == "el":
                store(c, b, s_["fb"], e2["obj"], e2["desc"], "join", "join",
                      offset=s_.get("o", 0.0))
            else:
                store(c, e2["obj"], e2["desc"], b, s_["fb"], "join", "join",
                      offset=s_.get("o", 0.0))
        run_solve(c, mover=b.id)

    @ctx.command("asmdup")
    def cmd_asmdup(c):
        """Teil(e) mit gelerntem Fit duplizieren: Kopie seitlich versetzt,
        ohne Constraints und Fixierung. Danach mit asmfit verbauen."""
        from blackbyrd3d.core import user_text as ut
        objs = yield from select(c, base.SelectReq(
            "Teil(e) mit Fit zum Duplizieren wählen"))
        objs = list(objs)
        if not objs:
            return
        try:
            n = int(round((yield from ask_value(c, "Anzahl Kopien", 1.0))))
        except ValueError as e_:
            c.echo(str(e_))
            return
        n = max(1, min(n, 50))
        gm = geo()
        made = 0
        with hold(c.scene):
            for o in objs:
                src = c.scene.get(o.id)
                fit, _ = find_fit(c, src)
                if not fit:
                    c.echo(f"{o.name}: kein Fit, übersprungen "
                           "(erst asmteach).")
                    continue
                for k in range(1, n + 1):
                    m = np.eye(4)
                    m[0, 3] = DUP_OFFSET * k
                    new = c.scene.add(gm.apply_matrix(src.shape, m),
                                      name=src.name,
                                      layer_id=src.layer_id)
                    extra = {}
                    for f in DUP_FIELDS:
                        if hasattr(src, f) and getattr(src, f) != getattr(new, f, None):
                            extra[f] = getattr(src, f)
                    extra["user_text"] = ut.with_value(
                        getattr(new, "user_text", None) or {}, FIT,
                        json.dumps(fit))
                    c.scene.update(new.id, **extra)
                    made += 1
        c.echo(f"{made} Kopie(n) mit Fit erstellt "
               f"(Versatz {DUP_OFFSET:g} mm in X). Jetzt asmfit.")

    @ctx.command("asmground")
    def cmd_asmground(c):
        """Teile als fest markieren (Enter ohne Auswahl: nichts)."""
        from blackbyrd3d.core import user_text as ut
        objs = yield from select(c, base.SelectReq("Teile fixieren"))
        with hold(c.scene):
            for o in objs:
                c.scene.update(o.id, user_text=ut.with_value(
                    o.user_text, GROUND, "1"))
        c.echo(f"{len(objs)} Teil(e) fixiert.")

    @ctx.command("asmclear")
    def cmd_asmclear(c):
        """Alle Constraints und Fixierungen der gewählten Teile entfernen."""
        from blackbyrd3d.core import user_text as ut
        objs = yield from select(c, base.SelectReq("Teile zurücksetzen"))
        with hold(c.scene):
            for o in objs:
                t = o.user_text
                for k in list((t or {}).keys()):
                    if k.lower().startswith(PREFIX) or k.lower() == GROUND:
                        t = ut.with_value(t, k, "")
                c.scene.update(o.id, user_text=t)
        c.echo(f"{len(objs)} Teil(e) zurückgesetzt.")

    sc = ctx.scene

    class _AutoCtx:
        scene = sc

        @staticmethod
        def echo(text):
            cl = getattr(ctx.window, "command_line", None)
            (cl.echo if cl is not None else print)(text)

    def on_change():
        wt = state.get("watch")
        if wt is not None:
            now = time.perf_counter()
            wt["n"] += 1
            if wt["first"] is None:
                wt["first"] = now
            wt["last"] = now
        if (not state["auto"] or state["busy"] or state["suppress"]
                or sc is None):
            return
        rev = getattr(sc, "model_revision", -1)
        if rev == state["rev"]:
            return
        state["rev"] = rev
        try:
            normalize(sc)
            cons, grounded, errors = load(sc)
            if not cons:
                state["snap"] = {}
                return
            levels, _skipped = build_levels(sc, cons, grounded)
            old = state.get("snap") or {}
            state["snap"] = {k: anchors_of(v["cons"])
                             for k, v in levels.items()}
            if not any(level_violated(v) for v in levels.values()):
                return
            run_solve(_AutoCtx, quiet=True, auto=True, oldmap=old)
        except Exception:                       # noqa: BLE001
            import traceback
            traceback.print_exc()

    if sc is not None:
        sc.add_listener(on_change, kinds=("objects",))
        orig_restore = sc.restore

        def restore(snap, *a, **k):
            state["suppress"] = True
            try:
                return orig_restore(snap, *a, **k)
            finally:
                state["suppress"] = False
                state["snap"] = {}
                state["rev"] = getattr(sc, "model_revision", -1)
        try:
            sc.restore = restore
        except Exception:                       # noqa: BLE001
            pass

    @ctx.command("asmauto", mutates=False)
    def cmd_asmauto(c):
        """Automatisches Lösen nach Änderungen ein-/ausschalten."""
        state["auto"] = not state["auto"]
        c.echo("Auto-Lösen: " + ("an" if state["auto"] else "aus"))
        yield from ()
