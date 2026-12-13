"""An illustrative divided road, modelled in Blender. Run with blender -b -P.
Coordinates are in metres. The scene is generic, with no mapping to a survey.
"""
import math
from pathlib import Path
import bpy
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=32
scene.cycles.use_denoising=True
scene.cycles.seed=11
scene.render.resolution_x=1920
scene.render.resolution_y=1400
scene.render.resolution_percentage=100
scene.render.film_transparent=True
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.view_settings.view_transform='Standard'
scene.view_settings.look='None'
scene.view_settings.exposure=-.42
world=scene.world=bpy.data.worlds.new("Ambient")
if not world.node_tree:
    world.use_nodes=True
world.node_tree.nodes.get('Background').inputs['Color'].default_value=(.90,.94,1,1)
world.node_tree.nodes.get('Background').inputs['Strength'].default_value=.73


def material(rgb,metal=0,alpha=1):
    mat=bpy.data.materials.new(rgb)
    if not mat.node_tree:
        mat.use_nodes=True
    shader=mat.node_tree.nodes.get('Principled BSDF')
    color=tuple((v/255)**2.2 for v in bytes.fromhex(rgb))
    shader.inputs['Base Color'].default_value=(*color,1)
    shader.inputs['Roughness'].default_value=.48
    shader.inputs['Metallic'].default_value=metal
    shader.inputs['Alpha'].default_value=alpha
    return mat


pavement=material("657687")
kerb=material("D7DEE1")
white=material("F9FAF5")
steel=material("4C687C",.33)
rail=material("A6C1CE",.22)
glass=material("18374C",.21)
tyre=material("152433")
blue=material("207BB9",.1)
orange=material("FA8F42",.1)
red=material("CC4430")
grass=material("8DA88D")
shrubs=[material(i) for i in ("507F75","799B79","416F65")]
teal=material("34C5B2")
cone=material("2CDBC0",alpha=.21)


def finish(o,name,m,b=.0):
    o.name=name
    o.data.materials.append(m)
    if b:
        mod=o.modifiers.new('Rounded edges','BEVEL')
        mod.width=b
        mod.segments=4
        mod.harden_normals=True
        o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    return o


def block(name,x,y,z,l,w,h,m,b=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x,y,z))
    o=bpy.context.object
    o.dimensions=(l,w,h)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return finish(o,name,m,b)


def rod(name,a,b,r,m,r2=None):
    u,v=Vector(a),Vector(b)
    bpy.ops.mesh.primitive_cone_add(vertices=24,radius1=r,radius2=r if r2 is None else r2,
                                    depth=(v-u).length,location=(u+v)/2)
    o=bpy.context.object
    o.rotation_euler=(v-u).to_track_quat('Z','Y').to_euler()
    return finish(o,name,m)


def polygon(name,verts,faces,m,b=0):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces)
    mesh.update()
    o=bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(o)
    return finish(o,name,m,b)


def arrow(x,y,d):
    points=[(-1.65,.15),(.31,.15),(.31,.56),(1.68,0),(.31,-.56),(.31,-.15),(-1.65,-.15)]
    polygon('Lane direction',[(x+d*u,y+v,.022) for u,v in points],[tuple(range(7))],white)


def car(x,y,d,paint,van=False):
    def part(name,a,b,z,l,w,h,m,e):
        return block(name,x+d*a,y+b,z,l,w,h,m,e)
    part("Body",0,0,.68,4.45,1.88,.85,paint,.23)
    part("Skirt",0,0,.37,4.2,1.91,.16,tyre,.07)
    if van:
        part("Cargo",-0.87,0,1.38,2.77,1.92,1.95,white,.09)
        part("Cab",.97,0,1.31,1.29,1.82,.94,glass,.15)
        part("Cab roof",.91,0,1.8,1.35,1.89,.15,paint,.06)
    else:
        verts=[(x+d*a,y+b,z) for z,front,rear,w in [(1,1.4,-1.76,.85),(1.61,.56,-1.24,.72)]
               for a,b in ((front,w),(rear,w),(rear,-w),(front,-w))]
        polygon("Windows",verts,[(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7)],glass,.065)
        part("Painted roof",-.35,0,1.62,1.9,1.52,.115,paint,.06)
        for j in (-1,1):
            rod("B pillar",(x-.32*d,y+.84*j,1.02),(x-.32*d,y+.72*j,1.62),.045,paint)
    for side in (-1,1):
        for a in (-1.36,1.36):
            rod("Tyre",(x+a,y+side*.76,.352),(x+a,y+side*.99,.352),.345,tyre)
            rod("Rim",(x+a,y+side*.99,.352),(x+a,y+side*1.01,.352),.195,rail)
        part("Headlight",2.17,side*.584,.83,.12,.45,.17,white,.04)
        part("Taillight",-2.17,side*.635,.85,.1,.38,.18,red,.035)
        part("Mirror",.65,side*.98,1.14,.32,.19,.13,paint,.065)
    part("Licence plate",-2.225,0,.60,.03,.43,.15,orange,.01)


