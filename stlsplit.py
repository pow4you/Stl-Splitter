#!/usr/bin/env python3
"""
stlsplit - split an STL in two halves that lie flat on the print bed and
automatically place square alignment pegs (separate parts) + sockets (in the cut faces).

    python stlsplit.py model.stl                       # auto axis, cut through the middle
    python stlsplit.py ball.stl --fit-mm 120 --tol 0.15
    python stlsplit.py model.stl --axis x --offset 5   # cut 5 mm off-centre along x

Output (in --out, default ./<name>_split):
    <name>_half1.stl  <name>_half2.stl   cut face down, ready to print
    <name>_pegs.stl                      all pegs laid flat in rows (print once)
    <name>_report.json                   what was placed where

Units: the file is assumed to be mm. Use --scale or --fit-mm to resize first.
Every peg is checked by boolean operations: its socket plus the minimum wall must lie
fully inside the material of BOTH halves, otherwise it is not placed.
"""
import argparse, json, math, os, sys
import numpy as np, trimesh, networkx as nx
import manifold3d as mf
import shapely
from shapely.geometry import Polygon, Point
from shapely import affinity

# rotations (det +1) that bring the chosen axis to +z
AXROT = {"z": np.eye(3),
         "x": np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float),
         "y": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)}
FLIP_X = np.array([[1, 0, 0], [0, -1, 0], [0, 0, -1]], float)   # 180 deg about x


# ----------------------------------------------------------------- mesh helpers
def to_m(t):
    return mf.Manifold(mf.Mesh(vert_properties=np.asarray(t.vertices, dtype=np.float32),
                               tri_verts=np.asarray(t.faces, dtype=np.uint32)))


def from_m(m):
    mesh = m.to_mesh()
    return trimesh.Trimesh(mesh.vert_properties[:, :3].astype(float), mesh.tri_verts, process=False)


def mat34(R, t=(0, 0, 0)):
    return np.hstack([np.asarray(R, float), np.asarray(t, float).reshape(3, 1)])


def cap_open_loops(p):
    """Close planar open boundary loops with a triangle fan; collapse tiny (apex) loops."""
    e = p.edges_sorted
    u, c = np.unique(e, axis=0, return_counts=True)
    op = u[c == 1]
    if len(op) == 0:
        return p
    G = nx.Graph(); G.add_edges_from(op.tolist())
    V = p.vertices.copy(); F = p.faces.tolist()
    dirs = {(f[i], f[(i + 1) % 3]) for f in F for i in range(3)}
    for comp in nx.connected_components(G):
        sub = G.subgraph(comp)
        cyc = nx.cycle_basis(sub)
        if len(cyc) != 1 or max(d for _, d in sub.degree()) != 2:
            continue                      # complicated loop, leave it
        loop = cyc[0]; pts = V[loop]; cen = pts.mean(0)
        if np.linalg.norm(pts - cen, axis=1).max() < 2e-3:
            V[loop] = cen; continue
        ci = len(V); V = np.vstack([V, cen])
        for a, b in zip(loop, loop[1:] + loop[:1]):
            F.append([b, a, ci] if (a, b) in dirs else [a, b, ci])
    q = trimesh.Trimesh(V, F, process=False)
    q.merge_vertices(digits_vertex=6); q.update_faces(q.nondegenerate_faces()); q.remove_unreferenced_vertices()
    return q


