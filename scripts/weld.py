import os,sys
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import trimesh, numpy as np, manifold3d as mf
from repair import load_parts
def to_m(t):
    return mf.Manifold(mf.Mesh(vert_properties=np.asarray(t.vertices,dtype=np.float32),tri_verts=np.asarray(t.faces,dtype=np.uint32)))
def from_m(m):
    mesh=m.to_mesh(); return trimesh.Trimesh(mesh.vert_properties[:,:3].astype(float),mesh.tri_verts,process=False)
os.makedirs(os.path.join(ROOT,"work"),exist_ok=True)
for tag,f in [("L","Vriska_L.stl"),("R","Vriska_R.stl")]:
    ps=load_parts(os.path.join(ROOT,"original",f))
    ms=[to_m(p) for p in ps]
    print(tag,"each valid:",[m.status().name for m in ms],"vols",[round(m.volume(),3) for m in ms])
    u=ms[0]+ms[1]+ms[2]
    print(" union status",u.status().name,"vol",round(u.volume(),3),"genus",u.genus(),"bodies",len(u.decompose()))
    t=from_m(u); t.export(os.path.join(ROOT,"work",f"horn_{tag}_solid.stl")); print(" bounds",t.bounds.round(2).tolist())