block("Foundation",0,0,-.37,26,17.2,.64,kerb,.19)
block("Carriageways",0,0,-.12,25.96,16.74,.24,pavement,.07)
block("Dividing kerb",0,0,.12,26,1.93,.36,kerb,.085)
block("Planted median",0,0,.27,25.97,1.56,.09,grass)
for i in range(22):
    x=-12.4+1.18*i
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=.65,location=(x,.1*math.cos(i),.46))
    o=finish(bpy.context.object,"Shrub",shrubs[i%3])
    o.scale=(1.05,.87,.56+.13*math.sin(i))
for side in (-1,1):
    for y in (1.29,7.79):
        block("Edge line",0,side*y,.012,25.9,.11,.02,white)
    for x in range(-12,13,4):
        block("Broken lane marking",x,side*4.54,.012,1.85,.12,.02,white)
    block("Roadside kerb",0,side*8.25,.05,25.97,.47,.22,kerb,.035)
    for x in range(-12,13,2):
        block("Guardrail post",x,side*8.13,.42,.13,.13,.75,steel)
    block("Guardrail",0,side*8.13,.72,25.75,.13,.22,rail,.034)
    arrow(side*5.6,side*2.95,-side)
    arrow(-side*8.7,side*6.12,-side)
    for y in (2.92,6.15):
        block("Detection area",side*1.75,y*side,.027,1.5,3.14,.026,teal)
        t=(.12*side,side*y,5.95)
        b=[(side*1.75+i*.75,side*y+j*1.53,.055) for i,j in ((-1,-1),(-1,1),(1,1),(1,-1))]
        o=polygon("Field of view",[t]+b,[(0,1,2),(0,2,3),(0,3,4),(0,4,1)],cone)
        o.visible_shadow=False
    block("Foundation shoe",0,side*8.23,.32,1.2,.88,.55,kerb,.075)
    block("Portal upright",0,side*8.23,3.68,.48,.44,6.58,steel,.034)
    block("Column cap",0,side*8.23,7.09,.68,.68,.19,rail,.036)
for xx in (-.32,.32):
    for z in (6.15,7.03):
        block("Horizontal chord",xx,0,z,.135,16.65,.15,steel,.025)
    for i in range(17):
        y=-8.16+.96*i
        rod("Lattice",(xx,y,6.15 if i%2==0 else 7.03),(xx,y+.96,7.03 if i%2==0 else 6.15),.069,rail)
for y in (-8.2,-6.15,-4.5,-2.92,0,2.92,4.5,6.15,8.2):
    block("Tie",0,y,6.15,.7,.11,.11,steel)
for y in (-6.15,-2.92,2.92,6.15):
    d=1 if y>0 else -1
    block("Camera arm",.21*d,y,6.03,.22,.22,.55,steel)
    cam=block("Sensor",.4*d,y,5.83,1.04,.62,.56,orange,.075)
    cam.rotation_euler[1]=d*.37
    rod("Lens",(.86*d,y,5.66),(1.02*d,y,5.58),.215,glass)
car(-5.9,2.97,-1,blue)
car(9.3,6.15,-1,orange,True)
car(-8.2,-6.12,1,white)
car(6.3,-2.95,1,blue)

def light(location,power,size):
    bpy.ops.object.light_add(type='AREA',location=location)
    o=bpy.context.object
    o.data.energy=power
    o.data.shape='DISK'
    o.data.size=size
    o.rotation_euler=(-Vector(location)).to_track_quat('-Z','Y').to_euler()


light((-7,-9,24),4600,13)
light((16,11,16),2500,10)
bpy.ops.object.camera_add(location=(-19,-42,33))
cam=scene.camera=bpy.context.object
cam.data.type='ORTHO'
cam.data.ortho_scale=32.6
cam.rotation_euler=(Vector((0,0,1.43))-cam.location).to_track_quat('-Z','Y').to_euler()
scene.render.filepath=str(Path(__file__).with_name('gantry.png'))
bpy.ops.render.render(write_still=True)
