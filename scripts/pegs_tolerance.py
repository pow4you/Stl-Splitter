"""Make alternative peg sets with tighter clearance. Sockets in the halves stay
at (peg width + 0.5 mm); only the pegs get wider.
Usage: python scripts/pegs_tolerance.py   -> stl/Vriska_{L,R}_pegs_tol015.stl / _tol010.stl
Edit TOLS to try other clearances (mm per side; the printed halves were made for 0.25)."""
import os, sys, json
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import numpy as np, trimesh, manifold3d as mf
CH=0.5                      # end chamfer (mm)
TOLS=[(0.15,"tol015"),(0.10,"tol010")]
def from_m(m):
    mesh=m.to_mesh(); return trimesh.Trimesh(mesh.vert_properties[:,:3].astype(float),mesh.tri_verts,process=False)
def peg(w,d):
    L=2*d-0.5               # 0.25 mm air gap at each socket floor
    def sq(z,s): return [[-s/2,-s/2,z],[s/2,-s/2,z],[s/2,s/2,z],[-s/2,s/2,z]]
    return mf.Manifold.hull_points(np.array(sq(0,w-2*CH)+sq(CH,w)+sq(L-CH,w)+sq(L,w-2*CH),float)),L
data=json.load(open(os.path.join(ROOT,"work","pegs.json")))
for tag,pegs in data:
    for tol,name in TOLS:
        row=None;x0=0
        for x,y,a,w,d in pegs:
            p,L=peg(w+2*(0.25-tol),d); p=p.rotate([0,90,0]); bb=p.bounding_box()
            p=p.translate([x0-bb[0],-bb[1],-bb[2]]); x0+=L+4
            row=p if row is None else row+p
        t=from_m(row); t.export(os.path.join(ROOT,"stl",f"Vriska_{tag}_pegs_{name}.stl"))
        print(tag,name,"ok, watertight:",t.is_watertight)
