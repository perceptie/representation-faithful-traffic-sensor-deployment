"""Blender 5.2 LTS architectural isometric render of a single ALPR gantry spanning
a divided two-carriageway urban arterial (illustration only, not a surveyed installation).
Outputs high-res transparent/white-background PNG for Fig. 1(a).
"""
import math
import os
import bpy
from pathlib import Path
from mathutils import Vector

OUT_PATH = str(Path(__file__).resolve().parent / "fig1a_gantry_blender.png")

# Reset scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# Render engine: Cycles CPU with fast clean denoising
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 30
scene.cycles.use_denoising = True
scene.render.resolution_x = 1800
scene.render.resolution_y = 1200
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"

# Clean daylight studio world (balanced so concrete & median stay richly shaded)
world = bpy.data.worlds.new("StudioWorld")
scene.world = world
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.98, 0.99, 1.0, 1.0)
    bg.inputs[1].default_value = 0.50

# View transform: Standard (accurate sRGB colors on white paper)
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = -0.15


def make_mat(name, rgba, roughness=0.55, metallic=0.0, alpha=1.0, emission=0.0):
    mat = bpy.data.materials.new(name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
    if emission > 0.0 and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = rgba
        bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def add_box(name, loc, scale, mat, rot=(0, 0, 0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(mat)
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    return obj


def add_cyl(name, loc, radius, depth, mat, rot=(0, 0, 0), verts=24):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(mat)
    return obj


# Unified paper semantic materials (tuned for crisp sRGB contrast on white print)
mat_base_slab = make_mat("BaseSlab", (0.76, 0.79, 0.82, 1.0), roughness=0.88)
mat_asphalt = make_mat("Asphalt", (0.11, 0.16, 0.21, 1.0), roughness=0.84)
mat_median_grass = make_mat("MedianVerge", (0.23, 0.40, 0.35, 1.0), roughness=0.92)
mat_concrete = make_mat("Concrete", (0.58, 0.61, 0.64, 1.0), roughness=0.72)
mat_barrier_top = make_mat("BarrierCap", (0.68, 0.71, 0.74, 1.0), roughness=0.68)
mat_steel = make_mat("Steel", (0.52, 0.56, 0.61, 1.0), roughness=0.32, metallic=0.62)
mat_dark_steel = make_mat("DarkSteel", (0.16, 0.20, 0.24, 1.0), roughness=0.38, metallic=0.55)
mat_white_line = make_mat("WhiteLine", (0.94, 0.96, 0.98, 1.0), roughness=0.45, emission=0.10)
mat_navy = make_mat("NavyPort", (0.045, 0.175, 0.295, 1.0), roughness=0.32, emission=0.06)  # deep #1B4F72
mat_navy_beam = make_mat("NavyBeam", (0.010, 0.490, 0.580, 1.0), roughness=0.4, alpha=0.22, emission=0.12)
mat_navy_zone = make_mat("NavyZone", (0.012, 0.440, 0.550, 1.0), roughness=0.45, alpha=0.48, emission=0.14)
mat_car1 = make_mat("CarBody1", (0.82, 0.85, 0.88, 1.0), roughness=0.32, metallic=0.12)
mat_car2 = make_mat("CarBody2", (0.86, 0.32, 0.09, 1.0), roughness=0.32, metallic=0.18)
mat_glass = make_mat("CarGlass", (0.10, 0.14, 0.18, 1.0), roughness=0.12, metallic=0.2)
mat_tire = make_mat("Tire", (0.06, 0.07, 0.08, 1.0), roughness=0.85)
mat_cabinet = make_mat("Cabinet", (0.045, 0.175, 0.295, 1.0), roughness=0.40, metallic=0.22)

# Coordinate system (in meters, matching real Zuiderzeeweg / S115 9.869 m port separation!):
L = 30.0
# Architectural roadbed plinth
add_box("Plinth", (0, 0, -0.35), (L, 21.0, 0.70), mat_base_slab, bevel=0.06)

# Two opposing asphalt carriageways
add_box("RoadNorth", (0, 4.935, 0.02), (L, 6.6, 0.06), mat_asphalt)
add_box("RoadSouth", (0, -4.935, 0.02), (L, 6.6, 0.06), mat_asphalt)

# Central raised median verge + Jersey concrete barrier (physically blocks cross-median transfer!)
add_box("MedianVerge", (0, 0, 0.10), (L, 3.24, 0.20), mat_median_grass)
add_box("CurbNorth", (0, 1.56, 0.14), (L, 0.16, 0.26), mat_concrete)
add_box("CurbSouth", (0, -1.56, 0.14), (L, 0.16, 0.26), mat_concrete)
add_box("BarrierBase", (0, 0, 0.30), (L, 0.86, 0.26), mat_concrete)
add_box("BarrierTop", (0, 0, 0.68), (L, 0.34, 0.68), mat_barrier_top, bevel=0.05)

# Crisp white road edge lines and dashed lane dividers
for y_edge in [1.80, 8.07, -1.80, -8.07]:
    add_box(f"Edge_{y_edge:.2f}", (0, y_edge, 0.055), (L - 0.6, 0.14, 0.015), mat_white_line)

for y_mid in [4.935, -4.935]:
    for x in range(-12, 13, 4):
        add_box(f"Dash_{y_mid:.1f}_{x}", (x, y_mid, 0.055), (1.9, 0.13, 0.015), mat_white_line)

# Road-surface directional arrows (opposing 180 deg flows!)
def add_road_arrow(x, y, direction=+1):
    # Shaft
    add_box(f"ArrS_{x}_{y:.1f}", (x - direction * 0.7, y, 0.058), (2.2, 0.26, 0.015), mat_white_line)
    # Two angled wings forming clean chevron head
    for sgn in (-1, 1):
        add_box(
            f"ArrW_{x}_{y:.1f}_{sgn}",
            (x + direction * 0.45, y + sgn * 0.36, 0.058),
            (1.15, 0.24, 0.015),
            mat_white_line,
            rot=(0, 0, direction * sgn * (-0.58)),
        )

for ax in [-11.5, 11.5]:
    add_road_arrow(ax, 6.55, direction=-1)   # Upper carriageway: moving -X
    add_road_arrow(ax, 3.30, direction=-1)
    add_road_arrow(ax, -3.30, direction=+1)  # Lower carriageway: moving +X
    add_road_arrow(ax, -6.55, direction=+1)

# Overhead ALPR/ANPR Steel Gantry spanning BOTH carriageways at X = 0
gx = 0.0
py_pos = 9.35
g_height = 6.2
# Footings + vertical steel columns
for sgn in (-1, 1):
    y_col = sgn * py_pos
    add_box(f"Footing_{sgn}", (gx, y_col, 0.28), (1.15, 1.15, 0.56), mat_concrete, bevel=0.04)
    add_cyl(f"ColFront_{sgn}", (gx - 0.24, y_col, g_height / 2 + 0.3), 0.13, g_height, mat_steel)
    add_cyl(f"ColBack_{sgn}", (gx + 0.24, y_col, g_height / 2 + 0.3), 0.13, g_height, mat_steel)
    for z_rung in [1.5, 3.0, 4.5, 5.8]:
        add_box(f"ColBr_{sgn}_{z_rung}", (gx, y_col, z_rung), (0.55, 0.12, 0.10), mat_steel)

# Horizontal overhead truss spanning Y from -9.45 to +9.45
span = py_pos * 2 + 0.5
for (dx, dz) in [(-0.24, g_height - 0.1), (0.24, g_height - 0.1), (-0.24, g_height + 0.72), (0.24, g_height + 0.72)]:
    add_box(f"Chord_{dx}_{dz:.1f}", (gx + dx, 0, dz), (0.14, span, 0.14), mat_steel)

# Truss verticals & diagonals
for yi in range(-9, 10, 2):
    for dx in (-0.24, 0.24):
        add_box(f"Post_{yi}_{dx}", (gx + dx, yi, g_height + 0.31), (0.09, 0.09, 0.82), mat_steel)
    if yi < 9:
        for dx in (-0.24, 0.24):
            add_box(f"Diag_{yi}_{dx}", (gx + dx, yi + 1.0, g_height + 0.31), (0.07, 2.15, 0.07), mat_steel, rot=(0.38, 0, 0))

# Single shared roadside controller cabinet (visualizing ONE purchase decision / ONE site!)
add_box("ControllerPlinth", (gx + 1.35, -py_pos + 0.1, 0.18), (0.95, 0.85, 0.36), mat_concrete)
add_box("ControllerCabinet", (gx + 1.35, -py_pos + 0.1, 1.05), (0.78, 0.65, 1.45), mat_cabinet, bevel=0.03)
add_box("CabinetCap", (gx + 1.35, -py_pos + 0.1, 1.80), (0.84, 0.71, 0.08), mat_steel)

# Dual ALPR/ANPR camera pods + detection zones on BOTH carriageways (the 2 ports!)
for idx, (yc, aim_dir) in enumerate([(4.935, -1), (-4.935, 1)]):
    # Mounting bracket & sleek navy sensor housing
    add_box(f"CamMount_{idx}", (gx - aim_dir * 0.35, yc, g_height - 0.38), (0.55, 0.35, 0.50), mat_dark_steel)
    add_box(f"CamPod_{idx}", (gx - aim_dir * 0.62, yc, g_height - 0.58), (0.85, 1.20, 0.42), mat_navy, bevel=0.04)
    # Lens barrels
    for dy in (-0.32, 0.32):
        add_cyl(f"Lens_{idx}_{dy:.1f}", (gx - aim_dir * 1.05, yc + dy, g_height - 0.64), 0.11, 0.28, mat_dark_steel, rot=(0, math.pi / 2 + aim_dir * 0.35, 0))

    # Translucent detection footprint strip on road surface (Port p1 / Port p2)
    zx = gx - aim_dir * 2.8
    add_box(f"PortZone_{idx}", (zx, yc, 0.062), (3.6, 5.9, 0.018), mat_navy_zone)
    # Crisp navy border bars around port zone
    for sx in (-1.8, 1.8):
        add_box(f"ZoneEdgeX_{idx}_{sx}", (zx + sx, yc, 0.072), (0.14, 6.0, 0.025), mat_navy)
    for sy in (-2.95, 2.95):
        add_box(f"ZoneEdgeY_{idx}_{sy}", (zx, yc + sy, 0.072), (3.7, 0.14, 0.025), mat_navy)

    # Translucent camera frustum pyramid from camera pod down to road zone
    mesh = bpy.data.meshes.new(f"FrustumMesh_{idx}")
    verts = [
        (gx - aim_dir * 0.75, yc - 0.45, g_height - 0.72),
        (gx - aim_dir * 0.75, yc + 0.45, g_height - 0.72),
        (zx - 1.75, yc - 2.90, 0.08),
        (zx - 1.75, yc + 2.90, 0.08),
        (zx + 1.75, yc + 2.90, 0.08),
        (zx + 1.75, yc - 2.90, 0.08),
    ]
    faces = [
        (0, 2, 5),
        (1, 4, 3),
        (0, 1, 3, 2),
        (0, 5, 4, 1),
    ]
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    fobj = bpy.data.objects.new(f"Frustum_{idx}", mesh)
    bpy.context.collection.objects.link(fobj)
    fobj.data.materials.append(mat_navy_beam)

# Minimalist architectural vehicles (clean engineering silhouettes)
def add_car(name, x, y, direction=+1, body_mat=mat_car1):
    # Main body
    add_box(f"{name}_body", (x, y, 0.56), (4.2, 1.78, 0.66), body_mat, bevel=0.09)
    # Cabin
    add_box(f"{name}_cabin", (x - direction * 0.20, y, 1.08), (2.15, 1.54, 0.52), mat_glass, bevel=0.08)
    add_box(f"{name}_roof", (x - direction * 0.20, y, 1.35), (1.95, 1.48, 0.07), body_mat, bevel=0.03)
    # Wheels
    for wx in (-1.25, 1.25):
        for wy in (-0.84, 0.84):
            add_cyl(f"{name}_w_{wx}_{wy}", (x + wx, y + wy, 0.30), 0.30, 0.24, mat_tire, rot=(math.pi / 2, 0, 0), verts=20)

add_car("CarNorth1", 6.5, 6.55, direction=-1, body_mat=mat_car2)
add_car("CarNorth2", -8.0, 3.30, direction=-1, body_mat=mat_car1)
add_car("CarSouth1", -6.5, -6.55, direction=+1, body_mat=mat_car2)
add_car("CarSouth2", 8.0, -3.30, direction=+1, body_mat=mat_car1)

# Architectural Studio Lighting (balanced sun + gentle fill for crisp 3D depth)
sun_data = bpy.data.lights.new("SunKey", type="SUN")
sun_data.energy = 1.65
sun_data.angle = math.radians(10.0)
sun_obj = bpy.data.objects.new("SunKey", sun_data)
bpy.context.collection.objects.link(sun_obj)
sun_obj.rotation_euler = (math.radians(46), math.radians(16), math.radians(-35))

fill_data = bpy.data.lights.new("FillLight", type="AREA")
fill_data.energy = 380.0
fill_data.size = 24.0
fill_obj = bpy.data.objects.new("FillLight", fill_data)
bpy.context.collection.objects.link(fill_obj)
fill_obj.location = (-16.0, 18.0, 20.0)
direction_vec = Vector((0, 0, 2)) - fill_obj.location
fill_obj.rotation_euler = direction_vec.to_track_quat("-Z", "Y").to_euler()

# Orthographic Architectural Isometric Camera (wide panoramic framing, generous white margins!)
cam_data = bpy.data.cameras.new("IsoCam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = 39.0
cam_obj = bpy.data.objects.new("IsoCam", cam_data)
bpy.context.collection.objects.link(cam_obj)
scene.camera = cam_obj

cam_obj.location = Vector((12.0, -42.0, 39.0))
target = Vector((0.0, 0.0, 0.55))
cam_obj.rotation_euler = (target - cam_obj.location).to_track_quat("-Z", "Y").to_euler()

scene.render.filepath = OUT_PATH
bpy.ops.render.render(write_still=True)
print("RENDERED:", OUT_PATH)