def load_solid(path, scale, fit_mm, log):
    m = trimesh.load(path, force="mesh")
    m.merge_vertices(); m.update_faces(m.nondegenerate_faces()); m.remove_unreferenced_vertices()
    if fit_mm:
        scale = fit_mm / float(m.extents.max())
    if scale != 1.0:
        m.apply_scale(scale)
    log(f"loaded {len(m.faces)} triangles, extents {np.round(m.extents, 2).tolist()} mm (scale x{scale:g})")
    # 1) already a proper closed solid (also hollow ones)? use as is
    if m.is_watertight and m.is_winding_consistent and m.volume > 0:
        M = to_m(m)
        if M.status().name == "NoError":
            return M, scale
    # 2) repair: split into shells, cap open rims, union
    log("mesh is not a clean closed solid -> repairing (capping open rims, welding shells)")
    parts = [p for p in m.split(only_watertight=False) if len(p.faces) >= 4]
    solids = []
    for p in parts:
        p = cap_open_loops(p)
        if not p.is_watertight:
            trimesh.repair.fill_holes(p)
        trimesh.repair.fix_normals(p); trimesh.repair.fix_inversion(p)
        if p.is_watertight and p.volume > 0:
            solids.append(p)
        else:
            log(f"  skipped an unrepairable shell ({len(p.faces)} triangles)")
    if not solids:
        sys.exit("error: could not turn the mesh into a closed solid. Repair it first "
                 "(e.g. Blender 'Remesh'/'3D-Print Toolbox', or Meshmixer 'Make Solid').")
    M = None
    for p in solids:
        mp = to_m(p)
        if mp.status().name != "NoError":
            log("  skipped a shell manifold3d rejects"); continue
        M = mp if M is None else M + mp
    if M is None:
        sys.exit("error: repaired shells are still not valid manifolds.")
    log(f"  repaired into {len(M.decompose())} solid body(ies)")
    return M, scale


# ----------------------------------------------------------------- geometry helpers
def polys_of(cs):
    geom = None
    for p in sorted((Polygon(q) for q in cs.to_polygons() if len(q) >= 3), key=lambda p: -p.area):
        geom = p if geom is None else geom.symmetric_difference(p)
    return geom if geom is not None else Polygon()


def mirror_y(g):
    return affinity.scale(g, 1, -1, origin=(0, 0))


def box_at(x, y, ang, w, zlo, zhi):
    b = mf.Manifold.cube([w, w, zhi - zlo], center=True).translate([0, 0, (zhi + zlo) / 2])
    return b.rotate([0, 0, ang]).translate([x, y, 0])


def square(c, ang, half):
    sq = Polygon([(-half, -half), (half, -half), (half, half), (-half, half)])
    return affinity.translate(affinity.rotate(sq, ang, origin=(0, 0)), c[0], c[1])


def peg_solid(w, d, chamfer=0.5):
    """square peg, long axis z, from z=0 to L; 0.25 mm air gap at each socket floor."""
    L = 2 * d - 0.5
    ch = min(chamfer, w / 4)
    def sq(z, s): return [[-s / 2, -s / 2, z], [s / 2, -s / 2, z], [s / 2, s / 2, z], [-s / 2, s / 2, z]]
    pts = sq(0, w - 2 * ch) + sq(ch, w) + sq(L - ch, w) + sq(L, w - 2 * ch)
    return mf.Manifold.hull_points(np.array(pts, float)), L


