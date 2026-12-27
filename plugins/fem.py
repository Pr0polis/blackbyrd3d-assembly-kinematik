"""Blackbyrd3D-Plugin FEM: open-source FEM commands modelled on Solid Edge Simulation.

Solid Edge is proprietary; this plugin keeps the same workflow categories and
German command names (Neue Berechnung, Kraft, Druckkraft, Moment, Verschiebung,
Tragende Last, Schwerkraft, Fixiert, Keine Translation, Gleitend, Zylindrisch,
Benutzerdefiniert, Drehfixierung, Vernetzungszahl, Berechnen, Ergebnisse), but
uses PyniteFEA (MIT licensed) as the 3D frame solver and reads the actual
Blackbyrd3D solid geometry, including pivot holes, as its beam endpoints.

Every FEM study is stored as user text on the selected Blackbyrd part
(``fem.study``), so it travels with the object and is saved in the document.
A solved result is stored under ``fem.result`` and also written to
``~/Documents/FEM_blackbyrd`` as JSON, Markdown and PNG diagram.
"""

from __future__ import annotations

import os
import sys

from blackbyrd3d.commands import base

_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:
    sys.path.insert(0, _here)

# Vendored MIT/open-source wheels for the installed PyInstaller app: PyniteFEA
# (MIT), scipy, matplotlib, prettytable and their dependencies.  The helper
# folder starts with an underscore, so the plugin loader does not load its
# Python files as plugins themselves.
_fem_libs = os.path.join(_here, "fem_libs")
if (os.path.isdir(_fem_libs) and sys.version_info[:2] == (3, 12)
        and _fem_libs not in sys.path):
    sys.path.insert(0, _fem_libs)

import _femcore as fem  # noqa: E402


# --------------------------------------------------------------------------
# Selection / prompt helpers (generators, used with ``yield from``)
# --------------------------------------------------------------------------

def _select(c, req):
    """SelectReq that temporarily unlocks layers, as the assembly plugin does."""
    sc = c.scene
    prev = None
    try:
        prev = sc.showing_only
        sc.showing_only = frozenset(o.id for o in sc.visible_objects())
    except Exception:
        prev = None
    relock = []
    try:
        lay = sc.layers
        for lid, layer in list(lay._layers.items()):
            if layer.locked:
                relock.append(lid)
                lay.set_locked(lid, False)
    except Exception:
        pass
    try:
        return (yield req)
    finally:
        try:
            sc.showing_only = prev
        except Exception:
            pass
        for lid in relock:
            try:
                sc.layers.set_locked(lid, True)
            except Exception:
                pass


def _pick_part(c, prompt="FEM-Teil wählen (ein Solid)"):
    objs = yield from _select(
        c, base.SelectReq(prompt, kinds=("solid",), max_count=1))
    if isinstance(objs, (list, tuple)):
        out = [o for o in objs if getattr(o, "kind", None) == "solid"]
    else:
        out = [objs] if getattr(objs, "kind", None) == "solid" else []
    return out


def _text(c, prompt, default=""):
    return (yield base.TextReq(prompt, default=str(default)))


def _option(c, prompt, options, default=None):
    return (yield base.OptionReq(prompt, options=list(options),
                                 default=default))


def _number(c, prompt, default, positive=False):
    txt = yield base.TextReq(prompt, default=str(default))
    s = str(txt or "").replace(",", ".").strip()
    try:
        value = float(s)
    except ValueError:
        raise ValueError(f"Keine gültige Zahl: '{txt}'.")
    if positive and value <= 0.0:
        raise ValueError("Die Zahl muss größer als 0 sein.")
    return value


def _match(value, options, fallback=None):
    text = str(value or "").strip()
    if not text:
        return fallback if fallback is not None else options[0]
    for opt in options:
        if text.lower() == opt.lower():
            return opt
    for opt in options:
        if text.lower().startswith(opt.lower()) or \
                opt.lower().startswith(text.lower()):
            return opt
    return fallback if fallback is not None else text


