# Same input motion samples. No asdblend runtime.
from math import pi
from mathutils import Matrix, Vector


def surface(color, metallic=0):
    mat = bpy.data.materials.new('Surface')
    if not mat.node_tree:
        mat.use_nodes = True
    shader = mat.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = color
    shader.inputs['Metallic'].default_value = metallic
    return mat


cream = surface((.81,.66,.45,1))
bronze = surface((.45,.23,.08,1),.65)
rose = surface((.73,.27,.22,1))
ivory = surface((.92,.87,.75,1))
ink = surface((.05,.02,.01,1))


def part(obj, at, mat):
    obj.location = at
    obj.data.materials.append(mat)
    return obj


def box(w,d,h):
    data = bpy.data.meshes.new('Box')
    points = [(x*w/2,y*d/2,z*h/2) for z in (-1,1)
              for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
    faces = [(3,2,1,0),(4,5,6,7)]+[(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)]
    data.from_pydata(points,[],faces)
    data.update()
    obj = bpy.data.objects.new('Box',data)
    s.collection.objects.link(obj)
    return obj


def cylinder(r,h):
    bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=h)
    return bpy.context.object


floor = part(box(3.6,1.4,.08),(0,0,.28),rose)
front = part(box(3.6,.07,.6),(0,-.7,.56),cream)
handle = part(box(.6,.1,.07),(0,-.78,.61),bronze)
case = part(box(1.3,.65,.08),(-.4,-.2,.36),bronze)
parts = [floor,front,handle,case]
for row in range(2):
    for col in range(4):
        parts.append(part(cylinder(.13,.04),(-.86+.3*col,-.36+.3*row,.42),rose))
tray = bpy.data.objects.new('Tray',None)
s.collection.objects.link(tray)
for o in parts:
    o.parent = tray
for f,v in slide:
    tray.location.y = v
    tray.keyframe_insert(data_path='location',index=1,frame=f)
part(box(3.9,1.45,.12),(0,0,.97),cream)
part(box(4.8,.16,6),(0,1.45,2.5),rose)
part(box(2.8,.09,3.8),(0,1.25,3.1),ivory)
part(cylinder(.25,.57),(1.2,0,1.315),bronze)
for i in range(5):
    stem = part(cylinder(.02,1.36),(1.2+.066*(i-2),0,2),cream)
    stem.rotation_euler.y = (i-2)*.08
typeface = bpy.data.curves.new('Text','FONT')
typeface.body,typeface.size,typeface.space_character = 'STUDIO',.46,1.1
typeface.align_x = typeface.align_y = 'CENTER'
card = bpy.data.objects.new('Text',typeface)
s.collection.objects.link(card)
part(card,(0,1.17,3.3),ink)
card.rotation_euler.x = pi/2
socket = ink.node_tree.nodes['Principled BSDF'].inputs['Alpha']
for f,v in stops:
    socket.default_value = v
    socket.keyframe_insert(data_path='default_value',frame=f)
bpy.ops.object.light_add(type='AREA',location=(-2,-4,5))
light = bpy.context.object
light.data.energy,light.data.size = 660,3
direction = (Vector((0,0,2))-light.location).normalized()
light.matrix_world = Matrix.LocRotScale(light.location,direction.to_track_quat('-Z','Y'),(1,1,1))
bpy.ops.object.camera_add()
c = s.camera = bpy.context.object
aim = bpy.data.objects.new('Aim',None)
s.collection.objects.link(aim)
for f,p,t,l in poses:
    c.location = p
    c.keyframe_insert(data_path='location',frame=f)
    aim.location = t
    aim.keyframe_insert(data_path='location',frame=f)
    c.data.lens = l
    c.data.keyframe_insert(data_path='lens',frame=f)
c.data.dof.use_dof = True
for f in range(poses[0][0],poses[-1][0]+1):
    s.frame_set(f)
    d = aim.matrix_world.translation-c.matrix_world.translation
    c.rotation_euler = d.to_track_quat('-Z','Y').to_euler()
    c.keyframe_insert(data_path='rotation_euler',frame=f)
    c.data.dof.focus_distance = d.length
    c.data.keyframe_insert(data_path='dof.focus_distance',frame=f)
