"""Validate final embedded GLBs, re-import geometry and probe the actual culvert."""
import hashlib
import json
import math
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import build_fortress as k
from fortress_v7 import OUT,NAMES,SUN

# A triangle whose shortest altitude is under 10 micrometres has no area a
# renderer can resolve. Float32 positions on this kit (|x|<=26 m) carry about
# 2 micrometres of rounding, while the thinnest intended trim sliver is 0.14 mm.
DEGENERATE_ALTITUDE_M=1e-5


def stream(doc,buf,idx):
    acc=doc['accessors'][idx];view=doc['bufferViews'][acc['bufferView']]
    dtype=np.dtype({5120:'i1',5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[acc['componentType']])
    dim={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[acc['type']]
    ar=np.ndarray((acc['count'],dim),dtype=dtype,buffer=buf,
                  offset=view.get('byteOffset',0)+acc.get('byteOffset',0),
                  strides=(view.get('byteStride',dim*dtype.itemsize),dtype.itemsize))
    return ar/np.iinfo(dtype).max if acc.get('normalized') else ar


def degenerate(coords,ind):
    """Packed index-buffer triangles that are zero-area to within tolerance."""
    tri=coords[ind].astype(np.float64)
    edges=np.stack([tri[:,1]-tri[:,0],tri[:,2]-tri[:,1],tri[:,0]-tri[:,2]],axis=1)
    longest=np.linalg.norm(edges,axis=2).max(axis=1)
    altitude=np.linalg.norm(np.cross(edges[:,0],edges[:,1]),axis=1)/np.maximum(longest,1e-30)
    repeated=(ind[:,0]==ind[:,1])|(ind[:,1]==ind[:,2])|(ind[:,0]==ind[:,2])
    bad=np.flatnonzero(repeated|(altitude<DEGENERATE_ALTITUDE_M))
    return float(altitude.min()),[{'triangle':int(i),'indices':ind[i].tolist(),'altitude_m':float(altitude[i]),
                                   'vertices_three_m':tri[i].round(4).tolist()} for i in bad]


def distribution(a):
    assert len(a) and np.all(np.isfinite(a))
    return dict(zip(('min','p10','median','p90','max'),[round(float(x),4) for x in np.percentile(a,(0,10,50,90,100))]))


def inspect(name):
    path=OUT/(name+'.glb')
    d,b,size=k.read_gltf(path)
    k.reset()
    ob=k.import_one(name,OUT)
    mesh=ob.data;mesh.calc_loop_triangles()
    xyz=np.array([(v.co.x,v.co.z,-v.co.y) for v in mesh.vertices])
    lo,hi=xyz.min(axis=0),xyz.max(axis=0)
    assert np.max(abs(np.array(ob.matrix_world)-np.eye(4)))<.00001
    total=0;layers={};sets={};findings=[];mats=[m['name'] for m in d['materials']]
    assert set(mats)=={'Fortress_Stone','Fortress_TrimLight','Fortress_Moss'}
    assert set(d['extensionsRequired'])=={'EXT_texture_webp','KHR_mesh_quantization'}
    assert all(im['mimeType']=='image/webp' and 'bufferView' in im for im in d['images'])
    for prim in d['meshes'][0]['primitives']:
        material=mats[prim['material']]
        attr=prim['attributes'];coords=stream(d,b,attr['POSITION']);color=stream(d,b,attr['COLOR_0'])
        nor=stream(d,b,attr['NORMAL']);wind=stream(d,b,attr['_WIND']).ravel()
        ind=stream(d,b,prim['indices']).reshape(-1,3)
        assert np.all(np.isfinite(coords)) and max(ind.flatten())<len(coords)
        assert np.array_equal(np.unique(color[:,1]),[0]) if material=='Fortress_Moss' else np.all((color[:,1]==0)|(color[:,1]==1))
        assert np.all(np.isfinite(nor)) and np.max(abs(np.linalg.norm(nor,axis=1)-1))<.03
        assert np.isfinite(color).all() and color.min()>=0 and color.max()<=1
        assert wind.min()>=0 and (wind.max()>.08 if material=='Fortress_Moss' else wind.max()==0)
        total+=len(ind)
        sets.setdefault('all',[]).append(color[:,0])
        if material!='Fortress_Moss':
            for key,sel in [('stone_faces',color[:,1]>.5),('mortar',color[:,1]<.5),
                            ('ground_contact',(abs(coords[:,1])<.32)&(nor[:,1]<.50))]:
                if np.any(sel):sets.setdefault(key,[]).append(color[sel,0])
            if 'turret' in name:
                large=k.is_large(name);spring=13.62 if large else 11.53;soffit=15.95 if large else 12.60
                radius=np.hypot(coords[:,0],coords[:,2])
                inside=(coords[:,1]>spring+.01)&(coords[:,1]<soffit+.12)&((nor[:,1]<-.25)|(radius<(4.02 if large else 1.83)))
                if inside.any():sets.setdefault('arcade_inside',[]).append(color[inside,0])
            caps=(coords[:,1]>hi[1]-.31)&(nor[:,1]>.88)&(color[:,1]>.5)
            if caps.any():sets.setdefault('exposed_caps',[]).append(color[caps,0])
            if name=='fortress_wall_bay_c':
                y=-coords[:,2]
                interior=(coords[:,0]>1.46)&(coords[:,0]<5.47)&(abs(y-k.DRAIN_Y)<k.DRAIN_R+.021)&(coords[:,1]>=k.DRAIN_FLOOR-.015)&(coords[:,1]<k.DRAIN_SPRING+k.DRAIN_R+.01)
                if interior.any():sets.setdefault('bore',[]).append(color[interior,0])
        altitude,bad=degenerate(coords,ind)
        findings+=[dict(material=material,**f) for f in bad]
        layers[material]={'triangles':len(ind),'vertices':len(coords),'min_triangle_altitude_m':round(altitude,7),
                          'moss_mask':distribution(color[:,2])}
    assert total==len(mesh.loop_triangles)
    imgs={}
    for mat in mesh.materials:
        for n in mat.node_tree.nodes:
            if n.type=='TEX_IMAGE' and n.image:
                imgs[n.image.name]=list(n.image.size)
                assert min(n.image.size)>0
    assert any(x==[2048,2048] for x in imgs.values())
    assert all(len(p.get('targets',[]))==6 for p in d['meshes'][0]['primitives'])
    record={'bytes':size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'triangles':total,
            'degenerate_triangles':findings,'pivot_xyz_m':[0,0,0],'three_min_m':lo.round(4).tolist(),
            'three_max_m':hi.round(4).tolist(),'three_size_m':(hi-lo).round(4).tolist(),'images':imgs,
            'materials':layers,'ao':{key:distribution(np.concatenate(a)) for key,a in sets.items()},
            'grass_max_displacement_m':k.verify_wind(ob)}
    tree=BVHTree.FromObject(ob,bpy.context.evaluated_depsgraph_get())
    if k.is_wall(name):
        assert np.allclose([lo[1],hi[1],lo[2],hi[2]],[-2.8,14,-24,0],atol=.0002)
        assert abs(xyz[xyz[:,1]>12.41,0].max()-6)<.0002
        hits=[tree.ray_cast((3,float(y),18),(0,0,-1),8)[0] for y in np.linspace(.1,23.9,31)]
        assert all(h is not None and abs(h.z-12.69)<.0002 for h in hits)
        record.update(walkway_y_m=12.69,walkway_samples=len(hits),
                      structural_courses=dict(zip(NAMES[:3],(31,32,30)))[name],foundation_skirt_m=-2.8)
        if name.endswith('_c'):
            record['culvert']=k.verify_drain(ob,tree)
    elif 'turret' in name:
        large=k.is_large(name);height=18 if large else 14;diameter=11.1 if large else 4.8
        crown=xyz[xyz[:,1]>height*.87]
        assert abs(2*np.max(np.hypot(crown[:,0],crown[:,2]))-diameter)<.002
        assert abs(lo[1]+2.8)<.0002 and abs(hi[1]-height)<.0002
        record.update(crown_diameter_m=diameter,structural_courses=34 if large else 29,
                      corbels=26 if large else 18,merlons=34 if large else 23,foundation_skirt_m=-2.8)
    else:
        bounds={'aqueduct_arch':([-4.5,-18,-18],[4.5,.75,18]),'gate_arch':([-13.74,0,-2.5],[13.74,26,2.5]),
                'bastion_ramp':([-4,0,-18],[4,4.2,0])}
        assert np.allclose([lo,hi],bounds[name],atol=.0002),(name,lo,hi)
    return record


if __name__=='__main__':
    assets={}
    for name in NAMES:
        assets[name]=inspect(name)
        print('VERIFIED',name,assets[name]['bytes'],assets[name]['triangles'],flush=True)
    size=sum(r['bytes'] for r in assets.values())
    failures=[f"{name} {f['material']} triangle {f['triangle']} altitude {f['altitude_m']:.2e} m at {f['vertices_three_m']}"
              for name,r in assets.items() for f in r['degenerate_triangles']]
    if size>35000000:failures.append(f'kit is {size} bytes, over the 35000000 byte budget')
    if failures:
        raise SystemExit('VERIFY FAILED\n'+'\n'.join(failures))
    report={'format':'glTF 2.0','blender':bpy.app.version_string,'units':'metres',
            'sun_toward_blender_z_up':list(SUN),'renderer':'Cycles / OptiX',
            'vertex_ao':{'samples_per_face_corner':64,'max_ray_length_m':4.5,'distribution':'cosine-weighted Fibonacci hemisphere, sky-weighted; ground included'},
            'scan_sources':['Poly Haven / castle_brick_01','Poly Haven / medieval_blocks_03','Poly Haven / mossy_rock'],
            'texture_codec':'Embedded WebP quality 90',
            'triangle_hygiene':{'source':'packed glTF index buffers','min_altitude_m':DEGENERATE_ALTITUDE_M,
                                'also_rejects':'repeated vertex indices'},
            'bytes_total':size,'triangles_total':sum(r['triangles'] for r in assets.values()),'assets':assets}
    (OUT/'stats.json').write_text(json.dumps(report,indent=2)+'\n')
