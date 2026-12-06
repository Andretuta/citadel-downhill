"""Pack the glTF vertex streams and embed the original quality-90 survey tiles."""
import json
import struct
import numpy as np


def compact(source, destination, maps):
    raw=source.read_bytes()
    length=struct.unpack_from('<I',raw,12)[0]
    doc=json.loads(raw[20:20+length])
    binary=memoryview(raw)[28+length:]
    views=doc['bufferViews']
    blobs=[bytes(binary[v.get('byteOffset',0):v.get('byteOffset',0)+v['byteLength']]) for v in views]
    def replace(index, values, normalized, component, stride=None):
        acc=doc['accessors'][index]
        view=views[acc['bufferView']]
        assert 'byteStride' not in view and not acc.get('byteOffset',0)
        blobs[acc['bufferView']]=values.tobytes()
        if stride:
            view['byteStride']=stride
        acc.update(componentType=component,normalized=normalized)
        acc.pop('min',None)
        acc.pop('max',None)
    types={5126:'<f4',5123:'<u2',5121:'u1'}
    dims={'VEC2':2,'VEC3':3,'VEC4':4}
    done=set()
    for mesh in doc['meshes']:
        for prim in mesh['primitives']:
            for key,idx in prim['attributes'].items():
                if key not in ('NORMAL','COLOR_0','TEXCOORD_0') or idx in done:
                    continue
                done.add(idx)
                acc=doc['accessors'][idx]
                dim=dims[acc['type']]
                array=np.frombuffer(blobs[acc['bufferView']],dtype=types[acc['componentType']]).reshape(-1,dim)
                vals=array/np.iinfo(array.dtype).max if acc.get('normalized') else array
                if key=='NORMAL':
                    packed=np.zeros((len(vals),4),dtype='i1')
                    packed[:,:3]=np.rint(vals*127).clip(-127,127)
                    replace(idx,packed,True,5120,4)
                elif key=='COLOR_0':
                    packed=np.full((len(vals),4),255,dtype='u1')
                    packed[:,:dim]=np.rint(vals*255).clip(0,255)
                    replace(idx,packed,True,5121,4)
                elif vals.min()>=0 and vals.max()<=1:
                    replace(idx,np.rint(vals*65535).astype('<u2'),True,5123)
    roles={}
    for mat in doc['materials']:
        pbr=mat['pbrMetallicRoughness']
        plants=mat['name']=='Fortress_Moss'
        entries=[(pbr['baseColorTexture'],'Olive bryophytes' if plants else 'Bath limestone'),
                 (mat['normalTexture'],'Cushion relief' if plants else 'Quarried arris')]
        if not plants:
            entries.extend([(pbr['metallicRoughnessTexture'],'Lime occlusion roughness'),
                            (mat['occlusionTexture'],'Lime occlusion roughness')])
        for info,label in entries:
            t=doc['textures'][info['index']]
            image=t['source'] if 'source' in t else t['extensions']['EXT_texture_webp']['source']
            roles[image]=label
            t.pop('source',None)
            t.setdefault('extensions',{})['EXT_texture_webp']={'source':image}
    first={}
    for index,label in roles.items():
        im=doc['images'][index]
        view=im['bufferView']
        if label in first:
            blobs[view]=b''
            im['bufferView']=first[label]
        else:
            variant='returns' if destination.stem.startswith('fortress_wall_bay') else 'ashlar'
            folder=maps if destination.stem=='fortress_wall_bay_c' else maps/variant
            filename=label+'.webp'
            blobs[view]=((folder/filename) if (folder/filename).is_file() else maps/filename).read_bytes()
            first[label]=view
        im.update(name=label,mimeType='image/webp')
    for field in ('extensionsUsed','extensionsRequired'):
        doc[field]=sorted(set(doc.get(field,[]))|{'KHR_mesh_quantization','EXT_texture_webp'})
    payload=bytearray()
    for view,blob in zip(views,blobs):
        payload.extend(bytes(-len(payload)%4))
        view.update(byteOffset=len(payload),byteLength=len(blob))
        payload.extend(blob)
    doc['buffers'][0]['byteLength']=len(payload)
    payload.extend(bytes(-len(payload)%4))
    manifest=json.dumps(doc,separators=(',',':')).encode()
    manifest+=b' '*(-len(manifest)%4)
    destination.write_bytes(struct.pack('<4sIIII',b'glTF',2,28+len(manifest)+len(payload),len(manifest),0x4e4f534a)
                            + manifest + struct.pack('<II',len(payload),0x004e4942)+payload)
