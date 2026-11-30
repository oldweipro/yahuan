"""Create geometry-only standard 3MF batches for Bambu Studio (no slicer profile)."""
import json
import struct
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import xml.etree.ElementTree as E

ROOT=Path(__file__).resolve().parents[1]
report=json.loads((ROOT/'reports/verification.json').read_text())
meta={x['part']:x for x in report['parts']}
lookup={}
NS='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
E.register_namespace('',NS)


def tag(name):return '{'+NS+'}'+name


def manufacturing_mesh(key):
    # Use the verified STL, never the deliberately coarse preview tessellation.
    if key in lookup:return lookup[key]
    data=(ROOT/'models/parts/stl'/(key+'.stl')).read_bytes()
    vertices=[];faces=[];index={}
    def add_triangle(points):
        face=[]
        for point in points:
            p=tuple(point)
            if p not in index:index[p]=len(vertices);vertices.append(p)
            face.append(index[p])
        assert len(set(face))==3, 'Degenerate STL face: '+key
        faces.append(face)
    n=struct.unpack_from('<I',data,80)[0] if len(data)>=84 else 0
    if 84+50*n==len(data):
        for i in range(n):
            values=struct.unpack_from('<12fH',data,84+50*i)
            add_triangle([values[j:j+3] for j in (3,6,9)])
    else:
        pending=[]
        for line in data.decode('ascii').splitlines():
            values=line.split()
            if values and values[0]=='vertex':
                pending.append(tuple(map(float,values[1:4])))
                if len(pending)==3:add_triangle(pending);pending=[]
        assert not pending
    assert faces, 'Empty STL: '+key
    # Reconfirm closed two-manifold edge incidence after vertex deduplication.
    edges={}
    for a,b,c in faces:
        for edge in ((a,b),(b,c),(c,a)):
            edge=tuple(sorted(edge));edges[edge]=edges.get(edge,0)+1
    assert all(n==2 for n in edges.values()), 'Open/nonmanifold STL: '+key
    lookup[key]={'vertices':vertices,'faces':faces}
    return lookup[key]


def pack(items):
    plates=[]
    for key,copy in sorted(items,key=lambda x:meta[x[0]]['bbox_print_mm'][1],reverse=True):
        w,h,_=meta[key]['bbox_print_mm']
        if w>215.5 or h>236:raise ValueError('Part exceeds conservative plate margin: '+key)
        placed=False
        for p in plates:
            for shelf in p['shelves']:
                if h<=shelf['h'] and shelf['x']+w<=225.5:
                    p['items'].append((key,copy,shelf['x'],shelf['y']))
                    shelf['x']+=w+8;placed=True;break
            if placed:break
            y=max([s['y']+s['h']+8 for s in p['shelves']] or [10])
            if y+h<=246:
                p['shelves'].append({'x':10+w+8,'y':y,'h':h})
                p['items'].append((key,copy,10,y));placed=True;break
        if not placed:
            plates.append({'shelves':[{'x':10+w+8,'y':10,'h':h}],
                           'items':[(key,copy,10,10)]})
    return plates


def write_plate(name,items,output_dir):
    root=E.Element(tag('model'),{'unit':'millimeter','{http://www.w3.org/XML/1998/namespace}lang':'en-US'})
    E.SubElement(root,tag('metadata'),{'name':'Title'}).text=name+' / '+report['revision']
    E.SubElement(root,tag('metadata'),{'name':'ModelRevision'}).text=report['revision']
    E.SubElement(root,tag('metadata'),{'name':'Description'}).text='Geometry only. Select X2D/material/support settings in Bambu Studio. Not pre-sliced.'
    resources=E.SubElement(root,tag('resources'));build=E.SubElement(root,tag('build'))
    ids={}
    for key,_,_,_ in items:
        if key in ids:continue
        ids[key]=len(ids)+1
        o=E.SubElement(resources,tag('object'),{'id':str(ids[key]),'type':'model','name':key})
        mesh=E.SubElement(o,tag('mesh'));vs=E.SubElement(mesh,tag('vertices'))
        geometry=manufacturing_mesh(key)
        for x,y,z in geometry['vertices']:
            E.SubElement(vs,tag('vertex'),{'x':f'{x:.6f}','y':f'{y:.6f}','z':f'{z:.6f}'})
        ts=E.SubElement(mesh,tag('triangles'))
        for a,b,c in geometry['faces']:
            E.SubElement(ts,tag('triangle'),{'v1':str(a),'v2':str(b),'v3':str(c)})
    for key,copy,x,y in items:
        E.SubElement(build,tag('item'),{'objectid':str(ids[key]),
                     'transform':f'1 0 0 0 1 0 0 0 1 {x:.4f} {y:.4f} 0'})
    contents='<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>'
    rels='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
    destination=Path(output_dir)
    destination.mkdir(parents=True,exist_ok=True)
    path=destination/(name+'.3mf')
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',contents);z.writestr('_rels/.rels',rels)
        z.writestr('3D/3dmodel.model',E.tostring(root,encoding='utf-8',xml_declaration=True))
    with ZipFile(path) as z:
        assert z.testzip() is None
        model=E.fromstring(z.read('3D/3dmodel.model'))
        assert len(model.find(tag('build')))==len(items)
    return {'file':path.name,'items':[{'part':k,'copy':c,'x_mm':round(x,3),'y_mm':round(y,3)} for k,c,x,y in items]}
