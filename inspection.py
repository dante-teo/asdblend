"""CLI-only Blender report. Executed after runtime.py in the same namespace."""
import json
import sys
from collections import Counter


def _animation(owner):
    return [dict(path=c.data_path, index=c.array_index, frames=list(c.range()))
            for c in _channels(owner)] if owner else []


def _details(o):
    evaluated = o.evaluated_get(_b.context.evaluated_depsgraph_get())
    m = evaluated.matrix_world
    try:
        b = bbox(o)
    except ValueError:
        b = None
    return dict(name=o.name, type=o.type, collections=[c.name for c in o.users_collection],
                parent=o.parent.name if o.parent else None, children=[c.name for c in children(o)],
                local=list(evaluated.matrix_local.translation), origin=list(m.translation),
                matrixWorld=[list(row) for row in m],
                bounds=dict(min=list(b.min), max=list(b.max), center=list((b.min+b.max)/2),
                            dimensions=list(b.max-b.min)) if b else None,
                viewport=o.visible_get(), hideRender=evaluated.hide_render,
                materials=[dict(name=s.name, users=s.material.users if s.material else 0, link=s.link)
                           for s in o.material_slots],
                modifiers=[dict(name=x.name,type=x.type,viewport=x.show_viewport,render=x.show_render)
                           for x in evaluated.modifiers],
                constraints=[dict(name=x.name,type=x.type,target=getattr(getattr(x,'target',None),'name',None))
                             for x in evaluated.constraints],
                data=o.data.name if o.data else None,
                dataObjects=[x.name for x in _b.data.objects if x.data == o.data] if o.data else [],
                animation=_animation(o), dataAnimation=_animation(o.data))


def _report(options):
    if options.get('devices'):
        prefs, types = _devices()
        return dict(backends=['CPU']+types, configured=prefs.compute_device_type,
                    devices=[dict(name=d.name,type=d.type,enabled=d.use) for d in prefs.devices])
    scene = _b.context.scene
    if 'frame' in options:
        scene.frame_set(int(options['frame']))
    r = scene.render
    cam = scene.camera
    report = dict(scene=scene.name, frame=scene.frame_current, objects=len(scene.objects),
                  types=Counter(o.type for o in scene.objects), collections=len(scene.collection.children_recursive),
                  camera=cam.name if cam else None,
                  render=dict(engine=r.engine,width=r.resolution_x,height=r.resolution_y,
                              percent=r.resolution_percentage,fps=r.fps/r.fps_base,
                              start=scene.frame_start,end=scene.frame_end))
    if 'find' in options:
        report['matches'] = [dict(name=o.name,type=o.type,viewport=o.visible_get(),hideRender=o.hide_render)
                             for o in find(options['find'])]
    if 'object' in options or options.get('camera'):
        o = scene.objects[options['object']] if 'object' in options else cam
        if not o:
            raise ValueError('No active camera')
        report['object'] = _details(o)
        if o.type == 'CAMERA':
            report['object']['lens'] = o.evaluated_get(_b.context.evaluated_depsgraph_get()).data.lens
    return report


_dest, _args = sys.argv[-2:]
with open(_dest,'x') as _stream:
    json.dump(_report(json.loads(_args)),_stream,allow_nan=False)