def _ask_material(c):
    choice = yield from _option(
        c, "Werkstoff (wie Solid Edge Stoff)", fem.MATERIAL_CHOICES,
        default="Stahl S235")
    choice = _match(choice, fem.MATERIAL_CHOICES, "Stahl S235")
    if choice == "Benutzerdefiniert":
        E = yield from _number(
            c, "Elastizitätsmodul E in MPa [N/mm²]", 210000.0, positive=True)
        nu = yield from _number(
            c, "Querkontraktion nu (z.B. 0,30)", 0.30)
        fy_txt = yield from _text(
            c, "Streckgrenze fy in MPa (Enter = keine)", "235")
        s = str(fy_txt or "").replace(",", ".").strip()
        fy = None
        if s:
            try:
                fy = float(s)
            except ValueError:
                raise ValueError(f"Keine gültige Streckgrenze: '{fy_txt}'.")
        density = yield from _number(
            c, "Dichte in kg/m³", 7850.0, positive=True)
        return fem.custom_material(E, nu, fy, density)
    return fem.material_from_preset(choice)


# --------------------------------------------------------------------------
# Geometry / study helpers
# --------------------------------------------------------------------------

def _load_study_or_echo(c, obj):
    study = fem.load_study(obj)
    if not study:
        c.echo(f"{obj.name}: keine FEM-Berechnung vorhanden – zuerst femneu.")
        return None
    return study


def _after_change(c, obj, study, message):
    fem.save_study(c.scene, obj.id, study)
    fem.clear_result(c.scene, obj.id)
    c.echo(message)


# --------------------------------------------------------------------------
# Neue Berechnung / Stoff / Definieren
# --------------------------------------------------------------------------