# ----------------------------------------------------------------- peg planning
def plan_pegs(top, bottom, a, log):
    levels = []
    for f in (1.0, 0.83, 0.67, 0.5):
        w = a.peg * f
        if w >= 2.0:
            levels.append((round(w, 2), round(max(3.0, a.depth_ratio * w), 2)))
    # footprint regions valid in BOTH halves (bottom is mirrored in y in its own frame)
    G = []
    for w, d in levels:
        h = d + a.wall
        G.append(polys_of(top.slice(h)).intersection(mirror_y(polys_of(bottom.slice(h)))))
    g0 = polys_of(top.slice(0.3)).intersection(mirror_y(polys_of(bottom.slice(0.3))))
    if g0.is_empty:
        return []
    minx, miny, maxx, maxy = g0.bounds
    step = max(0.4, a.peg / 10.0)
    gx, gy = np.meshgrid(np.arange(minx, maxx, step), np.arange(miny, maxy, step))
    gx, gy = gx.ravel(), gy.ravel()
    face = shapely.contains_xy(g0, gx, gy)
    fpts = np.c_[gx[face], gy[face]]

    def local_angle(c, r):
        nb = fpts[np.linalg.norm(fpts - c, axis=1) < r]
        if len(nb) < 8:
            return 0.0
        u, s, vt = np.linalg.svd(nb - nb.mean(0), full_matrices=False)
        if s[0] / max(s[1], 1e-9) < 1.35:      # roundish -> keep axis aligned
            return 0.0
        return math.degrees(math.atan2(vt[0][1], vt[0][0]))

    spacing = a.spacing or 3.0 * a.peg
    placed = []
    for k, (w, d) in enumerate(levels):
        if len(placed) >= a.max_pegs:
            break
        g = G[k]
        if g.is_empty:
            continue
        reach = w / 2 + a.tol + a.wall
        inner = g.buffer(-reach)
        if inner.is_empty:
            continue
        ok = shapely.contains_xy(inner, gx, gy)
        pts = np.c_[gx[ok], gy[ok]]
        if not len(pts):
            continue
        sp = max(spacing * w / a.peg, 2.4 * (w + 2 * a.tol))
        bdist = shapely.distance(inner.boundary, shapely.points(pts[:, 0], pts[:, 1]))
        blocked = np.zeros(len(pts), bool)
        sock = w + 2 * a.tol
        infl = sock + 2 * a.wall
        while len(placed) < a.max_pegs:
            valid = ~blocked
            dmin = bdist.copy() if not placed else np.full(len(pts), np.inf)
            for (px, py, _, pw, pd) in placed:
                dist = np.hypot(pts[:, 0] - px, pts[:, 1] - py)
                need = (w + pw) * 0.71 + 2 * a.tol + a.wall + 0.5     # no overlap of footprints
                valid &= dist >= max(need, 0.0)
                dmin = np.minimum(dmin, dist)
            score = np.where(valid, dmin, -1.0)
            order = np.argsort(-score)[:40]
            done = False
            for i in order:
                if score[i] < (sp if placed else 0.0):
                    break
                c = pts[i]
                ang = local_angle(c, 3 * w + 6)
                if not g.contains(square(c, ang, infl / 2)):
                    blocked[i] = True; continue
                # exact boolean check in both halves: socket + wall + floor must be solid material
                ok_both = True
                for H, (X, Y, A) in ((top, (c[0], c[1], ang)), (bottom, (c[0], -c[1], -ang))):
                    probe = box_at(X, Y, A, infl, -1.0, d + a.wall)
                    expect = infl * infl * (d + a.wall)
                    if abs((H ^ probe).volume() - expect) > 3e-3 * expect:
                        ok_both = False; break
                if not ok_both:
                    blocked[i] = True; continue
                placed.append((float(c[0]), float(c[1]), float(ang), w, d))
                done = True
                break
            if not done:
                break
    return placed


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Split an STL into flat-lying halves with auto-placed square pegs.")
    ap.add_argument("input")
    ap.add_argument("-o", "--out", help="output folder (default: <name>_split next to the input)")
    ap.add_argument("--axis", choices=["auto", "x", "y", "z"], default="auto",
                    help="axis the cut plane is perpendicular to (auto = largest cut face)")
    ap.add_argument("--offset", type=float, default=0.0, help="cut position, mm from the bounding-box centre")
    ap.add_argument("--scale", type=float, default=1.0, help="scale the model first")
    ap.add_argument("--fit-mm", type=float, help="scale so the longest side is this many mm")
    ap.add_argument("--peg", type=float, default=6.0, help="largest peg width in mm (smaller ones are used where thin)")
    ap.add_argument("--tol", type=float, default=0.15, help="clearance per side in mm (socket = peg + 2*tol)")
    ap.add_argument("--wall", type=float, default=1.6, help="minimum material around every socket in mm")
    ap.add_argument("--depth-ratio", type=float, default=1.15, help="socket depth = ratio * peg width")
    ap.add_argument("--max-pegs", type=int, default=10)
    ap.add_argument("--spacing", type=float, help="minimum centre distance between big pegs (default 3x peg)")
    ap.add_argument("--no-pegs", action="store_true", help="only split, do not add pegs")
    ap.add_argument("--bed", type=float, default=256.0, help="bed size in mm, only used for a fit warning")
    ap.add_argument("-q", "--quiet", action="store_true")
    a = ap.parse_args()
    log = (lambda *x: None) if a.quiet else (lambda *x: print(*x))

    name = os.path.splitext(os.path.basename(a.input))[0]
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.input)), name + "_split")
    os.makedirs(out, exist_ok=True)

    M0, scale = load_solid(a.input, a.scale, a.fit_mm, log)

    # choose axis
    def cut_area(ax):
        R = AXROT[ax]; M = M0.transform(mat34(R)); bb = M.bounding_box()
        zc = (bb[2] + bb[5]) / 2 + a.offset
        return polys_of(M.slice(zc)).area, M, zc
    if a.axis == "auto":
        best = max("xyz", key=lambda ax: cut_area(ax)[0])
    else:
        best = a.axis
    area, M, zc = cut_area(best)
    log(f"cut plane perpendicular to {best}, face area {area:.0f} mm^2")
    if area <= 0:
        sys.exit("error: the cut plane does not hit the model (check --offset).")

    bb = M.bounding_box(); big = 10 * float(max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2])) + 100
    up = mf.Manifold.cube([big, big, big], center=False).translate([-big / 2, -big / 2, zc])
    dn = mf.Manifold.cube([big, big, big], center=False).translate([-big / 2, -big / 2, zc - big])
    top = (M ^ up).translate([0, 0, -zc])                                   # cut face on z=0, material above
    bottom = (M ^ dn).translate([0, 0, -zc]).transform(mat34(FLIP_X))       # flipped so it also lies cut-face-down
    if top.is_empty() or bottom.is_empty():
        sys.exit("error: one half is empty - the cut plane misses the model.")

    pegs = [] if a.no_pegs else plan_pegs(top, bottom, a, log)
    if not a.no_pegs and not pegs:
        log("WARNING: no peg fits anywhere (walls too thin?). Try --wall 0.8, a smaller --peg, or a bigger model.")
    if len(pegs) == 1 or (0 < len(pegs) < 3):
        log(f"note: only {len(pegs)} peg(s) fit - add glue along the whole seam for alignment.")

    h1, h2 = top, bottom
    for (x, y, ang, w, d) in pegs:
        h1 = h1 - box_at(x, y, ang, w + 2 * a.tol, -1.0, d)
        h2 = h2 - box_at(x, -y, -ang, w + 2 * a.tol, -1.0, d)

    res = {}
    for nm, H in (("half1", h1), ("half2", h2)):
        t = from_m(H); b = t.bounds
        t.apply_translation([-(b[0][0] + b[1][0]) / 2, -(b[0][1] + b[1][1]) / 2, -b[0][2]])  # centred on the bed, z=0
        t.export(os.path.join(out, f"{name}_{nm}.stl"))
        res[nm] = {"extents_mm": np.round(t.extents, 1).tolist(), "watertight": bool(t.is_watertight)}
        log(f"{nm}: {t.extents.round(1).tolist()} mm, watertight={t.is_watertight}")
        if max(t.extents[0], t.extents[1]) > a.bed:
            log(f"  WARNING: {nm} is larger than a {a.bed:g} mm bed, rotate it diagonally or scale down.")

    if pegs:
        row = None; x0 = 0.0; y0 = 0.0; rowh = 0.0
        for (x, y, ang, w, d) in pegs:
            p, L = peg_solid(w, d)
            p = p.rotate([0, 90, 0]); bb = p.bounding_box()
            if x0 + L > 180:
                x0 = 0.0; y0 += rowh + 4; rowh = 0.0
            p = p.translate([x0 - bb[0], y0 - bb[1], -bb[2]])
            x0 += L + 4; rowh = max(rowh, w)
            row = p if row is None else row + p
        t = from_m(row); t.export(os.path.join(out, f"{name}_pegs.stl"))
        log(f"pegs: {len(pegs)} -> {name}_pegs.stl ({t.extents.round(1).tolist()} mm)")
    report = {"input": os.path.basename(a.input), "scale": scale, "axis": best, "cut_face_mm2": round(area, 1),
              "tol_per_side_mm": a.tol, "wall_mm": a.wall,
              "pegs": [{"x": round(x, 2), "y": round(y, 2), "angle_deg": round(ang, 1), "width_mm": w,
                        "socket_mm": round(w + 2 * a.tol, 2), "socket_depth_mm": d, "peg_length_mm": round(2 * d - 0.5, 2)}
                       for x, y, ang, w, d in pegs],
              "halves": res}
    json.dump(report, open(os.path.join(out, f"{name}_report.json"), "w"), indent=2)
    log(f"done -> {out}")


if __name__ == "__main__":
    main()
