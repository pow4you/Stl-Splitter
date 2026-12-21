import os,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, trimesh, manifold3d as mf
import build as B
from build import *
OUT=os.path.join(ROOT,"stl"); os.makedirs(OUT,exist_ok=True); os.makedirs(os.path.join(ROOT,"work"),exist_ok=True)
CH=0.5
def peg_solid(w,d):
    L=2*d-2*0.25   # 0.25 mm air gap at each socket floor
    def sq(z,s): return [[-s/2,-s/2,z],[s/2,-s/2,z],[s/2,s/2,z],[-s/2,s/2,z]]
    pts=sq(0,w-2*CH)+sq(CH,w)+sq(L-CH,w)+sq(L,w-2*CH)
    return mf.Manifold.hull_points(np.array(pts,dtype=float)),L
report=[]
for tag in "LR":
    Ha=half(tag,"A"); Hb=half(tag,"B")
    pegs=pick_pegs(Ha,5)
    # sockets in A frame; in B frame mirror: X'->-X', angle->-angle
    def sockets(pegs,mirror):
        s=None
        for x,y,a,w,d in pegs:
            X,A=(-x,-a) if mirror else (x,a)
            bx=box_at(X,y,A,w+2*TOL,-1.0,d)       # from below face up to depth d
            s=bx if s is None else s+bx
        return s
    Sa=sockets(pegs,False); Sb=sockets(pegs,True)
    Ha2=Ha-Sa; Hb2=Hb-Sb
    exp_a=sum((w+2*TOL)**2*d for x,y,a,w,d in pegs)
    ra=Ha.volume()-Ha2.volume(); rb=Hb.volume()-Hb2.volume()
    print(tag,"pegs",len(pegs),"expected socket vol/half %.1f  removed A %.1f  B %.1f"%(exp_a,ra,rb))
    assert abs(ra-exp_a)<1 and abs(rb-exp_a)<1, "socket breaks out of solid!"
    # assembly check in original frame: bring B back, mirror-match with A
    # B frame = rot B of original; A frame = rot A. original = R^T*(p). Compare both mapped to original:
    def back(M,which): 
        R=ROT[which]; return M.transform(np.hstack([R.T,np.zeros((3,1))]))
    Oa=back(Ha2,"A"); Ob=back(Hb2,"B")
    whole=Oa+Ob
    pegs_orig=None
    for x,y,a,w,d in pegs:
        p,L=peg_solid(w,d)   # long axis along z' ; centre it on the cut plane: z in [-L/2,L/2]
        p=p.translate([0,0,-L/2]).rotate([0,0,a]).translate([x,y,0])
        po=back(p,"A")
        pegs_orig=po if pegs_orig is None else pegs_orig+po
        # clearance: peg must not intersect either half
        inter=(po^Oa).volume()+(po^Ob).volume()
        assert inter<1e-3,"peg collides with half: %f"%inter
    print("  peg/half intersection OK; assembled volume(no pegs) %.0f vs original-sockets %.0f"%(whole.volume(),(half(tag,'A').volume()+half(tag,'B').volume())-2*exp_a))
    # export halves, moved to origin on bed
    for name,H in [("half1",Ha2),("half2",Hb2)]:
        t=from_m(H); b=t.bounds; t.apply_translation([-b[0][0],-b[0][1],-b[0][2]])
        t.export(os.path.join(OUT,f"Vriska_{tag}_{name}.stl"))
        print("  ",name,"watertight",t.is_watertight,"extents mm",t.extents.round(1).tolist(),"min z",t.bounds[0][2])
    # pegs laid flat in a row
    row=None; x0=0
    for x,y,a,w,d in pegs:
        p,L=peg_solid(w,d)
        p=p.rotate([0,90,0]).translate([0,0,0])   # long axis -> x ; z'->x
        bb=p.bounding_box(); p=p.translate([x0-bb[0],-bb[1]+0,-bb[2]]); 
        x0+=L+4
        row=p if row is None else row+p
    t=from_m(row); t.export(os.path.join(OUT,f"Vriska_{tag}_pegs.stl")); print("  pegs file extents",t.extents.round(1).tolist(),"wt",t.is_watertight)
    report.append((tag,pegs))
import json; json.dump([(t,[(float(x),float(y),float(a),w,d) for x,y,a,w,d in p]) for t,p in report],open(os.path.join(ROOT,"work","pegs.json"),"w"))
