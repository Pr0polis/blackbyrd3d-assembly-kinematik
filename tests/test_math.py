"""Offline-Tests fuer den Rechenkern (_asmmath.py): ohne Blackbyrd lauffaehig.

Start:   python tests/test_math.py          (oder: python -m pytest tests)
Voraussetzung: numpy (und scipy nur fuer den Viergelenk-Aufbau).
Die Tests bauen kleine Mechanismen aus Constraint-Dicts (Viergelenk,
Kurbelschleife, Zweigelenkarm, Schieber) und pruefen Solver, Antriebe,
inverse Kinematik und die Min/Max-Grenzen.
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "plugins"))
import _asmmath as M  # noqa: E402


# ------------------------------------------------------------ Bausteine
def _con(kind, a, b, pa, da, pb, db, dr=0.0):
    return dict(kind=kind, a=a, b=b, pa=np.array(pa, float),
                da=np.array(da, float), pb=np.array(pb, float),
                db=np.array(db, float), offset=0.0, value=0.0, dr=dr,
                aname=a, bname=b)


def hinge(a, b, p):
    """Drehgelenk um die Z-Achse: Punkt auf Punkt + parallele Achsen."""
    z = (0, 0, 1.0)
    return [_con("pp", a, b, p, z, p, z), _con("par", a, b, p, z, p, z)]


def plane(a, b, pa, pb, n, dr=1.0):
    return _con("plane", a, b, pa, n, pb, n, dr=dr)


def four_bar():
    th = math.radians(60)
    A = np.array([100 * math.cos(th), 100 * math.sin(th), 0])
    C = np.array([300.0, 0, 0])
    from scipy.optimize import fsolve
    B = fsolve(lambda x: [np.hypot(x[0] - A[0], x[1] - A[1]) - 250,
                          np.hypot(x[0] - C[0], x[1] - C[1]) - 150],
               [250, 150])
    B = np.array([B[0], B[1], 0])
    return (hinge("G", "K1", (0, 0, 0)) + hinge("K1", "K2", A)
            + hinge("K2", "K3", B) + hinge("G", "K3", C))


def two_link_arm():
    return (hinge("G", "L1", (0, 0, 0)) + hinge("L1", "L2", (100, 0, 0))
            + [plane("G", "L1", (0, 30, 0), (0, 30, 0), (0, 0, 1)),
               plane("L1", "L2", (100, 30, 0), (100, 30, 0), (0, 0, 1))])


def slider(x=0.0):
    cs = [plane("G", "S", (0, 0, 0), (0, 0, 0), (0, 0, 1)),
          plane("G", "S", (0, 0, 0), (0, 0, 0), (0, 1, 0))]
    for c in cs:
        c["pb"] = np.array([x, 0, 0.0])
    return cs


def joint(res, a_name, b_name):
    names = [set(lk["bodies"]) for lk in res["links"]]
    for j in res["joints"]:
        if {a_name} <= names[j["a"]] and {b_name} <= names[j["b"]]:
            return j
        if {b_name} <= names[j["a"]] and {a_name} <= names[j["b"]]:
            return j
    raise KeyError((a_name, b_name))


def link_of(res, body):
    return [i for i, lk in enumerate(res["links"])
            if body in lk["bodies"]][0]


def limit(j, lo, hi, t="rot", label="x"):
    return {"j": j, "t": t, "lo": lo, "hi": hi, "label": label}


# ------------------------------------------------------------ Tests
def test_skeleton_four_bar():
    res = M.analyze_skeleton(four_bar(), {"G"})
    assert res["dof"] == 1 and res["loops"] == 1
    assert all(j["type"] == "Drehgelenk" for j in res["joints"])


def test_drive_keeps_loop_closed():
    res, st, drv = M.build_drive_model(four_bar(), {"G"})
    got, status = M.drive_move(st, drv[0], 20.0, 2.0)
    assert status == "ok" and abs(got - 20.0) < 1e-9
    r = M._residuals(np.zeros(0), st["all"], {}, {})
    assert float(np.linalg.norm(r)) < 1e-6


def test_drive_stops_at_limit_and_returns():
    res, st, drv = M.build_drive_model(four_bar(), {"G"})
    j = joint(res, "G", "K1")
    q0 = M.joint_state(st, j)["q"]
    st["limits"] = [limit(j, q0 - math.radians(15), q0 + math.radians(15))]
    got, status = M.drive_move(st, drv[0], 40.0, 2.0)
    assert status == "anschlag"
    d = abs(math.degrees(M.joint_state(st, j)["q"] - q0))
    assert abs(d - 15.0) < 0.05
    back, status = M.drive_move(st, drv[0], -10.0, 2.0)
    assert status == "ok" and abs(back + 10.0) < 1e-9


def test_ik_pull_holds_limit_with_closed_loop():
    res, st, _ = M.build_drive_model(four_bar(), {"G"})
    j = joint(res, "G", "K1")
    q0 = M.joint_state(st, j)["q"]
    st["limits"] = [limit(j, q0 - math.radians(15), q0 + math.radians(15))]
    link = link_of(res, "K1")
    A = np.array([100 * math.cos(math.radians(60)),
                  100 * math.sin(math.radians(60)), 0])
    for k in range(1, 61):
        t = math.radians(k)
        R = np.array([[math.cos(t), -math.sin(t), 0],
                      [math.sin(t), math.cos(t), 0], [0, 0, 1]])
        M.ik_pull(st, link, A, R @ A, max_iter=3, budget=0.2)
    d = abs(math.degrees(M.joint_state(st, j)["q"] - q0))
    assert abs(d - 15.0) < 0.05
    r = M._residuals(np.zeros(0), st["all"], {}, {})
    assert float(np.linalg.norm(r)) < 1e-6


def test_outside_start_is_not_frozen():
    """Steht ein Gelenk ausserhalb seiner Grenzen, darf der Rest weiter."""
    res, st, _ = M.build_drive_model(two_link_arm(), {"G"})
    j = joint(res, "G", "L1")
    q0 = M.joint_state(st, j)["q"]
    st["limits"] = [limit(j, q0 + math.radians(30), q0 + math.radians(70))]
    tip = link_of(res, "L2")
    p0 = np.array([200.0, 0, 0])
    moved, prev = 0, M.grip_position(st, tip, p0)
    for k in range(1, 41):
        M.ik_pull(st, tip, p0, np.array([200 - k, -1.5 * k, 0.0]),
                  max_iter=3, budget=0.2)
        cur = M.grip_position(st, tip, p0)
        moved += int(np.linalg.norm(cur - prev) > 1e-3)
        prev = cur
    assert moved > 20


def test_slider_limits_and_gradient():
    res, st, _ = M.build_drive_model(slider(30.0), {"G"})
    j = res["joints"][0]
    assert j["type"] == "Schiebegelenk"
    st["limits"] = [limit(j, 10.0, 60.0, t="lin")]
    link = link_of(res, "S")
    g0 = np.array([30.0, 0, 0])
    for k in range(1, 80):
        M.ik_pull(st, link, g0, np.array([30.0 + k, 0, 0]), max_iter=3,
                  budget=0.2)
    assert abs(M.joint_state(st, j)["q"] - 60.0) < 0.05
    for k in range(1, 120):
        M.ik_pull(st, link, g0, np.array([30.0 - k, 0, 0]), max_iter=3,
                  budget=0.2)
    assert abs(M.joint_state(st, j)["q"] - 10.0) < 0.05


def test_merge_end_rules():
    m = M.merge_end
    lo, hi, note, ok = m("lin", None, None, "Min", -168.0)
    assert ok and lo == -168.0 and hi is None
    lo, hi, note, ok = m("lin", -168.0, None, "Max", -250.0)
    assert ok and (lo, hi) == (-250.0, -168.0)
    lo, hi, note, ok = m("lin", -250.0, -168.0, "Min", -170.0)
    assert ok and (lo, hi) == (-250.0, -170.0)          # naeheres Ende
    assert not m("lin", -168.0, None, "Max", -168.0)[3]
    lo, hi, note, ok = m("rot", math.radians(94.8), None, "Max",
                         math.radians(-134.8))
    assert ok and abs(math.degrees((hi - lo) % (2 * math.pi)) - 130.4) < 0.1


def test_find_limit_survives_merged_links():
    inf = {"t": "lin", "key": "asm.lim:neu", "swap": False, "fp": [1, 2],
           "ula": ["a", "x"], "ulb": ["b"]}          # Glieder gewachsen
    stored = {"asm.lim:alt": (1, {"t": "lin", "a": ["a"], "b": ["b"],
                                  "fp": [1, 2], "lo": 0.0, "hi": 5.0})}
    f = M.find_limit(inf, stored)
    assert f is not None and not f["exact"] and not f["swap"]
    inf2 = dict(inf, ula=["b"], ulb=["a", "x"])      # Rollen vertauscht
    f2 = M.find_limit(inf2, stored)
    assert f2 is not None and f2["swap"]


def test_lim_key_is_orientation_independent():
    k1 = M.lim_key(["u3", "u1"], ["u9"])
    k2 = M.lim_key(["u9"], ["u1", "u3"])
    assert k1[0] == k2[0] and k1[3] != k2[3]


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok    ", name)
            except Exception as e:                  # noqa: BLE001
                fails += 1
                print("FEHLER", name, repr(e))
    sys.exit(1 if fails else 0)
