import os,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import trimesh, numpy as np, manifold3d as mf
from shapely.geometry import Polygon, MultiPolygon, Point
from shapely.ops import unary_union
S=25.0
PEG=6.0; TOL=0.25; DEPTH=7.0; WALL=1.6; NPEG=int(sys.argv[1]) if len(sys.argv)>1 else 5
def to_m(t): return mf.Manifold(mf.Mesh(vert_properties=np.asarray(t.vertices,dtype=np.float32),tri_verts=np.asarray(t.faces,dtype=np.uint32)))
def from_m(m):
    mesh=m.to_mesh(); return trimesh.Trimesh(mesh.vert_properties[:,:3].astype(float),mesh.tri_verts,process=False)
ROT={"A":np.array([[0,0,-1],[0,1,0],[1,0,0]],float),   # keeps x>=0 half, z'=x
     "B":np.array([[0,0,1],[0,1,0],[-1,0,0]],float)}   # keeps x<=0 half, z'=-x
def mat34(R,t): return np.hstack([R,np.asarray(t).reshape(3,1)])
def polys_of(cs):
    ps=[Polygon(p) for p in cs.to_polygons() if len(p)>=3]
    # build with holes by even-odd
    geom=None
    for p in sorted(ps,key=lambda p:-p.area):
        geom=p if geom is None else geom.symmetric_difference(p)
    return geom
def half(tag,which):
    m=trimesh.load(os.path.join(ROOT,"work",f"horn_{tag}_solid.stl")); m.apply_scale(S)
    M=to_m(m).transform(mat34(ROT[which],[0,0,0]))
    box=mf.Manifold.cube([2000,2000,1000],center=False).translate([-1000,-1000,0])
    return M^box

SIZES=[(6.0,7.0),(5.0,5.5),(4.0,4.5),(3.0,3.5)]
def pick_pegs(H,nbins=6):
    g0=polys_of(H.slice(0.3))
    gs=[polys_of(H.slice(d+WALL)) for w,d in SIZES]
    minx,miny,maxx,maxy=g0.bounds
    grid=np.array([(x,y) for x in np.arange(minx,maxx,1.0) for y in np.arange(miny,maxy,1.0) if g0.contains(Point(x,y))])
    edges=np.linspace(minx+12,maxx-12,nbins+1)
    out=[]
    for a,b in zip(edges[:-1],edges[1:]):
        best=None
        for k,(w,d) in enumerate(SIZES):
            g=gs[k]
            if g is None or g.is_empty: continue
            inner=g.buffer(-(w/2+TOL+WALL)*1.0)
            if inner.is_empty: continue
            cand=[p for p in grid if a<=p[0]<=b and inner.contains(Point(*p))]
            if not cand: continue
            ranked=sorted(cand,key=lambda p:-inner.boundary.distance(Point(*p)))
            for c in ranked[:25]:
                nb=grid[np.linalg.norm(grid-c,axis=1)<12]
                u,s_,vt=np.linalg.svd(nb-nb.mean(0)); ang=np.degrees(np.arctan2(vt[0][1],vt[0][0]))
                sq=Polygon([(-1,-1),(1,-1),(1,1),(-1,1)])
                from shapely import affinity
                fp=affinity.translate(affinity.rotate(affinity.scale(sq,(w/2+TOL+WALL),(w/2+TOL+WALL),origin=(0,0)),ang,origin=(0,0)),c[0],c[1])
                if g.contains(fp): best=(c[0],c[1],ang,w,d); break
            if best: break
        if best: out.append(best)
    return out
def box_at(x,y,ang,w,zlo,zhi):
    b=mf.Manifold.cube([w,w,zhi-zlo],center=True).translate([0,0,(zhi+zlo)/2])
    return b.rotate([0,0,ang]).translate([x,y,0])
if __name__=="__main__":
    for tag in "LR":
        Ha=half(tag,"A"); print(tag,"half vol",round(Ha.volume()),"bbox",np.round(Ha.bounding_box(),1))
        pegs=pick_pegs(Ha); print(" pegs",[(round(x),round(y),round(a),w,d) for x,y,a,w,d in pegs])
