import trimesh, numpy as np, networkx as nx
def cap(p):
    p=p.copy()
    e=p.edges_sorted; u,c=np.unique(e,axis=0,return_counts=True); op=u[c==1]
    G=nx.Graph(); G.add_edges_from(op.tolist())
    V=p.vertices.copy(); F=p.faces.tolist()
    for comp in nx.connected_components(G):
        comp=list(comp); sub=G.subgraph(comp)
        deg=[d for _,d in sub.degree()]
        cyc=nx.cycle_basis(sub)
        if len(cyc)!=1 or max(deg)!=2: print("  complex loop",len(comp),max(deg)); continue
        loop=cyc[0]; pts=V[loop]; cen=pts.mean(0)
        rad=np.linalg.norm(pts-cen,axis=1).max()
        if rad<2e-3:   # collapsed apex -> weld to one point
            V[loop]=cen; continue
        ci=len(V); V=np.vstack([V,cen])
        # orient: fan faces must have opposite winding to existing boundary edge direction
        # find existing directed edge orientation for (a,b)
        dirs={}
        for f in F:
            for i in range(3): dirs[(f[i],f[(i+1)%3])]=1
        for a,b in zip(loop,loop[1:]+loop[:1]):
            if (a,b) in dirs: F.append([b,a,ci])
            else: F.append([a,b,ci])
    q=trimesh.Trimesh(V,F,process=False)
    q.merge_vertices(digits_vertex=6); q.update_faces(q.nondegenerate_faces()); q.remove_unreferenced_vertices()
    trimesh.repair.fix_normals(q)
    return q
def load_parts(path):
    m=trimesh.load(path); m.merge_vertices()
    m.update_faces(m.nondegenerate_faces()); m.remove_unreferenced_vertices()
    parts=sorted(m.split(only_watertight=False),key=lambda p:-len(p.faces))[:3]
    return [cap(p) for p in parts]
if __name__=="__main__":
    import os
    ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for f in ["Vriska_L.stl","Vriska_R.stl"]:
        for nm,p in zip(["tip","tube","plate"],load_parts(os.path.join(ROOT,"original",f))):
            print(f[:-4],nm,"wt",p.is_watertight,"vol",round(p.volume,3),"faces",len(p.faces))
