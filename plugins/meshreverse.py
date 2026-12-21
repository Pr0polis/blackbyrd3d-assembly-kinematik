"""Blackbyrd3D mesh reverse-engineering helpers.

The native `meshtobrep` command performs the actual reconstruction. This
plugin adds diagnostics before and after conversion; it deliberately does
not replace or shadow the native command.
"""

import numpy as np

from blackbyrd3d.commands import base


def _mesh_topology(mesh):
    """Return inexpensive triangle-mesh topology counts.

    Coordinates are welded for the edge count so STL files with duplicated
    corner records are treated as connected where their coordinates agree.
    """
    vertices = np.asarray(mesh.vertices, dtype=float)
    triangles = np.asarray(mesh.triangles, dtype=np.int64)
    if not len(triangles):
        return {"vertices": len(vertices), "triangles": 0, "edges": 0,
                "boundary": 0, "nonmanifold": 0, "degenerate": 0}

    span = float(np.linalg.norm(np.ptp(vertices, axis=0))) if len(vertices) else 0.0
    tol = max(span * 1e-10, 1e-9)
    quantized = np.rint(vertices / tol).astype(np.int64)
    _unique, canonical = np.unique(quantized, axis=0, return_inverse=True)
    welded = canonical[triangles]

    # Three undirected edges per triangle, sorted so shared edges coincide.
    edges = np.concatenate((welded[:, [0, 1]], welded[:, [1, 2]],
                            welded[:, [2, 0]]), axis=0)
    edges.sort(axis=1)
    _pairs, counts = np.unique(edges, axis=0, return_counts=True)

    a = vertices[triangles[:, 0]]
    b = vertices[triangles[:, 1]]
    c = vertices[triangles[:, 2]]
    twice_area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    degenerate = int(np.count_nonzero(twice_area <= tol * tol))

    return {
        "vertices": int(len(_unique)),
        "triangles": int(len(triangles)),
        "edges": int(len(_pairs)),
        "boundary": int(np.count_nonzero(counts == 1)),
        "nonmanifold": int(np.count_nonzero(counts > 2)),
        "degenerate": degenerate,
    }


def _surface_counts(shape):
    """Count BREP faces by their underlying analytic surface type."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_SurfaceType as T
    from blackbyrd3d.core import geometry as g

    labels = {
        T.GeomAbs_Plane: "Ebene",
        T.GeomAbs_Cylinder: "Zylinder",
        T.GeomAbs_Cone: "Kegel",
        T.GeomAbs_Sphere: "Kugel",
        T.GeomAbs_Torus: "Torus",
        T.GeomAbs_BSplineSurface: "NURBS-Freiform",
        T.GeomAbs_BezierSurface: "Bezier-Freiform",
    }
    counts = {}
    for face in g.faces_of(shape):
        kind = BRepAdaptor_Surface(face).GetType()
        label = labels.get(kind, "Sonstige")
        counts[label] = counts.get(label, 0) + 1
    return counts


def blackbyrd3d_plugin(ctx):
    @ctx.command("meshreport", mutates=False)
    def cmd_meshreport(c):
        """Topology report for selected STL/native mesh objects."""
        objs = yield base.SelectReq("Mesh-Objekte zur Analyse wählen",
                                    kinds=("mesh",))
        if not objs:
            c.echo("Keine Mesh-Objekte gewählt.")
            return
        for obj in objs:
            try:
                info = _mesh_topology(obj.shape)
                volume = obj.shape.volume()
                area = obj.shape.area()
                lines = [
                    f"{obj.name} — Mesh-Analyse",
                    f"  Ecken (verschweißt): {info['vertices']:,}",
                    f"  Dreiecke: {info['triangles']:,}",
                    f"  eindeutige Kanten: {info['edges']:,}",
                    f"  offene Randkanten: {info['boundary']:,}",
                    f"  nicht-mannigfaltige Kanten: {info['nonmanifold']:,}",
                    f"  degenerierte Dreiecke: {info['degenerate']:,}",
                    f"  Oberfläche: {area:.6g} mm²",
                    f"  Volumen (Betrag): {volume:.6g} mm³",
                ]
                if info["boundary"]:
                    lines.append("  HINWEIS: Mesh ist offen oder hat Lücken.")
                if info["nonmanifold"]:
                    lines.append("  HINWEIS: Nicht-mannigfaltige Bereiche gefunden.")
                if info["degenerate"]:
                    lines.append("  HINWEIS: Degenerierte Dreiecke gefunden.")
                if not any(info[k] for k in ("boundary", "nonmanifold",
                                              "degenerate")):
                    lines.append("  Topologie: geschlossen/manifold, "
                                 "keine degenerierten Dreiecke erkannt.")
                c.echo("\n".join(lines))
            except Exception as exc:  # noqa: BLE001
                c.echo(f"{obj.name}: Mesh-Analyse fehlgeschlagen: {exc}")

    @ctx.command("meshfaces", mutates=False)
    def cmd_meshfaces(c):
        """Count analytic and freeform faces in converted BREP objects."""
        objs = yield base.SelectReq(
            "Konvertierte BREP-Flächen oder Solids wählen",
            kinds=("surface", "solid"))
        if not objs:
            c.echo("Keine BREP-Objekte gewählt.")
            return
        for obj in objs:
            try:
                counts = _surface_counts(obj.shape)
                total = sum(counts.values())
                lines = [f"{obj.name} — Flächenrückführung",
                         f"  Objekttyp: {obj.kind}",
                         f"  BREP-Flächen gesamt: {total}"]
                for label in ("Ebene", "Zylinder", "Kegel", "Kugel",
                              "Torus", "NURBS-Freiform", "Bezier-Freiform",
                              "Sonstige"):
                    if counts.get(label):
                        lines.append(f"  {label}: {counts[label]}")
                if total and counts.get("NURBS-Freiform", 0) == 0                         and counts.get("Bezier-Freiform", 0) == 0                         and counts.get("Sonstige", 0) == 0:
                    lines.append("  Ergebnis: nur analytische Flächen erkannt.")
                elif counts.get("NURBS-Freiform") or counts.get("Bezier-Freiform"):
                    lines.append("  Ergebnis: Freiformflächen vorhanden; "
                                 "keine Dreiecksflächen.")
                c.echo("\n".join(lines))
            except Exception as exc:  # noqa: BLE001
                c.echo(f"{obj.name}: Flächenanalyse fehlgeschlagen: {exc}")
