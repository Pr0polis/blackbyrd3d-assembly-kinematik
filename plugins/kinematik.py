"""Blackbyrd3D-Plugin kinematik: Skelett, Antriebe, Mitnahme, Grenzen.

Ablegen in ~/.blackbyrd3d/plugins/ zusammen mit assembly.py, _asmmath.py
und _asmcore.py. Die Befehle behalten ihre asm-Namen.
Befehle: asmskel, asmdrive, asmcarry (SpaceMouse folgt den Freiheitsgraden),
asmstop (Anschlag speichern), asmfree, asmoff, asmon, asmlimit (Grenzen),
asmreset, asmhome (Ausgangslage).
Grenzen liegen als "asm.lim:<Hash>" im user_text eines Teils, die
Ausgangslage als "asm.off".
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


class CarryHook:
    """Hängt sich in die SpaceMouse-Mitnahme der Auswahl (SpaceMouseNavigator
    _carry_by / land): Wird ein Teil eines Mechanismus mitgenommen, folgt der
    ganze Arm seinen Freiheitsgraden (ik_pull) statt dass das Teil frei
    fliegt. Verschiebung und Drehung des Pucks werden verlangt, soweit der
    Puck sie liefert; Unzulässiges wird auf die Freiheitsgrade projiziert.
    Alles andere bleibt, wie es ist."""

    def __init__(self, sm, build, commit, echo):
        self.sm, self.build, self.commit, self.echo = sm, build, commit, echo
        self.orig_carry_by = sm._carry_by
        self.orig_land = sm.land
        self.sess = None
        self.stats = {"n": 0, "t": 0.0, "tmax": 0.0}

    def install(self):
        self.sm._carry_by = self.carry_by
        self.sm.land = self.land

    def remove(self):
        self.sm.__dict__.pop("_carry_by", None)
        self.sm.__dict__.pop("land", None)
        self.sess = None

    def _start(self, carry):
        sess = {"carry": carry, "free": True}
        ids = set(carry["originals"])
        t0 = time.perf_counter()
        model = self.build(self.sm.window.scene, ids)
        if model is None:
            self.echo("asmcarry: Auswahl liegt in keinem beweglichen Glied, "
                      "Teil bewegt sich frei.")
            return sess
        link = None
        for lk, mem in model["members"].items():
            if ids <= set(mem):
                link = lk
                break
        if link is None:
            return sess
        p0 = np.linalg.inv(carry["matrix"]) @ np.append(carry["pivot"], 1.0)
        sess.update(free=False, st=model["st"], members=model["members"],
                    link=link, grip0=p0[:3].copy(), prev=np.eye(4),
                    before=p0[:3].copy())
        nl = model.get("nlim", 0)
        self.echo(f"asmcarry: Glied {link + 1} wird mitgenommen "
                  f"(Modell in {(time.perf_counter() - t0) * 1000:.0f} ms"
                  f"{f', {nl} Grenze(n) aktiv' if nl else ''}).")
        return sess

    def carry_by(self, vp, k):
        sm = self.sm
        s0 = self.sess
        if s0 is not None and not s0["free"] and sm._carry is s0["carry"]:
            s0["before"] = np.array(sm._carry["pivot"], float)
        self.orig_carry_by(vp, k)
        carry = sm._carry
        if carry is None:
            self.sess = None
            return
        if self.sess is None or self.sess["carry"] is not carry:
            try:
                self.sess = self._start(carry)
            except Exception as e:                  # noqa: BLE001
                self.echo(f"asmcarry: Fehler beim Start: {e!r}")
                self.sess = {"carry": carry, "free": True}
        s = self.sess
        if s["free"]:
            return
        t0 = time.perf_counter()
        try:
            step = carry["matrix"] @ np.linalg.inv(s["prev"])
            s["prev"] = carry["matrix"].copy()
            shift = np.asarray(carry["pivot"], float) - s["before"]
            rv = _matrix_rotvec(step[:3, :3])
            use_pos = float(np.linalg.norm(shift)) > 1e-9
            use_rot = float(np.linalg.norm(rv)) > 1e-9
            if use_pos or use_rot:
                _d, _stat = ik_pull(s["st"], s["link"], s["grip0"],
                                    carry["pivot"],
                                    rot_step=rv if use_rot else None,
                                    use_pos=use_pos, max_iter=3,
                                    budget=0.03)
                cnt = self.stats.setdefault("s", {})
                cnt[_stat] = cnt.get(_stat, 0) + 1
                if _stat == "anschlag":
                    hh = self.stats.setdefault("h", {})
                    lb_ = s["st"].get("limit_hit")
                    hh[lb_] = hh.get(lb_, 0) + 1
                self.stats["d"] = _d
            live = {}
            for lk, ids in s["members"].items():
                m = s["st"]["mats"].get(lk)
                if m is None:
                    continue
                for oid in ids:
                    live[oid] = m
            sm.window.selection.live_preview = live or None
            carry["pivot"] = grip_position(s["st"], s["link"], s["grip0"])
        except Exception as e:                      # noqa: BLE001
            self.echo(f"asmcarry: Fehler {e!r}, Teil bewegt sich frei.")
            s["free"] = True
            return
        dt = time.perf_counter() - t0
        self.stats["n"] += 1
        self.stats["t"] += dt
        self.stats["tmax"] = max(self.stats["tmax"], dt)
        sm._repaint()

    def land(self):
        sm = self.sm
        s, carry = self.sess, sm._carry
        if s is None or s["free"] or carry is None or s["carry"] is not carry:
            self.sess = None
            return self.orig_land()
        self.sess = None
        sm._carry = None
        sel = sm.window.selection
        sel.live_preview = None
        mats = s["st"]["mats"]
        if all(np.allclose(m, np.eye(4), atol=1e-9) for m in mats.values()):
            sm.window.history.discard_checkpoint()
        else:
            self.commit(sm.window.scene, s["members"], mats)
            pivot = getattr(sel, "gumball_pivot", None)
            if pivot is not None:
                sel.gumball_pivot = (pivot[0], tuple(
                    float(c) for c in carry["pivot"]))
        n = max(self.stats["n"], 1)
        self.echo(f"asmcarry: {self.stats['n']} Schritte, "
                  f"{self.stats['t'] / n * 1000:.0f} ms im Mittel, "
                  f"{self.stats['tmax'] * 1000:.0f} ms max; Status "
                  f"{self.stats.get('s', {})}, Restfehler zuletzt "
                  f"{self.stats.get('d', 0.0):.2f} mm."
                  + (f" Anschläge: {self.stats['h']}."
                     if self.stats.get("h") else ""))
        self.stats = {"n": 0, "t": 0.0, "tmax": 0.0}
        sm._repaint()


def blackbyrd3d_plugin(ctx):
    _core.set_scene(ctx.scene)

    def link_labels(res, names):
        out = []
        for lk in res["links"]:
            nm = [names.get(b, b) for b in lk["bodies"]]
            out.append(", ".join(nm[:2]) + (f" (+{len(nm) - 2})"
                                            if len(nm) > 2 else ""))
        return out

    @ctx.command("asmdrive")
    def cmd_asmdrive(c):
        """Mechanismus bewegen: Antrieb wählen (Zylinderhub oder
        Gelenkwinkel) und in Schritten verfahren. Das Gerüst aus asmskel
        folgt; an einer Grenze (Totpunkt) hält die Bewegung an."""
        cons, grounded, errors = load(c.scene)
        orphan_note(c)
        levels, _skipped = build_levels(c.scene, cons, grounded)
        pick = None
        for key in sorted(levels, key=lambda k: -len(levels[k]["cons"])):
            lev = levels[key]
            lc = lev["cons"]
            mdl = build_drive_model(lc, effective_ground(lc, lev["ground"]))
            if mdl is not None and mdl[2]:
                pick = (lev, lc, mdl, key)
                break
        if pick is None:
            c.echo("Kein bewegliches Gerüst mit Antrieben gefunden "
                   "(asmskel zeigt das Gerüst).")
            yield from ()
            return
        lev, lc, (res, st, drivers), lkey = pick
        from blackbyrd3d.core import user_text as ut_
        nlim = attach_limits(c.scene, lkey, lev, res, st)
        names = {}
        for q in lc:
            names[q["a"]] = q["aname"]
            names[q["b"]] = q["bname"]
        lab = link_labels(res, names)
        members = {}
        for i_, lk in enumerate(res["links"]):
            if lk["ground"]:
                continue
            members[i_] = [oid for b in lk["bodies"]
                           for oid in lev["units"].get(b, [b])]
        c.echo(f"{len(drivers)} Antrieb(e), {nlim} Grenze(n) aktiv; Werte "
               f"relativ zur Stellung beim Wählen:")
        for i_, d in enumerate(drivers):
            kind = "Hub" if d["kind"] == "drv_lin" else "Winkel"
            c.echo(f"  {i_ + 1}: {kind} {lab[d['a']]} - {lab[d['b']]}")
        shown = {}
        done = False
        try:
            cur = 0
            val = 0.0
            step = 5.0
            first = True
            while True:
                if first:
                    txt = yield base.TextReq(
                        "Antrieb wählen (Nummer)", default="1")
                    first = False
                    try:
                        cur = int(str(txt or "1").strip()) - 1
                        if not 0 <= cur < len(drivers):
                            raise ValueError
                    except ValueError:
                        c.echo("Keine gültige Nummer.")
                        return
                    val = 0.0
                d = drivers[cur]
                unit = d["unit"]
                choice = yield base.OptionReq(
                    f"Antrieb {cur + 1}: {val:+.1f} {unit}, Schritt "
                    f"{step:g}; Enter = fertig",
                    options=["Plus", "Minus", "Value", "Step", "Driver",
                             "Done"], default="Done")
                target = None
                if choice == "Done":
                    done = True
                    break
                if choice == "Plus":
                    target = step
                elif choice == "Minus":
                    target = -step
                elif choice == "Value":
                    txt = yield base.TextReq(
                        f"Neuer Wert in {unit} (relativ zum Start)",
                        default=f"{val:.1f}")
                    try:
                        target = float(str(txt).replace(",", ".")) - val
                    except ValueError:
                        c.echo("Keine Zahl eingegeben.")
                elif choice == "Step":
                    txt = yield base.TextReq(f"Schritt in {unit}",
                                             default=f"{step:g}")
                    try:
                        step = abs(float(str(txt).replace(",", ".")))
                    except ValueError:
                        c.echo("Keine Zahl eingegeben.")
                elif choice == "Driver":
                    first = True
                    continue
                if target is None:
                    continue
                t0 = time.perf_counter()
                got, status = drive_move(
                    st, d, target, 2.0 if unit == "Grad" else 2.0)
                val += got
                with hold(c.scene):
                    for lk, ids in members.items():
                        m = st["mats"].get(lk)
                        if m is None:
                            continue
                        prev = shown.get(lk, np.eye(4))
                        delta = m @ np.linalg.inv(prev)
                        if not np.allclose(delta, np.eye(4), atol=1e-12):
                            move_ids(c.scene, ids, delta)
                            track_offset(c.scene, ut_, ids, delta)
                        shown[lk] = m
                if status == "spannung":
                    c.echo(f"Gestoppt bei {val:+.1f} {unit}: die "
                           f"Constraints verspannen sich (Geometrie nicht "
                           f"ganz konsistent).")
                elif status == "anschlag":
                    c.echo(f"Anschlag bei {val:+.1f} {unit}: "
                           f"{st.get('limit_hit')} (gesetzte Grenze). "
                           f"asmoff schaltet die Grenzen eines Gelenks ab.")
                elif status == "grenze":
                    c.echo(f"Grenze erreicht bei {val:+.1f} {unit} "
                           f"(Totpunkt oder Anschlag).")
                else:
                    c.echo(f"{got:+.1f} {unit} in "
                           f"{(time.perf_counter() - t0) * 1000:.0f} ms.")
        finally:
            if not done:
                with hold(c.scene):
                    for lk, m in shown.items():
                        if not np.allclose(m, np.eye(4), atol=1e-12):
                            move_ids(c.scene, members[lk],
                                     np.linalg.inv(m))
                            track_offset(c.scene, ut_, members[lk],
                                         np.linalg.inv(m))
            else:
                state["snap"] = current_snap(c.scene)

    def attach_limits(scene, lkey, lev, res, st):
        """Gespeicherte, eingeschaltete Grenzen ins Modell übernehmen."""
        from blackbyrd3d.core import user_text as ut
        uid_of = {o.id: ut.value_of(o.user_text, UID) for o in scene.all()}
        infos = level_infos(lkey, lev, res, st, uid_of)
        st["limits"] = limit_entries(infos, read_limits(scene, ut))
        return len(st["limits"])

    def carry_model(scene, ids):
        """Gerüst und Antriebe für die SpaceMouse-Mitnahme (wie asmdrive)."""
        cons, grounded, _errors = load(scene)
        levels, _skipped = build_levels(scene, cons, grounded)
        for key in sorted(levels, key=lambda k: -len(levels[k]["cons"])):
            lev = levels[key]
            lc = lev["cons"]
            mdl = build_drive_model(lc, effective_ground(lc, lev["ground"]))
            if mdl is None or not mdl[2]:
                continue
            res, st, _drivers = mdl
            members = {}
            for i_, lk in enumerate(res["links"]):
                if lk["ground"]:
                    continue
                members[i_] = [oid for b in lk["bodies"]
                               for oid in lev["units"].get(b, [b])]
            if any(set(ids) <= set(mem) for mem in members.values()):
                nl = attach_limits(scene, key, lev, res, st)
                return {"st": st, "members": members, "nlim": nl}
        return None

    def carry_commit(scene, members, mats):
        from blackbyrd3d.core import user_text as ut
        with hold(scene):
            for lk, ids in members.items():
                m = mats.get(lk)
                if m is None or np.allclose(m, np.eye(4), atol=1e-12):
                    continue
                move_ids(scene, ids, m)
                track_offset(scene, ut, ids, m)
        state["snap"] = current_snap(scene)

    @ctx.command("asmcarry", mutates=False)
    def cmd_asmcarry(c):
        """SpaceMouse-Mitnahme folgt den Freiheitsgraden: Ein/Aus. Ist ein
        Teil des Arms ausgewählt, bewegt der Puck den ganzen Arm per inverser
        Kinematik, statt das Teil frei zu verschieben. Verschiebung und Drehung
        des Pucks werden verlangt, soweit die Freiheitsgrade sie zulassen."""
        win = c.window
        sm = getattr(win, "spacemouse", None)
        if sm is None:
            c.echo("Kein SpaceMouse-Navigator (nur in der GUI).")
            yield from ()
            return
        echo = getattr(getattr(win, "ctx", None), "echo", c.echo)
        hk = state.get("carry_hook")
        if hk is not None and hk.sm is sm:
            hk.remove()
            state["carry_hook"] = None
            c.echo("asmcarry aus: die SpaceMouse bewegt Teile wieder frei.")
        else:
            hk = CarryHook(sm, carry_model, carry_commit, echo)
            hk.install()
            state["carry_hook"] = hk
            c.echo("asmcarry an: Teil am Arm auswählen und den Puck "
                   "bewegen. Nochmal asmcarry schaltet aus.")
        yield from ()

    @ctx.command("asmskel", mutates=False)
    def cmd_asmskel(c):
        """Kinematisches Gerüst ableiten: Glieder (starre Gruppen von
        Teilen), Gelenke, Schleifen und Freiheitsgrade je Ebene. Rechnet
        für die aktuelle Lage; ändert nichts."""
        cons, grounded, errors = load(c.scene)
        for e_ in errors:
            c.echo("Fehler: " + e_)
        orphan_note(c)
        levels, _skipped = build_levels(c.scene, cons, grounded)
        sep = level_sep()
        shown = False
        for key in sorted(levels, key=lambda k: level_depth(k, sep)):
            lev = levels[key]
            lc = lev["cons"]
            names = {}
            for q in lc:
                names[q["a"]] = q["aname"]
                names[q["b"]] = q["bname"]
            res = analyze_skeleton(
                lc, effective_ground(lc, lev["ground"]))
            if res is None:
                continue
            shown = True
            name = level_label(key) if key else "Oberste Ebene"
            c.echo(f"Skelett [{name}]: {res['bodies']} Körper -> "
                   f"{len(res['links'])} Glieder, {len(res['joints'])} "
                   f"Gelenke, {res['loops']} Schleife(n), {res['dof']} "
                   f"Freiheitsgrad(e)")
            labels = []
            for i_, lk in enumerate(res["links"]):
                nm = [names.get(b, b) for b in lk["bodies"]]
                txt = ", ".join(nm[:3]) + (f" (+{len(nm) - 3})"
                                           if len(nm) > 3 else "")
                labels.append(f"Glied {i_ + 1}")
                c.echo(f"  Glied {i_ + 1}"
                       f"{' (fest)' if lk['ground'] else ''}: {txt}")
            for j in res["joints"][:80]:
                extra = ""
                if j["axis"] is not None:
                    extra += ", Richtung (" + ", ".join(
                        f"{v:.2f}" for v in j["axis"]) + ")"
                if j["point"] is not None:
                    extra += ", durch (" + ", ".join(
                        f"{v:.1f}" for v in j["point"]) + ")"
                c.echo(f"  {labels[j['a']]} - {labels[j['b']]}: "
                       f"{j['type']}{extra}")
        if shown:
            c.echo("Hinweis: gilt für die aktuelle Lage; in Totpunkten "
                   "können Glieder fälschlich als starr erscheinen.")
        else:
            c.echo("Keine Constraints für ein Skelett vorhanden.")
        yield from ()

    def limit_session(c):
        from blackbyrd3d.core import user_text as ut
        cons, grounded, _errors = load(c.scene)
        orphan_note(c)
        levels, _skipped = build_levels(c.scene, cons, grounded)
        uid_of = {o.id: ut.value_of(o.user_text, UID)
                  for o in c.scene.all()}
        infos = collect_limit_infos(levels, uid_of, effective_ground)
        return ut, infos, read_limits(c.scene, ut)

    def limit_target(c, infos, prompt, stored=None):
        """Gelenk zum gewählten Teil: Schiebegelenk des Glieds (Zylinder),
        sonst das einzige Gelenk zum festen Glied (Drehturm), sonst das
        einzige begrenzbare Gelenk, sonst Nummer abfragen. Ist stored
        angegeben, kommen nur Gelenke mit gesetzten Grenzen infrage. Ist
        schon etwas gewählt, wird es ohne Rückfrage verwendet."""
        objs = []
        try:
            if c.selection.ids:
                objs = list(c.selection.objects())
        except Exception:                       # noqa: BLE001
            objs = []
        if not objs:
            objs = list((yield from select(c, base.SelectReq(
                prompt, max_count=1, keep=True))))
        link, cands = infos_for_selection(infos, [o.id for o in objs])
        names = ", ".join(o.name for o in objs[:3]) + (
            f" (+{len(objs) - 3})" if len(objs) > 3 else "")
        if link is None:
            c.echo(f"{names}: gehört zu keinem beweglichen Glied.")
            return None
        if stored is not None:
            cands = [i for i in cands if find_limit(i, stored)]
            if not cands:
                c.echo(f"{names}: an diesem Glied sind keine Grenzen "
                       f"gesetzt.")
                return None
        if not cands:
            c.echo(f"{names}: an diesem Glied ist keine Grenze möglich.")
            return None
        lin = [i for i in cands if i["t"] == "lin"]
        fixed = [i for i in cands
                 if i["res"]["ground_link"] in (i["j"]["a"], i["j"]["b"])]
        pick = (lin[0] if len(lin) == 1 else fixed[0] if len(fixed) == 1
                else cands[0] if len(cands) == 1 else None)
        if pick is not None:
            c.echo(f"Gewählt: {names} -> {pick['label']}")
            return pick
        c.echo("Mehrere Gelenke an diesem Glied:")
        for n, i in enumerate(cands, 1):
            rot = i["t"] == "rot"
            v = math.degrees(i["coord"]) if rot else i["coord"]
            c.echo(f"  {n}: {i['label']}, jetzt "
                   f"{v:.1f}{'°' if rot else ' mm'}")
        txt = yield base.TextReq("Gelenk (Nummer)", default="1")
        try:
            n = int(str(txt or "1").strip()) - 1
            if not 0 <= n < len(cands):
                raise ValueError
        except ValueError:
            c.echo("Keine gültige Nummer.")
            return None
        return cands[n]

    @ctx.command("asmstop")
    def cmd_asmstop(c):
        """Anschlag speichern: Arm an einen Anschlag fahren, Teil wählen
        (z. B. den Zylinder; ist schon etwas gewählt, wird es verwendet),
        Enter. Der erste Anschlag wird gemerkt, der zweite (am anderen
        Ende) vervollständigt die Grenzen und schaltet sie ein. Sind beide
        gesetzt, ersetzt ein neuer Anschlag den näheren."""
        ut, infos, stored = limit_session(c)
        inf = yield from limit_target(
            c, infos, "Teil am Anschlag wählen (z. B. den Zylinder)")
        if inf is None:
            return
        rot = inf["t"] == "rot"
        unit = "°" if rot else " mm"
        val = math.degrees(inf["coord"]) if rot else inf["coord"]
        lo, hi, was_off = valid_limits(inf, stored)
        off = False
        side = "Max" if (lo is not None and hi is None) else "Min"
        nlo, nhi, note, ok = merge_end(inf["t"], lo, hi, side, inf["coord"])
        if not ok:
            c.echo("Dieser Anschlag ist schon gesetzt: bitte zum anderen "
                   "Ende fahren.")
            return
        if note:
            c.echo(note.strip())
        ans = yield base.OptionReq(
            f"Anschlag speichern: {inf['label']} bei {val:.1f}{unit}; "
            f"danach {lim_text(nlo, nhi, rot, off)}?",
            options=["Yes", "No"], default="Yes")
        if ans != "Yes":
            c.echo("Nicht gespeichert.")
            return
        if store_limit(c.scene, ut, hold, stored, inf, nlo, nhi, off=False):
            c.echo(f"Gespeichert: {inf['label']}: "
                   f"{lim_text(nlo, nhi, rot, off)}."
                   + (" Die Grenzen waren aus und sind jetzt wieder "
                      "eingeschaltet." if was_off else ""))
        else:
            c.echo("Kein Teil mit Kennung (UID) für dieses Gelenk.")

    @ctx.command("asmfree")
    def cmd_asmfree(c):
        """Grenzen löschen: Teil wählen (z. B. Zylinder), dann Min, Max
        oder beide Grenzen seines Gelenks entfernen."""
        ut, infos, stored = limit_session(c)
        inf = yield from limit_target(
            c, infos, "Teil wählen, dessen Grenzen gelöscht werden",
            stored)
        if inf is None:
            return
        rot = inf["t"] == "rot"
        lo, hi, off = valid_limits(inf, stored)
        if lo is None and hi is None:
            c.echo(f"{inf['label']}: keine Grenzen gesetzt.")
            return
        side = yield base.OptionReq(
            f"{inf['label']} ({lim_text(lo, hi, rot, off)}): löschen",
            options=["Min", "Max", "Both", "Done"], default="Both")
        if side == "Done":
            return
        nlo = None if side in ("Min", "Both") else lo
        nhi = None if side in ("Max", "Both") else hi
        store_limit(c.scene, ut, hold, stored, inf, nlo, nhi)
        c.echo(f"{inf['label']}: {lim_text(nlo, nhi, rot, off)}.")

    def limit_switch_cmd(c, off):
        ut, infos, stored = limit_session(c)
        inf = yield from limit_target(
            c, infos, "Teil wählen, dessen Gelenkgrenzen "
            + ("abgeschaltet" if off else "eingeschaltet") + " werden",
            stored)
        if inf is None:
            return
        rot = inf["t"] == "rot"
        lo, hi, was_off = valid_limits(inf, stored)
        if lo is None and hi is None:
            c.echo(f"{inf['label']}: keine Grenzen gesetzt.")
            return
        store_limit(c.scene, ut, hold, stored, inf, lo, hi, off=off)
        c.echo(f"{inf['label']}: Grenzen "
               f"{'AUS' if off else 'EIN'} "
               f"({lim_text(lo, hi, rot)}).")

    @ctx.command("asmoff")
    def cmd_asmoff(c):
        """Grenzen eines Gelenks abschalten (Werte bleiben gespeichert):
        Teil wählen, danach lässt sich das Gelenk frei weiterbewegen."""
        yield from limit_switch_cmd(c, True)

    @ctx.command("asmon")
    def cmd_asmon(c):
        """Grenzen eines Gelenks wieder einschalten."""
        yield from limit_switch_cmd(c, False)

    @ctx.command("asmlimit")
    def cmd_asmlimit(c):
        """Liste aller Gelenke mit ihren Grenzen (EIN/AUS, veraltet) und
        Aufräumen veralteter Grenzen. Setzen: asmstop, Aus/Ein:
        asmoff/asmon, Löschen: asmfree."""
        ut, infos, stored = limit_session(c)

        def show():
            c.echo("Grenzen (Winkel in Grad, Hub in mm; gelten für die "
                   "Lage in der Szene):")
            known = set()
            for n, inf in enumerate(infos, 1):
                if inf["t"] is None:
                    c.echo(f"  {n}: {inf['label']}: {inf['j']['type']}, "
                           f"keine Grenze möglich")
                    continue
                rot = inf["t"] == "rot"
                v = math.degrees(inf["coord"]) if rot else inf["coord"]
                f = find_limit(inf, stored)
                txt = "keine Grenzen"
                if f is not None:
                    known.add(f["key"])
                    lo, hi = lim_to_joint(f["data"], f["swap"])
                    txt = lim_text(lo, hi, rot, bool(f["data"].get("off")))
                    if lim_status(inf, stored) == "veraltet":
                        txt += "  [VERALTET: Gelenkmaße geändert]"
                c.echo(f"  {n}: {inf['label']}: "
                       f"{'Drehgelenk' if rot else 'Schiebegelenk'}, jetzt "
                       f"{v:.1f}{'°' if rot else ' mm'}; {txt}")
            for k, (oid, d) in stored.items():
                if k not in known:
                    o = c.scene.get(oid)
                    c.echo(f"  [VERALTET] {k} an "
                           f"{o.name if o else oid}: Gelenk in dieser "
                           f"Lage nicht gefunden")

        show()
        bad = [(k, oid) for k, (oid, d) in stored.items()
               if d is None or not any(
                   i["t"] and (find_limit(i, stored) or {}).get("key") == k
                   and lim_status(i, stored) == "gueltig" for i in infos)]
        if not bad:
            return
        ans = yield base.OptionReq(
            f"{len(bad)} veraltete Grenze(n) löschen? Besser erst in der "
            f"Ausgangslage (asmreset) prüfen", options=["Yes", "No"],
            default="No")
        if ans == "Yes":
            with hold(c.scene):
                for k, oid in bad:
                    write_limit(c.scene, ut, oid, k, None)
            c.echo(f"{len(bad)} veraltete Grenze(n) gelöscht.")

    @ctx.command("asmreset")
    def cmd_asmreset(c):
        """Alle mit asmcarry/asmdrive gemachten Bewegungen rückgängig
        machen: der Arm kehrt in die Ausgangslage zurück (z. B. wenn er
        in einer Endlage festhängt). asmhome legt die Ausgangslage neu
        fest."""
        from blackbyrd3d.core import user_text as ut
        todo = []
        for o in c.scene.all():
            raw = ut.value_of(o.user_text, OFF)
            if not raw:
                continue
            try:
                todo.append((o.id, np.array(json.loads(raw),
                                            float).reshape(4, 4)))
            except ValueError:
                todo.append((o.id, np.eye(4)))
        if not todo:
            c.echo("Keine Bewegung zurückzusetzen (Ausgangslage).")
            yield from ()
            return
        with hold(c.scene):
            for oid, T in todo:
                if not np.allclose(T, np.eye(4), atol=1e-12):
                    move_ids(c.scene, [oid], np.linalg.inv(T))
                o = c.scene.get(oid)
                c.scene.update(oid, user_text=ut.with_value(
                    o.user_text, OFF, ""))
        state["snap"] = current_snap(c.scene)
        c.echo(f"{len(todo)} Teil(e) in die Ausgangslage zurückgesetzt.")
        try:
            _ut, infos, stored = limit_session(c)
            for L, inf in ((L_, i_) for i_ in infos for L_ in
                           limit_entries([i_], stored)):
                s_ = joint_state(inf["st"], L["j"])
                if s_ is None:
                    continue
                u_, lb_, ub_ = limit_u(L, s_["q"])
                eps = LIM_EPS_ROT if L["t"] == "rot" else LIM_EPS_LIN
                if max(lb_ - u_, 0.0, u_ - ub_) > eps:
                    rot = L["t"] == "rot"
                    v = math.degrees(s_["q"]) if rot else s_["q"]
                    c.echo(f"Achtung: {L['label']} steht mit "
                           f"{v:.1f}{'°' if rot else ' mm'} außerhalb "
                           f"seiner Grenzen ({lim_text(L['lo'], L['hi'], rot)}"
                           f"); es lässt sich nur nach innen bewegen. "
                           f"asmoff schaltet die Grenzen ab.")
        except Exception:                       # noqa: BLE001
            pass
        yield from ()

    @ctx.command("asmhome")
    def cmd_asmhome(c):
        """Aktuelle Lage als neue Ausgangslage für asmreset festlegen."""
        from blackbyrd3d.core import user_text as ut
        n = 0
        with hold(c.scene):
            for o in c.scene.all():
                if ut.value_of(o.user_text, OFF):
                    c.scene.update(o.id, user_text=ut.with_value(
                        o.user_text, OFF, ""))
                    n += 1
        c.echo(f"Ausgangslage = aktuelle Lage ({n} Teil(e) neu markiert).")
        yield from ()
