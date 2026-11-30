"""Render the actual exported FreeCAD tessellation; no generated concept art."""
import math
import numpy as np
from PIL import ImageDraw, ImageFont

FONT='/System/Library/Fonts/STHeiti Medium.ttc'


def font(n):
    try:return ImageFont.truetype(FONT,n)
    except OSError:return ImageFont.load_default()


def color(part,label):
    if 'REFERENCE:' in label:return (159,187,207)
    if part=='HARDWARE':
        return (58,68,78) if '舵机' in label else (183,192,197)
    if 'TPU' in part or 'P18' in part or 'P22' in part:return (58,69,75)
    if 'Jaw' in part or 'Shoe' in part:return (221,133,54)
    if 'P06' in part:return (34,134,139)
    if any(n in part for n in ['Base','Carrier','Post']):return (80,95,108)
    if 'Stand' in part:return (180,189,180)
    return (201,213,211)


def project(objects,rect,az=-125,el=24):
    a,e=map(math.radians,(az,el))
    right=np.array([-math.sin(a),math.cos(a),0])
    up=np.array([-math.cos(a)*math.sin(e),-math.sin(a)*math.sin(e),math.cos(e)])
    eye=np.cross(right,up)
    camera=np.stack([right,up,eye],axis=1)
    arrays=[np.asarray(o['vertices'])@camera for o in objects if o['vertices']]
    both=np.concatenate(arrays)
    lo,hi=both[:,:2].min(axis=0),both[:,:2].max(axis=0)
    x,y,w,h=rect
    scale=.92*min(w/(hi[0]-lo[0]),h/(hi[1]-lo[1]))
    center=(lo+hi)/2
    all_faces=[]
    light=np.array([-.35,-.5,.8]);light/=np.linalg.norm(light)
    for o,arr in zip(objects,arrays):
        xyz=np.asarray(o['vertices']);base=np.array(color(o.get('part',''),o['label']))
        pts=np.column_stack([x+w/2+(arr[:,0]-center[0])*scale,
                             y+h/2-(arr[:,1]-center[1])*scale])
        for indices in o['faces']:
            ii=np.asarray(indices);tri=xyz[ii]
            normal=np.cross(tri[1]-tri[0],tri[2]-tri[0]);length=np.linalg.norm(normal)
            if length<1e-10:continue
            normal/=length
            if np.dot(normal,eye)<-.01:continue
            brightness=.56+.44*max(0,np.dot(normal,light))
            rgb=tuple(np.clip(base*brightness+8,0,255).astype(int))
            all_faces.append((arr[ii,2].mean(),[tuple(p) for p in pts[ii]],rgb,'REFERENCE:' in o['label']))
    all_faces.sort(key=lambda f:f[0])
    return all_faces


def draw_scene(img,objects,rect,az=-125,el=24):
    d=ImageDraw.Draw(img)
    for _,xy,rgb,payload in project(objects,rect,az,el):
        if payload:
            d.line(xy+[xy[0]],fill=(94,137,164),width=1)
        else:d.polygon(xy,fill=rgb)