def blackbyrd3d_plugin(ctx):
    @ctx.command("femneu", aliases=("femnew", "femstart"),
                  label="FEM Neue Berechnung")
    def cmd_femneu(c):
        """Neue statische FEM-Berechnung für ein ausgewähltes Solid anlegen.

        Entspricht Solid Edge Simulation > Berechnung > Neue Berechnung.
        Der Teil wird an seiner aktuellen Lage analysiert; Material wird als
        FEM-Einstellung im user_text des Teils gespeichert (MIT-Pynite, 3D-Stab).
        """
        objs = yield from _pick_part(c, "FEM-Teil für neue Berechnung wählen (ein Solid)")
        if not objs:
            c.echo("Kein Solid gewählt.")
            return
        obj = objs[0]
        try:
            geom = fem.analyze_part(obj)
        except Exception as exc:
            c.echo(f"{obj.name}: Geometrie-Analyse fehlgeschlagen: {exc}")
            return
        try:
            material = yield from _ask_material(c)
        except ValueError as exc:
            c.echo(str(exc))
            return
        study = fem.new_study(material)
        fem.save_study(c.scene, obj.id, study)
        fem.clear_result(c.scene, obj.id)
        c.echo(f"Neue FEM-Berechnung für '{obj.name}' angelegt "
               f"(MIT-Pynite, 3D-Stab/Rahmen).")
        c.echo(fem.format_geometry(geom))
        c.echo("Weiter: femkraft / femdruckkraft / femmoment / femverschiebung / "
               "femschwerkraft, femfixiert ... / fembedingung, femnetz, femloesen.")
        yield from ()

    @ctx.command("femstoff", aliases=("femmaterial",),
                  label="FEM Stoff")
    def cmd_femstoff(c):
        """Werkstoff der FEM-Berechnung ändern (wie Solid Edge Stoff)."""
        objs = yield from _pick_part(c, "FEM-Teil wählen, dessen Stoff geändert wird")
        if not objs:
            c.echo("Kein Solid gewählt.")
            return
        obj = objs[0]
        study = _load_study_or_echo(c, obj)
        if study is None:
            return
        try:
            material = yield from _ask_material(c)
        except ValueError as exc:
            c.echo(str(exc))
            return
        study["material"] = material
        fem.save_study(c.scene, obj.id, study)
        fem.clear_result(c.scene, obj.id)
        c.echo(f"{obj.name}: Werkstoff gesetzt auf {fem.material_text(material)}; "
               "alte Ergebnisse verworfen (neu berechnen mit femloesen).")
        yield from ()

    @ctx.command("femdef", aliases=("femdefinieren", "femgeom"),
                  label="FEM Definieren", mutates=False)
    def cmd_femdef(c):
        """Geometrie für die FEM-Berechnung anzeigen (wie Solid Edge Definieren).

        Zeigt die aus dem aktuellen Solid abgeleitete Stab-Geometrie: Spannweite
        (Lochmitte zu Lochmitte, wenn zwei Endlöcher erkannt werden), Außenmaße,
        effektive Fläche und Querschnittskennwerte. Ändert das Modell nicht.
        """
        objs = yield from _pick_part(c, "FEM-Teil definieren (ein Solid)")
        if not objs:
            c.echo("Kein Solid gewählt.")
            yield from ()
            return
        obj = objs[0]
        try:
            geom = fem.analyze_part(obj)
        except Exception as exc:
            c.echo(f"{obj.name}: Geometrie-Analyse fehlgeschlagen: {exc}")
            yield from ()
            return
        c.echo(fem.format_geometry(geom))
        yield from ()

    # ----------------------------------------------------------------------
    # Lasten (Strukturelle Lasten / Körpereigenschaften)
    # ----------------------------------------------------------------------

    load_axis_force = [
        "Quer zur Platte (Y)",
        "In der Ebene (Z)",
        "Längs (X)",
    ]
    load_axis_moment = [
        "Um die Breite (Z, Biegung quer)",
        "Um die Dicke (Y, Biegung in Ebene)",
        "Um die Länge (X, Torsion)",
    ]
    load_location = ["Ende (j)", "Mitte", "Anfang (i)"]
    load_kinds = [
        "Kraft", "Druckkraft", "Moment", "Verschiebung",
        "Tragende Last", "Schwerkraft",
    ]

    def _loc_from_label(value):
        text = str(value or "").lower()
        if text.startswith("ende") or text.strip() in ("j", "end"):
            return "j"
        if text.startswith("mitte") or text.strip() == "mid":
            return "mid"
        if text.startswith("anfang") or text.strip() in ("i", "start"):
            return "i"
        return "j"

    def _axis_force(value, fallback="y"):
        text = str(value or "").strip().lower()
        if text in ("x", "längs", "laengs", "achse") or text.startswith("längs"):
            return "x"
        if text in ("y", "quer", "dicke", "normal") or text.startswith("quer"):
            return "y"
        if text in ("z", "breite", "ebene") or text.startswith("in der ebene"):
            return "z"
        return fallback

    def _axis_moment(value, fallback="z"):
        text = str(value or "").strip().lower()
        if text in ("x", "längs", "torsion") or text.startswith("um die länge"):
            return "x"
        if text in ("y", "dicke") or text.startswith("um die dicke"):
            return "y"
        if text in ("z", "breite") or text.startswith("um die breite"):
            return "z"
        return fallback

    def _load_command(c, preset_kind=None):
        objs = yield from _pick_part(c, "FEM-Teil für die Last wählen (ein Solid)")
        if not objs:
            c.echo("Kein Solid gewählt.")
            return
        obj = objs[0]
        study = _load_study_or_echo(c, obj)
        if study is None:
            return
        kind = preset_kind
        if kind is None:
            try:
                choice = yield from _option(
                    c, "Lastart (wie Solid Edge Strukturelle Lasten / "
                       "Körpereigenschaften)", load_kinds, default="Kraft")
                kind = _match(choice, load_kinds, "Kraft")
            except Exception as exc:
                c.echo(str(exc))
                return
        try:
            load = None
            if kind == "Kraft":
                loc_label = yield from _option(
                    c, "Angriffspunkt der Kraft", load_location, default="Ende (j)")
                loc = _loc_from_label(loc_label)
                axis_label = yield from _option(
                    c, "Richtung der Kraft (lokal)", load_axis_force,
                    default="Quer zur Platte (Y)")
                axis = _axis_force(axis_label, "y")
                value = yield from _number(
                    c, "Kraft in N (negativ = Gegenrichtung)", 1000.0)
                load = {"kind": "force", "axis": axis, "at": loc,
                        "value": value}
            elif kind == "Tragende Last":
                value = yield from _number(
                    c, "Tragende Last (Lagerlast am Loch) in N", 1000.0)
                load = {"kind": "bearing", "axis": "y", "value": value}
            elif kind == "Druckkraft":
                pressure = yield from _number(
                    c, "Druckkraft in MPa [N/mm²] (positiv in +Y-Richtung)", 0.01)
                load = {"kind": "pressure", "axis": "y", "value": pressure}
            elif kind == "Moment":
                loc_label = yield from _option(
                    c, "Angriffspunkt des Momentes", load_location,
                    default="Ende (j)")
                loc = _loc_from_label(loc_label)
                axis_label = yield from _option(
                    c, "Momentachse (lokal)", load_axis_moment,
                    default="Um die Breite (Z, Biegung quer)")
                axis = _axis_moment(axis_label, "z")
                value = yield from _number(
                    c, "Moment in N·mm (100000 = 100 N·m)", 100000.0)
                load = {"kind": "moment", "axis": axis, "at": loc,
                        "value": value}
            elif kind == "Verschiebung":
                loc_label = yield from _option(
                    c, "Ort der Verschiebung", load_location,
                    default="Ende (j)")
                loc = _loc_from_label(loc_label)
                axis_label = yield from _option(
                    c, "Verschiebungsrichtung (lokal)", load_axis_force,
                    default="Quer zur Platte (Y)")
                axis = _axis_force(axis_label, "y")
                value = yield from _number(
                    c, "Verschiebung in mm", 1.0)
                load = {"kind": "disp", "axis": axis, "at": loc,
                        "value": value}
            elif kind == "Schwerkraft":
                factor = yield from _number(
                    c, "Schwerkraft-Faktor (1 = Erdgravitation, negativ = umgekehrt)",
                    1.0)
                load = {"kind": "gravity", "factor": factor}
            else:
                c.echo(f"Unbekannte Lastart '{kind}'.")
                return
        except ValueError as exc:
            c.echo(str(exc))
            return
        fem.append_load(study, load)
        fem.save_study(c.scene, obj.id, study)
        fem.clear_result(c.scene, obj.id)
        c.echo(f"{obj.name}: {fem.format_load(load)} gespeichert "
               "(alte Ergebnisse verworfen; femloesen rechnet neu).")
        yield from ()

    @ctx.command("femlast", aliases=("femload",),
                  label="FEM Strukturelle Last")
    def cmd_femlast(c):
        """Sammelbefehl für alle strukturellen Lasten (wie Solid Edge
        Strukturelle Lasten): Kraft, Druckkraft, Moment, Verschiebung,
        Tragende Last, Schwerkraft."""
        yield from _load_command(c, preset_kind=None)

    @ctx.command("femkraft", aliases=("femforce",),
                  label="FEM Kraft")
    def cmd_femkraft(c):
        """Punktkraft am Ende/Mitte in lokaler Richtung (wie Solid Edge Kraft)."""
        yield from _load_command(c, preset_kind="Kraft")

    @ctx.command("femdruckkraft", aliases=("femdruck", "fempressure"),
                  label="FEM Druckkraft")
    def cmd_femdruckkraft(c):
        """Flächen-/Linien-Druckkraft normal zur Platte (wie Solid Edge Druckkraft)."""
        yield from _load_command(c, preset_kind="Druckkraft")

    @ctx.command("femmoment", label="FEM Moment")
    def cmd_femmoment(c):
        """Moment an einem Ende/Mittelpunkts (wie Solid Edge Moment)."""
        yield from _load_command(c, preset_kind="Moment")

    @ctx.command("femverschiebung", aliases=("femdisp",),
                  label="FEM Verschiebung")
    def cmd_femverschiebung(c):
        """Verschiebung am Ende/Mitte vorgeben (wie Solid Edge Verschiebung)."""
        yield from _load_command(c, preset_kind="Verschiebung")

    @ctx.command("femtraglast", aliases=("femtragende", "fembearing"),
                  label="FEM Tragende Last")
    def cmd_femtraglast(c):
        """Tragende/Lager-Last am Loch approximieren (wie Solid Edge Tragende Last)."""
        yield from _load_command(c, preset_kind="Tragende Last")

    @ctx.command("femschwerkraft", aliases=("femgravity", "femgewicht"),
                  label="FEM Schwerkraft")
    def cmd_femschwerkraft(c):
        """Selbstgewicht aus Dichte und Volumen (wie Solid Edge Schwerkraft)."""
        yield from _load_command(c, preset_kind="Schwerkraft")

    # ----------------------------------------------------------------------
    # Bedingungen (Boundary conditions)
    # ----------------------------------------------------------------------

    bc_kinds = [
        "Fixiert",
        "Keine Translation",
        "Gleitend",
        "Zylindrisch",
        "Benutzerdefiniert",
        "Drehfixierung",
    ]
    bc_ends = ["Anfang (i)", "Ende (j)", "Beide"]

    def _bc_end(value):
        text = str(value or "").lower()
        if text.startswith("beide"):
            return "both"
        if text.startswith("ende") or text.strip() == "j":
            return "j"
        return "i"

    def _bc_command(c, preset_type=None):
        objs = yield from _pick_part(
            c, "FEM-Teil für die Bedingung wählen (ein Solid)")
        if not objs:
            c.echo("Kein Solid gewählt.")
            return
        obj = objs[0]
        study = _load_study_or_echo(c, obj)
        if study is None:
            return
        kind = preset_type
        if kind is None:
            try:
                choice = yield from _option(
                    c, "Bedingung (wie Solid Edge Bedingungen)", bc_kinds,
                    default="Fixiert")
                kind = _match(choice, bc_kinds, "Fixiert")
            except Exception as exc:
                c.echo(str(exc))
                return
        try:
            end_label = yield from _option(
                c, "Lager an welchem Ende?", bc_ends, default="Anfang (i)")
            end = _bc_end(end_label)
            axis = None
            dofs = []
            if kind == "Benutzerdefiniert":
                txt = yield from _text(
                    c, "Feste lokale Freiheitsgrade (DX,DY,DZ,RX,RY,RZ)",
                    "DX,DY,DZ,RX,RY,RZ")
                dofs = fem.parse_dofs(txt)
                if not dofs:
                    raise ValueError("Keine Freiheitsgrade angegeben.")
            elif kind == "Zylindrisch":
                axis_label = yield from _option(
                    c, "Zylinder-/Gelenkachse (Rotation frei)", [
                        "Lochachse / Dicke (Y)",
                        "Breite (Z)",
                        "Längsachse (X)",
                    ], default="Lochachse / Dicke (Y)")
                a_text = str(axis_label or "").lower()
                if "breite" in a_text or a_text.strip() == "z":
                    axis = "z"
                elif "längs" in a_text or a_text.strip() == "x":
                    axis = "x"
                else:
                    axis = "y"
                dofs = fem.cylindrical_dofs(axis)
            else:
                dofs = sorted(
                    fem._BC_DOF_BY_TYPE[kind],
                    key=lambda d: fem._DOF_ORDER.index(d))
        except ValueError as exc:
            c.echo(str(exc))
            return
        entry = {"type": kind, "end": end, "dofs": dofs}
        if axis is not None:
            entry["axis"] = axis
        fem.append_bc(study, entry)
        fem.save_study(c.scene, obj.id, study)
        fem.clear_result(c.scene, obj.id)
        c.echo(f"{obj.name}: {fem.format_bc(entry)} gespeichert "
               "(alte Ergebnisse verworfen; femloesen rechnet neu).")
        yield from ()

    @ctx.command("fembedingung", aliases=("femsupport", "femlager", "fembc"),
                  label="FEM Bedingung")
    def cmd_fembedingung(c):
        """Lager-/Randbedingung setzen (wie Solid Edge Bedingungen):
        Fixiert, Keine Translation, Gleitend, Zylindrisch, Benutzerdefiniert,
        Drehfixierung."""
        yield from _bc_command(c, preset_type=None)

    @ctx.command("femfixiert", aliases=("femfix", "femclamp"),
                  label="FEM Fixiert")
    def cmd_femfixiert(c):
        """Festes Ende (alle 6 Freiheitsgrade gesperrt; wie Solid Edge Fixiert)."""
        yield from _bc_command(c, preset_type="Fixiert")

    @ctx.command("femkeinetranslation", aliases=("femnotrans",),
                  label="FEM Keine Translation")
    def cmd_femkeinetranslation(c):
        """Nur Translationen gesperrt, Rotationen frei (wie Solid Edge Keine Translation)."""
        yield from _bc_command(c, preset_type="Keine Translation")

    @ctx.command("femgleitend", aliases=("femgleit",),
                  label="FEM Gleitend")
    def cmd_femgleitend(c):
        """Gleitend entlang der Plattenfläche: nur lokale Y-Translation gesperrt
        (wie Solid Edge Gleitend entlang Fläche)."""
        yield from _bc_command(c, preset_type="Gleitend")

    @ctx.command("femzylindrisch", aliases=("fempivot", "femhinge"),
                  label="FEM Zylindrisch")
    def cmd_femzylindrisch(c):
        """Zylindrisches Gelenk um eine Achse (wie Solid Edge Zylindrisch).
        Standardachse ist die Lochachse/Dicke (Y); die Rotation um diese Achse
        bleibt frei, alle anderen sind gesperrt."""
        yield from _bc_command(c, preset_type="Zylindrisch")

    @ctx.command("fembenutzerdefiniert", aliases=("fembenutzer", "femcustom"),
                  label="FEM Benutzerdefiniert")
    def cmd_fembenutzerdefiniert(c):
        """Frei gewählte lokale Freiheitsgrade sperren (wie Solid Edge Benutzerdefiniert)."""
        yield from _bc_command(c, preset_type="Benutzerdefiniert")

    @ctx.command("femdrehfixierung", aliases=("femdrehfix",),
                  label="FEM Drehfixierung")
    def cmd_femdrehfixierung(c):
        """Torsion um die Längsachse sperren (wie Solid Edge Drehfixierung)."""
        yield from _bc_command(c, preset_type="Drehfixierung")

    # ----------------------------------------------------------------------
    # Vernetzung
    # ----------------------------------------------------------------------

    @ctx.command("femnetz", aliases=("femmesh",),
                  label="FEM Vernetzung")
    def cmd_femnetz(c):
        """Anzahl der Stabelemente entlang der Achse setzen (wie Solid Edge Vernetzung).

        Pynite zerlegt den physischen Träger an den erzeugten Zwischenknoten
        (PhysMember.descritize); die Anzahl beeinflusst die Auflösung von
        Momenten-/Durchbiegungsarrays und die Verteilung von Lasten."""
        objs = yield from _pick_part(c, "FEM-Teil für die Vernetzung wählen (ein Solid)")
        if not objs:
            c.echo("Kein Solid gewählt.")
            return
        obj = objs[0]
        study = _load_study_or_echo(c, obj)
        if study is None:
            return
        current = int((study.get("mesh") or {}).get("n", 20))
        try:
            value = yield from _number(
                c, "Anzahl Stabelemente entlang der Achse", float(current),
                positive=True)
            n = int(round(value))
            n = max(1, min(500, n))
        except ValueError as exc:
            c.echo(str(exc))
            return
        study.setdefault("mesh", {})["n"] = n
        fem.save_study(c.scene, obj.id, study)
        fem.clear_result(c.scene, obj.id)
        c.echo(f"{obj.name}: Vernetzung auf {n} Stabelemente gesetzt "
               "(alte Ergebnisse verworfen).")
        yield from ()

    # ----------------------------------------------------------------------
    # Lösen / Berechnen
    # ----------------------------------------------------------------------

    @ctx.command("femloesen", aliases=("femrechnen", "femcalc", "femrun", "femanalyse"),
                  label="FEM Berechnen")
    def cmd_femloesen(c):
        """FEM-Berechnung ausführen (wie Solid Edge Berechnen).

        Rechnet die gespeicherte Studie mit PyniteFEA (MIT, 3D-Frame), schreibt
        JSON/Markdown/PNG unter ~/Documents/FEM_blackbyrd und speichert das
        Ergebnis im user_text des Teils (``fem.result``)."""
        objs = yield from _pick_part(c, "FEM-Teil für die Berechnung wählen (ein Solid)")
        if not objs:
            c.echo("Kein Solid gewählt.")
            return
        obj = objs[0]
        study = _load_study_or_echo(c, obj)
        if study is None:
            return
        try:
            result = fem.solve_part(obj, study)
            files = fem.write_report_files(result)
            result["files"] = files
            fem.save_result(c.scene, obj.id, result)
            fem.set_key(c.scene, obj.id, fem.KEY_REPORT,
                        files.get("markdown") or files.get("json") or "")
            c.echo(fem.format_result_summary(result))
            c.echo(f"Dateien: JSON={files.get('json')} | "
                   f"MD={files.get('markdown')} | PNG={files.get('png')}")
            c.echo("Ergebnisbild in Blackbyrd: femvisual (verformtes, farbiges Netz).")
        except Exception as exc:
            c.echo(f"FEM-Berechnung fehlgeschlagen: {exc}")
        yield from ()

    @ctx.command("femvisual", aliases=("femform", "femkurve", "femshow"),
                  label="FEM Ergebnis anzeigen")
    def cmd_femvisual(c):
        """Verformtes, nach Spannung farbiges Ergebnisnetz erzeugen.

        Erzeugt ähnlich einer Solid Edge-Ergebnisansicht ein überhöhtes,
        deformiertes Balkennetz (12 Farbbänder von blau/purple = niedrig bis
        rot = hoch) auf der neuen Ebene 'FEM Ergebnis', dazu eine Farblegende
        mit Zahlen in MPa. Das Originalteil kann dabei ausgeblendet werden.
        Die Skala entspricht der konservativen Normalspannung (Axial- +
        Biegeanteile) aus dem gespeicherten FEM-Bericht.
        """
        objs = yield from _pick_part(c, "FEM-Teil mit Ergebnis wählen (ein Solid)")
        if not objs:
            c.echo("Kein Solid gewählt.")
            return
        obj = objs[0]
        result = fem.load_result(obj)
        if not result:
            c.echo(f"{obj.name}: noch kein Ergebnis – zuerst femloesen.")
            return
        try:
            scale = yield from _number(
                c, "Verformungsüberhöhung (1 = echt, z.B. 20)", 20.0,
                positive=True)
            choice = yield from _option(
                c, "Originalteil ausblenden?",
                ["Ja (Original ausblenden)", "Nein (Original bleibt sichtbar)"],
                default="Ja (Original ausblenden)")
            hide = not str(choice or "").strip().lower().startswith("nein")
        except ValueError as exc:
            c.echo(str(exc))
            return
        try:
            info = fem.visualize_result(c.scene, obj, result, scale=scale,
                                        hide_original=hide)
            fem.set_json(c.scene, obj.id, "fem.visual", info)
            c.echo(f"{obj.name}: FEM-Ergebnisbild erzeugt – "
                   f"{info['objects']} Objekte auf Ebene '{info['layer']}', "
                   f"12 Farbbänder, Überhöhung ×{scale:g}, "
                   f"max. Spannung {info['max_stress_mpa']:.2f} MPa.")
            if info.get("original_hidden"):
                c.echo("Originalteil ausgeblendet (wie Solid Edge-Ergebnisansicht; "
                       "Undo oder Sichtbarkeit stellt es zurück).")
        except Exception as exc:
            c.echo(f"FEM-Ergebnisbild fehlgeschlagen: {exc}")
        yield from ()

    @ctx.command("femergebnis", aliases=("femreport", "femergebnisse", "femresult"),
                  label="FEM Ergebnisse", mutates=False)
    def cmd_femergebnis(c):
        """Gespeichertes FEM-Ergebnis anzeigen (wie Solid Edge Ergebnisse)."""
        objs = yield from _pick_part(c, "FEM-Teil für Ergebnisse wählen (ein Solid)")
        if not objs:
            c.echo("Kein Solid gewählt.")
            yield from ()
            return
        obj = objs[0]
        result = fem.load_result(obj)
        if not result:
            c.echo(f"{obj.name}: noch kein Ergebnis – zuerst femloesen.")
            yield from ()
            return
        c.echo(fem.format_result_summary(result))
        files = result.get("files") or {}
        if files:
            c.echo(f"Dateien: JSON={files.get('json')} | "
                   f"MD={files.get('markdown')} | PNG={files.get('png')}")
        c.echo("Ergebnisbild in Blackbyrd: femvisual (verformtes, farbiges Netz).")
        yield from ()

    @ctx.command("feminfo", aliases=("femstatus",),
                  label="FEM Info", mutates=False)
    def cmd_feminfo(c):
        """FEM-Einstellungen und aktuelles Ergebnis des Teils anzeigen (read-only)."""
        objs = yield from _pick_part(c, "FEM-Teil für Informationen wählen (ein Solid)")
        if not objs:
            c.echo("Kein Solid gewählt.")
            yield from ()
            return
        obj = objs[0]
        study = fem.load_study(obj)
        result = fem.load_result(obj)
        if not study and not result:
            c.echo(f"{obj.name}: keine FEM-Daten (zuerst femneu).")
            yield from ()
            return
        try:
            geom = fem.analyze_part(obj)
            c.echo(fem.format_geometry(geom))
        except Exception as exc:
            c.echo(f"{obj.name}: Geometrie-Analyse fehlgeschlagen: {exc}")
        if study:
            c.echo(fem.format_study(study))
        else:
            c.echo("Einstellungen: keine Studie gespeichert.")
        if result:
            c.echo(fem.format_result_summary(result))
        else:
            c.echo("Ergebnis: noch keines (femloesen).")
        yield from ()

    @ctx.command("femclear", aliases=("femreset", "femdelete"),
                  label="FEM Daten löschen")
    def cmd_femclear(c):
        """Alle FEM-Daten (Studie und Ergebnis) vom gewählten Teil entfernen."""
        objs = yield from _pick_part(c, "FEM-Teil wählen, dessen FEM-Daten gelöscht werden")
        if not objs:
            c.echo("Kein Solid gewählt.")
            return
        obj = objs[0]
        count = fem.clear_all_fem(c.scene, obj.id)
        c.echo(f"{obj.name}: {count} FEM-Einträge aus user_text entfernt.")
        yield from ()

    @ctx.command("femliste", aliases=("fems",),
                  label="FEM Liste", mutates=False)
    def cmd_femliste(c):
        """Alle Teile mit FEM-Daten auflisten (read-only)."""
        rows = []
        for obj in c.scene.all():
            if not obj.user_text:
                continue
            keys = [k for k in obj.user_text if k.lower().startswith("fem.")]
            if keys:
                study = fem.load_study(obj)
                result = fem.load_result(obj)
                state = []
                if study:
                    state.append("Studie")
                if result:
                    state.append("Ergebnis")
                rows.append(f"  {obj.name}: {', '.join(state)}")
        if rows:
            c.echo("FEM-Objekte:")
            c.echo("\n".join(rows))
        else:
            c.echo("Keine FEM-Daten in der Szene.")
        yield from ()

    # ----------------------------------------------------------------------
    # GUI menu entries under Plugins, mirroring the Simulation ribbon groups
    # ----------------------------------------------------------------------

    window = ctx.window
    if window is not None:
        def _run(cmd_name):
            return lambda: window.run_command(cmd_name)

        for label, command_name in [
            ("FEM – Neue Berechnung", "femneu"),
            ("FEM – Stoff", "femstoff"),
            ("FEM – Definieren", "femdef"),
            ("FEM – Kraft", "femkraft"),
            ("FEM – Druckkraft", "femdruckkraft"),
            ("FEM – Moment", "femmoment"),
            ("FEM – Verschiebung", "femverschiebung"),
            ("FEM – Tragende Last", "femtraglast"),
            ("FEM – Schwerkraft", "femschwerkraft"),
            ("FEM – Bedingung", "fembedingung"),
            ("FEM – Vernetzung", "femnetz"),
            ("FEM – Berechnen", "femloesen"),
            ("FEM – Ergebnisse", "femergebnis"),
            ("FEM – Ergebnisbild", "femvisual"),
            ("FEM – Info", "feminfo"),
        ]:
            ctx.add_menu_action(label, _run(command_name))
