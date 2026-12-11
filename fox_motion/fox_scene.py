"""
روباه حیله گر — The Cunning Fox
A 30 second, fully animated 3D motion graphic built and rendered with Blender (bpy).

Usage:
    python3 fox_scene.py build  /tmp/fox.blend              # build scene + bake animation
    python3 fox_scene.py render /tmp/fox.blend OUT_DIR [START END] [SAMPLES]
    python3 fox_scene.py still  /tmp/fox.blend FRAME OUT.png [SAMPLES]

Every element is procedural 3D geometry. No image textures or still images are used.
"""
import math
import random
import sys

import bpy
import bmesh
from mathutils import Vector, Euler, Matrix

FPS = 24
SECONDS = 30
N_FRAMES = FPS * SECONDS
RES = (960, 540)  # rendered size; the encoder upscales to 1280x720 (CPU render budget)
FONT_PATH = "/tmp/fonts/vz/fonts/ttf/Vazirmatn-Black.ttf"
TITLE_FA = "روباه حیله گر"
TITLE_EN = "THE CUNNING FOX"

SUN_DIR = Vector((0.24, 1.0, 0.34)).normalized()  # direction toward the sun (low, golden hour)
P0 = Vector((5.0, -0.65, 0))      # fox hides behind the bush, then rises to peek
PCURVE = Vector((4.75, -1.85, 0))  # bezier control point of the walk around the bush
PPEEK = P0
PDEAD = Vector((0.3, 0.2, 0))     # fox plays dead here
PLAND = Vector((-0.95, 1.15, 0))  # fox lands after pounce
TREE = Vector((-4.6, 3.0, 0))
YAW_PEEK = math.atan2(3.0 - P0.y, -2.65 - P0.x)
FIN_CAM = PLAND + Vector((-1.95, -1.22, 0.35))
FIN_YAW = math.radians(50)
FIN_TGT = FIN_CAM + Vector((10 * math.cos(FIN_YAW), 10 * math.sin(FIN_YAW), 10 * math.tan(math.radians(12))))
YAW_DEAD = math.atan2((PDEAD - PCURVE).y, (PDEAD - PCURVE).x) % (2 * math.pi)
BRANCH_Z = 2.3

R = random.Random(7)
WALK_TABLE = None
WALK_LEN = 0.0

# ----------------------------------------------------------------------------- math helpers

def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smooth(a, b, x):
    t = clamp((x - a) / (b - a)) if b != a else (1.0 if x >= b else 0.0)
    return t * t * (3 - 2 * t)


def ease_out_back(x, s=1.70158):
    x = clamp(x) - 1
    return x * x * ((s + 1) * x + s) + 1


def lerp(a, b, t):
    return a + (b - a) * t


def vlerp(a, b, t):
    return a.lerp(b, t)


def rad(d):
    return math.radians(d)


def bezier_len_table(n=400):
    pts = [bezier(P0, PCURVE, PDEAD, i / n) for i in range(n + 1)]
    acc = [0.0]
    for a, b in zip(pts, pts[1:]):
        acc.append(acc[-1] + (b - a).length)
    return acc


def walk_param(dist):
    acc = WALK_TABLE
    n = len(acc) - 1
    for i in range(n):
        if acc[i + 1] >= dist:
            return (i + (dist - acc[i]) / max(1e-9, acc[i + 1] - acc[i])) / n
    return 1.0


def yaw_to(src, dst):
    d = dst - src
    return math.atan2(d.y, d.x)


def bezier(p0, p1, p2, t):
    return p0 * ((1 - t) ** 2) + p1 * (2 * (1 - t) * t) + p2 * (t * t)


def wobble(t, seed, amp):
    return (amp * math.sin(1.31 * t + seed) + amp * 0.6 * math.sin(2.73 * t + 2 * seed)
            + amp * 0.3 * math.sin(5.1 * t + 3 * seed))


def ground_h(x, y):
    r = math.hypot(x, y)
    w = smooth(11.0, 20.0, r)
    return w * (1.6 * math.sin(0.13 * x + 0.5) * math.cos(0.11 * y) + 0.8 * math.sin(0.27 * x + 0.21 * y + 1.3)
                + 0.35 * math.sin(0.5 * x - 0.4 * y) + 1.2)

# ----------------------------------------------------------------------------- scene helpers

def link(o, coll=None):
    (coll or bpy.context.scene.collection).objects.link(o)
    return o


def empty(name, loc=(0, 0, 0), parent=None, rot=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    o.empty_display_size = 0.1
    link(o)
    o.parent = parent
    o.location = loc
    o.rotation_euler = rot
    return o


def finish(o, name, mat, parent, smooth_shade=True):
    o.name = name
    if smooth_shade:
        for p in o.data.polygons:
            p.use_smooth = True
    if mat:
        o.data.materials.append(mat)
    if parent:
        o.parent = parent
    return o


def _active():
    return bpy.context.view_layer.objects.active


def sphere(name, loc=(0, 0, 0), scale=(1, 1, 1), mat=None, parent=None, seg=40, ring=20, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=ring, radius=1.0)
    o = finish(_active(), name, mat, parent)
    o.location, o.scale, o.rotation_euler = loc, scale, rot
    return o


def cone(name, r1, r2, depth, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), mat=None, parent=None, verts=32):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth)
    o = finish(_active(), name, mat, parent)
    o.location, o.rotation_euler, o.scale = loc, rot, scale
    return o


def hemisphere(name, r, mat, parent):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=r)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -1e-4], context='VERTS')
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = link(bpy.data.objects.new(name, me))
    return finish(o, name, mat, parent)


def smile(name, pts, mat, parent):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = 0.0045
    cu.bevel_resolution = 2
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = 'AUTO'
    o = link(bpy.data.objects.new(name, cu))
    o.data.materials.append(mat)
    o.parent = parent
    return o


def blob_mesh(name, radius, subdiv, noise_amp, seed, squash=1.0):
    """Organic displaced icosphere (foliage / rocks / bushes)."""
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    rr = random.Random(seed)
    ph = [rr.uniform(0, 6.28) for _ in range(6)]
    for v in bm.verts:
        n = v.co.normalized()
        d = (math.sin(3.1 * n.x + ph[0]) * math.sin(2.7 * n.y + ph[1]) * math.sin(3.3 * n.z + ph[2])
             + 0.5 * math.sin(7.3 * n.x + ph[3]) * math.sin(6.9 * n.y + ph[4]) * math.sin(7.7 * n.z + ph[5]))
        v.co = n * radius * (1 + noise_amp * d)
        v.co.z *= squash
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me

# ----------------------------------------------------------------------------- materials

def principled(name, color, rough=0.5, metal=0.0, sheen=0.0, coat=0.0, emit=None, emit_strength=0.0,
               sss=0.0, bump=None, color2=None, noise_scale=8.0, trans=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Sheen Weight"].default_value = sheen
    b.inputs["Sheen Tint"].default_value = (1, 0.9, 0.8, 1)
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Subsurface Weight"].default_value = sss
    b.inputs["Transmission Weight"].default_value = trans
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    if color2 is not None:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = noise_scale
        nz.inputs["Detail"].default_value = 6
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = (*color, 1)
        ramp.color_ramp.elements[1].color = (*color2, 1)
        ramp.color_ramp.elements[0].position = 0.35
        ramp.color_ramp.elements[1].position = 0.7
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    if bump:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (bump[1], bump[1], bump[1] * bump[2])
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 1.0
        nz.inputs["Detail"].default_value = 8
        bn = nt.nodes.new("ShaderNodeBump")
        bn.inputs["Strength"].default_value = bump[0]
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], bn.inputs["Height"])
        nt.links.new(bn.outputs["Normal"], b.inputs["Normal"])
    return m


def emission_mat(name, color, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1)
    e.inputs["Strength"].default_value = strength
    nt.links.new(e.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    return m


def make_materials():
    M = {}
    fur = (0.12, 70.0, 0.35)  # bump: strength, scale, z-stretch
    M["fox"] = principled("FoxFur", (0.85, 0.27, 0.035), rough=0.62, sheen=0.6, sss=0.05, bump=fur,
                          color2=(0.62, 0.15, 0.02), noise_scale=6)
    M["fox_white"] = principled("FoxWhite", (0.93, 0.89, 0.82), rough=0.7, sheen=0.7, bump=fur)
    M["fox_dark"] = principled("FoxDark", (0.035, 0.022, 0.018), rough=0.55, sheen=0.4, bump=fur)
    M["nose"] = principled("Nose", (0.01, 0.01, 0.01), rough=0.15, coat=0.6)
    M["eye"] = principled("FoxEye", (0.95, 0.55, 0.05), rough=0.05, coat=1.0, emit=(1, 0.5, 0.05),
                          emit_strength=0.25)
    M["pupil"] = principled("Pupil", (0.0, 0.0, 0.0), rough=0.05, coat=1.0)
    M["bird_eye"] = principled("BirdEye", (0.0, 0.0, 0.0), rough=0.05, coat=1.0)
    M["beak"] = principled("Beak", (1.0, 0.55, 0.05), rough=0.35)
    M["bark"] = principled("Bark", (0.16, 0.09, 0.05), rough=0.9, bump=(0.6, 6.0, 0.15),
                           color2=(0.08, 0.05, 0.03), noise_scale=4)
    M["leaf"] = principled("Leaf", (0.12, 0.32, 0.05), rough=0.75, sss=0.1, bump=(0.4, 9.0, 1.0),
                           color2=(0.35, 0.45, 0.06), noise_scale=1.5)
    M["pine"] = principled("Pine", (0.04, 0.17, 0.07), rough=0.8, bump=(0.5, 7.0, 1.0),
                           color2=(0.09, 0.25, 0.08), noise_scale=2)
    M["bush"] = principled("Bush", (0.07, 0.25, 0.05), rough=0.8, bump=(0.5, 12.0, 1.0),
                           color2=(0.2, 0.38, 0.06), noise_scale=3)
    M["rock"] = principled("Rock", (0.32, 0.30, 0.28), rough=0.85, bump=(0.4, 5.0, 1.0),
                           color2=(0.18, 0.18, 0.17), noise_scale=3)
    M["ground"] = principled("Ground", (0.12, 0.25, 0.04), rough=0.95, bump=(0.25, 3.0, 1.0),
                             color2=(0.28, 0.30, 0.07), noise_scale=0.25)
    M["gold"] = principled("TitleGold", (1.0, 0.66, 0.18), rough=0.22, metal=1.0, emit=(1.0, 0.45, 0.1),
                           emit_strength=0.6)
    M["title_en"] = principled("TitleWhite", (1, 0.95, 0.88), rough=0.3, emit=(1, 0.85, 0.6), emit_strength=1.6)
    M["mote"] = emission_mat("Mote", (1.0, 0.8, 0.4), 18.0)
    M["stem"] = principled("Stem", (0.1, 0.3, 0.05), rough=0.7)
    for n, c in [("fl_white", (0.95, 0.95, 0.9)), ("fl_yellow", (1.0, 0.8, 0.1)), ("fl_pink", (1.0, 0.35, 0.55)),
                 ("fl_purple", (0.55, 0.3, 0.95))]:
        M[n] = principled(n, c, rough=0.5, sss=0.2)
    # grass hair: dark root -> light tip
    g = bpy.data.materials.new("Grass")
    g.use_nodes = True
    nt = g.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.6
    hi = nt.nodes.new("ShaderNodeHairInfo")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.03, 0.09, 0.01, 1)
    ramp.color_ramp.elements[1].color = (0.42, 0.55, 0.10, 1)
    nt.links.new(hi.outputs["Intercept"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    M["grass"] = g
    return M

# ----------------------------------------------------------------------------- world, light, compositor

def build_world():
    w = bpy.data.worlds.new("Sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.45, 0.22, 0.14, 1)
    cr.elements[1].position = 0.78
    cr.elements[1].color = (0.03, 0.09, 0.32, 1)
    e = cr.elements.new(0.5)
    e.color = (1.0, 0.42, 0.12, 1)
    e = cr.elements.new(0.555)
    e.color = (0.98, 0.36, 0.22, 1)
    e = cr.elements.new(0.64)
    e.color = (0.32, 0.28, 0.58, 1)
    mr = nt.nodes.new("ShaderNodeMapRange")  # z in [-1,1] -> [0,1]
    mr.inputs["From Min"].default_value = -1
    mr.inputs["From Max"].default_value = 1
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    # sun glow
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = 'DOT_PRODUCT'
    dot.inputs[1].default_value = SUN_DIR
    nt.links.new(tc.outputs["Generated"], dot.inputs[0])
    halo = nt.nodes.new("ShaderNodeMapRange")
    halo.inputs["From Min"].default_value = 0.75
    halo.inputs["From Max"].default_value = 1.0
    nt.links.new(dot.outputs["Value"], halo.inputs["Value"])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = 'POWER'
    pw.inputs[1].default_value = 4.0
    nt.links.new(halo.outputs["Result"], pw.inputs[0])
    disc = nt.nodes.new("ShaderNodeMapRange")
    disc.inputs["From Min"].default_value = 0.9985
    disc.inputs["From Max"].default_value = 0.9992
    nt.links.new(dot.outputs["Value"], disc.inputs["Value"])
    glow = nt.nodes.new("ShaderNodeMath")
    glow.operation = 'MULTIPLY_ADD'
    glow.inputs[1].default_value = 3.0
    nt.links.new(pw.outputs[0], glow.inputs[0])
    disc_m = nt.nodes.new("ShaderNodeMath")
    disc_m.operation = 'MULTIPLY'
    disc_m.inputs[1].default_value = 40.0
    nt.links.new(disc.outputs["Result"], disc_m.inputs[0])
    nt.links.new(disc_m.outputs[0], glow.inputs[2])
    sun_col = nt.nodes.new("ShaderNodeMix")
    sun_col.data_type = 'RGBA'
    sun_col.blend_type = 'ADD'
    sun_col.inputs["B"].default_value = (1.0, 0.62, 0.28, 1)
    nt.links.new(glow.outputs[0], sun_col.inputs["Factor"])
    # soft clouds
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.2
    nz.inputs["Detail"].default_value = 8
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 4.0)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    cl = nt.nodes.new("ShaderNodeMapRange")
    cl.inputs["From Min"].default_value = 0.52
    cl.inputs["From Max"].default_value = 0.75
    cl.inputs["To Max"].default_value = 0.55
    nt.links.new(nz.outputs["Fac"], cl.inputs["Value"])
    band = nt.nodes.new("ShaderNodeMapRange")
    band.inputs["From Min"].default_value = 0.02
    band.inputs["From Max"].default_value = 0.2
    nt.links.new(sep.outputs["Z"], band.inputs["Value"])
    cmul = nt.nodes.new("ShaderNodeMath")
    cmul.operation = 'MULTIPLY'
    nt.links.new(cl.outputs["Result"], cmul.inputs[0])
    nt.links.new(band.outputs["Result"], cmul.inputs[1])
    cmix = nt.nodes.new("ShaderNodeMix")
    cmix.data_type = 'RGBA'
    cmix.inputs["B"].default_value = (1.0, 0.72, 0.55, 1)
    nt.links.new(cmul.outputs[0], cmix.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], cmix.inputs["A"])
    nt.links.new(cmix.outputs["Result"], sun_col.inputs["A"])
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.4
    nt.links.new(sun_col.outputs["Result"], bg.inputs["Color"])
    out_node = out
    nt.links.new(bg.outputs[0], out_node.inputs["Surface"])
    w.mist_settings.start = 6
    w.mist_settings.depth = 45
    w.mist_settings.falloff = 'QUADRATIC'

    sun = bpy.data.lights.new("Sun", 'SUN')
    sun.energy = 5.0
    sun.color = (1.0, 0.76, 0.5)
    sun.angle = rad(1.5)
    so = link(bpy.data.objects.new("Sun", sun))
    so.rotation_euler = SUN_DIR.to_track_quat('Z', 'Y').to_euler()
    # cool sky fill from the opposite side
    fill = bpy.data.lights.new("Fill", 'SUN')
    fill.energy = 0.5
    fill.color = (0.55, 0.65, 1.0)
    fill.angle = rad(20)
    fo = link(bpy.data.objects.new("Fill", fill))
    fo.rotation_euler = Vector((-0.5, -1.0, 0.8)).normalized().to_track_quat('Z', 'Y').to_euler()


def build_compositor():
    s = bpy.context.scene
    s.view_layers[0].use_pass_mist = True
    s.use_nodes = True
    nt = s.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    fog = nt.nodes.new("CompositorNodeMixRGB")
    fog.blend_type = 'MIX'
    fog.inputs[2].default_value = (0.95, 0.62, 0.42, 1)
    fm = nt.nodes.new("CompositorNodeMath")
    fm.operation = 'MULTIPLY'
    fm.inputs[1].default_value = 0.4
    nt.links.new(rl.outputs["Mist"], fm.inputs[0])
    nt.links.new(fm.outputs[0], fog.inputs[0])
    nt.links.new(rl.outputs["Image"], fog.inputs[1])
    glare = nt.nodes.new("CompositorNodeGlare")
    glare.glare_type = 'FOG_GLOW'
    glare.quality = 'MEDIUM'
    glare.threshold = 0.9
    glare.size = 7
    glare.mix = -0.6
    nt.links.new(fog.outputs[0], glare.inputs[0])
    lens = nt.nodes.new("CompositorNodeLensdist")
    lens.inputs["Dispersion"].default_value = 0.012
    lens.inputs["Distortion"].default_value = -0.01
    nt.links.new(glare.outputs[0], lens.inputs[0])
    # vignette
    mask = nt.nodes.new("CompositorNodeEllipseMask")
    mask.width = 1.05
    mask.height = 0.95
    blur = nt.nodes.new("CompositorNodeBlur")
    blur.size_x = 260
    blur.size_y = 260
    nt.links.new(mask.outputs[0], blur.inputs[0])
    vm = nt.nodes.new("CompositorNodeMath")
    vm.operation = 'MULTIPLY_ADD'
    vm.inputs[1].default_value = 0.45
    vm.inputs[2].default_value = 0.55
    nt.links.new(blur.outputs[0], vm.inputs[0])
    mul = nt.nodes.new("CompositorNodeMixRGB")
    mul.blend_type = 'MULTIPLY'
    nt.links.new(vm.outputs[0], mul.inputs[0])
    mul.inputs[0].default_value = 1
    nt.links.new(lens.outputs[0], mul.inputs[1])
    nt.links.new(vm.outputs[0], mul.inputs[2])
    mul2 = nt.nodes.new("CompositorNodeMixRGB")  # use mul output via factor 1
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(mul.outputs[0], comp.inputs[0])
    nt.nodes.remove(mul2)
    # mask is resolution-relative: make sure blur works in relative space
    blur.use_relative = True
    blur.factor_x = 25
    blur.factor_y = 25

# ----------------------------------------------------------------------------- environment

def build_ground(M):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=180, y_subdivisions=180, size=140)
    g = _active()
    g.name = "Ground"
    vg = g.vertex_groups.new(name="grass")
    for v in g.data.vertices:
        v.co.z = ground_h(v.co.x, v.co.y)
        r = math.hypot(v.co.x, v.co.y)
        wgt = 1.0 - smooth(9.0, 14.0, r)
        dd = math.hypot(v.co.x - PDEAD.x, v.co.y - PDEAD.y)
        wgt *= lerp(0.3, 1.0, smooth(0.9, 2.0, dd))
        if wgt > 0:
            vg.add([v.index], wgt, 'REPLACE')
    for p in g.data.polygons:
        p.use_smooth = True
    g.data.materials.append(M["ground"])
    g.data.materials.append(M["grass"])
    ps = g.modifiers.new("Grass", 'PARTICLE_SYSTEM').particle_system
    st = ps.settings
    st.type = 'HAIR'
    st.count = 26000
    st.hair_length = 0.13
    st.use_advanced_hair = True
    st.emit_from = 'FACE'
    st.normal_factor = 0.14
    st.factor_random = 0.035
    st.child_type = 'INTERPOLATED'
    st.child_percent = 1
    st.rendered_child_count = 9
    st.child_parting_factor = 0
    st.roughness_1 = 0.03
    st.roughness_endpoint = 0.04
    st.child_length = 1.0
    if hasattr(st, "length_random"):
        st.length_random = 0.6
    st.radius_scale = 0.006
    st.root_radius = 1.0
    st.tip_radius = 0.0
    st.material_slot = "Grass"
    st.display_step = 2
    st.render_step = 3
    ps.vertex_group_density = "grass"
    ps.vertex_group_length = "grass"
    ps.seed = 3


def make_pine_mesh(idx, M):
    bm = bmesh.new()
    me = bpy.data.meshes.new(f"PineMesh{idx}")
    rr = random.Random(100 + idx)
    h = rr.uniform(6, 9.5)
    # trunk
    bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.25, radius2=0.12, depth=h * 0.5,
                          matrix=Matrix.Translation((0, 0, h * 0.25)))
    n_trunk = len(bm.faces)
    layers = 5
    for k in range(layers):
        z0 = h * (0.25 + 0.15 * k)
        rad_ = (1.0 - k / layers) * rr.uniform(1.6, 2.0) + 0.3
        bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=rad_, radius2=0.0, depth=h * 0.32,
                              matrix=Matrix.Translation((0, 0, z0 + h * 0.16)))
    for i, f in enumerate(bm.faces):
        f.material_index = 0 if i < n_trunk else 1
        f.smooth = i >= n_trunk
    # jitter foliage verts
    for v in bm.verts:
        if v.co.z > h * 0.25:
            v.co.x += rr.uniform(-0.12, 0.12)
            v.co.y += rr.uniform(-0.12, 0.12)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M["bark"])
    me.materials.append(M["pine"])
    return me


def build_forest(M):
    meshes = [make_pine_mesh(i, M) for i in range(4)]
    sun_az = math.atan2(SUN_DIR.y, SUN_DIR.x)
    placed = []
    tries = 0
    while len(placed) < 170 and tries < 6000:
        tries += 1
        r = 9.0 + (R.random() ** 0.8) * 30
        a = R.uniform(0, 2 * math.pi)
        x, y = r * math.cos(a), r * math.sin(a)
        da = abs((a - sun_az + math.pi) % (2 * math.pi) - math.pi)
        if da < rad(17) and r < 34:
            continue  # sun gap: lets the light in and frames the sunset
        if abs(x) < 4.5 and y < -7:
            continue  # flight corridor for the opening camera
        if any((x - px) ** 2 + (y - py) ** 2 < 4.0 for px, py in placed):
            continue
        placed.append((x, y))
        o = link(bpy.data.objects.new(f"Pine{len(placed)}", meshes[R.randrange(4)]))
        o.location = (x, y, ground_h(x, y) - 0.1)
        s = R.uniform(0.75, 1.25)
        o.scale = (s, s, s * R.uniform(0.9, 1.2))
        o.rotation_euler = (0, 0, R.uniform(0, 6.28))


def build_big_tree(M):
    cone("Trunk", 0.5, 0.22, 7.5, loc=(TREE.x, TREE.y, 3.75), mat=M["bark"], verts=24)
    # flare at the base
    cone("TrunkBase", 0.85, 0.4, 0.9, loc=(TREE.x, TREE.y, 0.4), mat=M["bark"], verts=24)
    # perch branch, tip toward +X
    cone("Branch", 0.13, 0.05, 3.3, loc=(TREE.x + 1.65, TREE.y, BRANCH_Z), rot=(0, rad(90), 0), mat=M["bark"])
    cone("Branch2", 0.1, 0.03, 2.2, loc=(TREE.x - 0.9, TREE.y + 0.4, 4.2), rot=(rad(-15), rad(-70), 0),
         mat=M["bark"])
    leaf_blobs = [((0, 0, 7.4), 2.2), ((1.3, 0.4, 6.6), 1.7), ((-1.3, -0.3, 6.5), 1.8), ((0.3, 1.2, 6.2), 1.6),
                  ((-0.4, -1.2, 6.0), 1.5), ((0.6, -0.4, 8.6), 1.4), ((-1.9, 0.6, 4.6), 1.0)]
    for i, (off, r) in enumerate(leaf_blobs):
        me = blob_mesh(f"Leaves{i}", r, 4, 0.22, 30 + i, squash=0.8)
        o = link(bpy.data.objects.new(f"Leaves{i}", me))
        o.location = (TREE.x + off[0], TREE.y + off[1], off[2])
        me.materials.append(M["leaf"])


def build_props(M):
    bushes = [((4.15, -0.3, 0.1), 0.6), ((5.3, 0.55, 0.32), 0.7), ((5.85, -0.9, 0.3), 0.75), ((-6.5, -1.0, 0.3), 0.8), ((-5.2, 5.6, 0.3), 0.9),
              ((6.5, 4.5, 0.3), 1.0), ((-2.5, -6.0, 0.25), 0.7)]
    for i, (p, r) in enumerate(bushes):
        me = blob_mesh(f"Bush{i}", r, 4, 0.25, 200 + i, squash=0.75)
        o = link(bpy.data.objects.new(f"Bush{i}", me))
        o.location = p
        me.materials.append(M["bush"])
    rocks = [((2.6, 2.8, 0.05), 0.45), ((-1.8, -2.4, 0.0), 0.35), ((6.0, -3.0, 0.05), 0.6),
             ((-6.8, 2.0, 0.1), 0.7), ((1.4, -4.5, 0.0), 0.3), ((-3.4, 4.1, 0.02), 0.4)]
    for i, (p, r) in enumerate(rocks):
        me = blob_mesh(f"Rock{i}", r, 3, 0.18, 300 + i, squash=0.6)
        o = link(bpy.data.objects.new(f"Rock{i}", me))
        o.location = p
        o.rotation_euler = (0, 0, R.uniform(0, 6))
        me.materials.append(M["rock"])
    # flowers: 4 variants instanced
    fl_meshes = []
    for k, mn in enumerate(["fl_white", "fl_yellow", "fl_pink", "fl_purple"]):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=False, segments=6, radius1=0.006, radius2=0.004, depth=0.22,
                              matrix=Matrix.Translation((0, 0, 0.11)))
        nst = len(bm.faces)
        for j in range(5):
            a = j * 2 * math.pi / 5
            bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=0.022,
                                      matrix=Matrix.Translation((0.024 * math.cos(a), 0.024 * math.sin(a), 0.225))
                                      @ Matrix.Diagonal((1.2, 1.2, 0.35, 1)))
        bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=0.014,
                                  matrix=Matrix.Translation((0, 0, 0.232)))
        nf = len(bm.faces)
        for i, f in enumerate(bm.faces):
            f.smooth = True
            f.material_index = 0 if i < nst else (1 if i < nf - 48 else 2)
        me = bpy.data.meshes.new(f"Flower{k}")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(M["stem"])
        me.materials.append(M[mn])
        me.materials.append(M["fl_yellow"] if mn != "fl_yellow" else M["fox_dark"])
        fl_meshes.append(me)
    n = 0
    while n < 260:
        r = 1.2 + R.random() * 8
        a = R.uniform(0, 6.28)
        x, y = r * math.cos(a), r * math.sin(a)
        if (Vector((x, y, 0)) - PDEAD).length < 1.6 or (Vector((x, y, 0)) - PLAND).length < 1.0:
            continue
        o = link(bpy.data.objects.new(f"Flower{n}", fl_meshes[R.randrange(4)]))
        s = R.uniform(0.7, 1.4)
        o.location = (x, y, 0)
        o.scale = (s, s, s)
        o.rotation_euler = (R.uniform(-0.15, 0.15), R.uniform(-0.15, 0.15), R.uniform(0, 6))
        n += 1

# ----------------------------------------------------------------------------- characters

class Fox:
    def __init__(self, M):
        self.root = empty("FoxRoot")
        self.body = empty("FoxBody", (0, 0, 0.42), self.root)
        b = self.body
        sphere("Torso", (0, 0, 0), (0.42, 0.2, 0.21), M["fox"], b)
        sphere("Back", (-0.05, 0, 0.06), (0.36, 0.17, 0.16), M["fox"], b)
        sphere("Belly", (0.02, 0, -0.07), (0.33, 0.15, 0.13), M["fox_white"], b)
        sphere("Chest", (0.3, 0, -0.03), (0.19, 0.15, 0.17), M["fox_white"], b)
        sphere("Neck", (0.36, 0, 0.1), (0.15, 0.13, 0.17), M["fox"], b, rot=(0, rad(-30), 0))
        self.head = empty("FoxHead", (0.45, 0, 0.22), b)
        h = self.head
        sphere("Skull", (0.05, 0, 0.03), (0.165, 0.15, 0.14), M["fox"], h)
        sphere("Cheeks", (0.1, 0, -0.035), (0.12, 0.135, 0.08), M["fox_white"], h)
        cone("Snout", 0.075, 0.012, 0.22, loc=(0.22, 0, -0.012), rot=(0, rad(90), 0), scale=(0.72, 1, 1),
             mat=M["fox"], parent=h)
        cone("Jaw", 0.05, 0.01, 0.18, loc=(0.2, 0, -0.045), rot=(0, rad(95), 0), scale=(0.5, 1, 1),
             mat=M["fox_white"], parent=h)
        sphere("Nose", (0.325, 0, -0.005), (0.026, 0.024, 0.02), M["nose"], h)
        self.eyes, self.lids, self.ears = [], [], []
        for s in (1, -1):
            ep = empty(f"EyePivot{s}", (0.155, s * 0.078, 0.06), h, rot=(0, 0, rad(s * 28)))
            sphere(f"Eye{s}", (0, 0, 0), (0.035, 0.035, 0.035), M["eye"], ep)
            sphere(f"Pupil{s}", (0.03, 0, 0), (0.007, 0.011, 0.024), M["pupil"], ep)
            lid = empty(f"LidPivot{s}", (0, 0, 0), ep)
            hm = hemisphere(f"Lid{s}", 0.041, M["fox"], lid)
            smile(f"Smile{s}", [(0.31, s * 0.01, -0.06), (0.24, s * 0.04, -0.066), (0.165, s * 0.066, -0.055),
                                (0.13, s * 0.074, -0.03)], M["nose"], h)
            self.lids.append(lid)
            ear = empty(f"Ear{s}", (0.0, s * 0.085, 0.12), h)
            cone(f"EarOuter{s}", 0.065, 0.004, 0.19, loc=(0, 0, 0.09), scale=(0.45, 1, 1), mat=M["fox"], parent=ear)
            cone(f"EarTip{s}", 0.028, 0.002, 0.07, loc=(0.002, 0, 0.16), scale=(0.5, 1, 1), mat=M["fox_dark"],
                 parent=ear)
            cone(f"EarIn{s}", 0.045, 0.003, 0.13, loc=(0.017, 0, 0.075), scale=(0.25, 1, 1), mat=M["fox_white"],
                 parent=ear)
            self.ears.append(ear)
        self.legs = {}
        for name, lx, s in [("FL", 0.27, 1), ("FR", 0.27, -1), ("HL", -0.26, 1), ("HR", -0.26, -1)]:
            lp = empty(f"Leg{name}", (lx, s * 0.105, -0.05), b)
            thick = 1.25 if name[0] == "H" else 1.0
            sphere(f"Upper{name}", (0, 0, -0.1), (0.065 * thick, 0.06, 0.14), M["fox"], lp)
            sphere(f"Lower{name}", (0, 0, -0.25), (0.042, 0.042, 0.11), M["fox_dark"], lp)
            sphere(f"Paw{name}", (0.025, 0, -0.335), (0.06, 0.045, 0.03), M["fox_dark"], lp)
            self.legs[name] = lp
        self.tail = []
        parent = empty("TailRoot", (-0.38, 0, 0.06), b)
        radii = [0.06, 0.095, 0.12, 0.13, 0.12, 0.09]
        for i, r in enumerate(radii):
            seg = empty(f"Tail{i}", (0 if i == 0 else -0.13, 0, 0), parent)
            m = M["fox_white"] if i == len(radii) - 1 else M["fox"]
            sphere(f"TailMesh{i}", (-0.075, 0, 0), (r * 1.45, r, r), m, seg)
            self.tail.append(seg)
            parent = seg
        self.tail_root = self.tail[0].parent
        # feather prize (appears in the fox's mouth at the end)
        self.feather = empty("FeatherPrize", (0.27, 0.0, -0.06), h, rot=(rad(10), 0, rad(80)))
        sphere("FeatherVane", (0, 0.0, 0), (0.035, 0.13, 0.006), BIRD_MATS[0][0], self.feather)
        sphere("FeatherTip", (0, 0.11, 0), (0.025, 0.04, 0.0065), M["fox_white"], self.feather)
        self.parts = [self.root, self.body, self.head, *self.lids, *self.ears, *self.legs.values(), *self.tail,
                      self.tail_root, self.feather]


BIRD_MATS = []


def bird_materials():
    cols = [((0.03, 0.22, 0.95), (0.9, 0.92, 1.0)), ((0.85, 0.04, 0.03), (0.98, 0.6, 0.45)),
            ((1.0, 0.72, 0.02), (1.0, 0.95, 0.7)), ((0.02, 0.7, 0.62), (0.85, 1.0, 0.95)),
            ((0.6, 0.12, 0.8), (1.0, 0.8, 0.95)), ((0.95, 0.4, 0.05), (1.0, 0.9, 0.75))]
    for i, (c, b) in enumerate(cols):
        BIRD_MATS.append((principled(f"BirdMain{i}", c, rough=0.35, sheen=0.5, coat=0.3, bump=(0.15, 40, 0.3)),
                          principled(f"BirdBelly{i}", b, rough=0.5, sheen=0.6),
                          principled(f"BirdWing{i}", tuple(x * 0.45 for x in c), rough=0.4, sheen=0.4)))


class Bird:
    def __init__(self, name, mi, M, size=1.35):
        main, belly, wingm = BIRD_MATS[mi % len(BIRD_MATS)]
        self.root = empty(name)
        self.size = size
        self.root.scale = (size,) * 3
        self.body = empty(name + "Body", (0, 0, 0.075), self.root)
        b = self.body
        sphere(name + "Torso", (0, 0, 0), (0.088, 0.062, 0.062), main, b, seg=32, ring=16, rot=(0, rad(-12), 0))
        sphere(name + "Breast", (0.025, 0, -0.016), (0.068, 0.052, 0.046), belly, b, seg=32, ring=16)
        self.head = empty(name + "Head", (0.065, 0, 0.045), b)
        sphere(name + "Skull", (0.012, 0, 0.012), (0.047, 0.045, 0.046), main, self.head, seg=32, ring=16)
        cone(name + "Beak", 0.016, 0.001, 0.045, loc=(0.068, 0, 0.004), rot=(0, rad(90), 0), mat=M["beak"],
             parent=self.head, verts=16)
        for s in (1, -1):
            sphere(name + f"Eye{s}", (0.04, s * 0.03, 0.022), (0.0095,) * 3, M["bird_eye"], self.head, seg=16, ring=8)
        self.wings = []
        for s in (1, -1):
            wp = empty(name + f"Wing{s}", (0.0, s * 0.045, 0.028), b)
            sphere(name + f"WingMesh{s}", (-0.025, s * 0.075, 0), (0.065, 0.085, 0.011), wingm, wp, seg=24, ring=12,
                   rot=(0, 0, rad(-s * 18)))
            sphere(name + f"WingTip{s}", (-0.05, s * 0.14, 0), (0.045, 0.05, 0.008), wingm, wp, seg=16, ring=8,
                   rot=(0, 0, rad(-s * 35)))
            self.wings.append(wp)
        self.tailp = empty(name + "TailP", (-0.08, 0, 0.01), b)
        sphere(name + "Tail", (-0.055, 0, 0), (0.07, 0.035, 0.009), wingm, self.tailp, seg=16, ring=8)
        for s in (1, -1):
            cone(name + f"Leg{s}", 0.006, 0.004, 0.05, loc=(0.01, s * 0.02, 0.025), mat=M["beak"], parent=self.root,
                 verts=8)
        self.parts = [self.root, self.body, self.head, *self.wings, self.tailp]

    def pose(self, pos, yaw, pitch=0.0, flap=None, head_pitch=0.0, head_yaw=0.0, head_roll=0.0, tail=0.0,
             body_z=0.075, visible=True):
        s = self.size if visible else 1e-4
        self.root.location = pos
        self.root.rotation_euler = (0, 0, yaw)
        self.root.scale = (s, s, s)
        self.body.location = (0, 0, body_z)
        self.body.rotation_euler = (0, pitch, 0)
        self.head.rotation_euler = (head_roll, head_pitch, head_yaw)
        self.tailp.rotation_euler = (0, tail, 0)
        for wp, sd in zip(self.wings, (1, -1)):
            ang = -sd * rad(82) if flap is None else sd * flap
            twist = 0 if flap is None else rad(8)
            wp.rotation_euler = (ang, twist, 0)


def build_title(M, name, loc, size, rot_z=0.0):
    import arabic_reshaper
    from bidi.algorithm import get_display
    font = bpy.data.fonts.load(FONT_PATH, check_existing=True)
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = get_display(arabic_reshaper.reshape(TITLE_FA))
    cu.font = font
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    cu.size = size
    cu.extrude = 0.09 * size
    cu.bevel_depth = 0.018 * size
    cu.bevel_resolution = 3
    o = link(bpy.data.objects.new(name, cu))
    o.data.materials.append(M["gold"])
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.convert(target='MESH')
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bm.to_mesh(o.data)
    bm.free()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.separate(type='LOOSE')
    bpy.ops.object.mode_set(mode='OBJECT')
    pieces = [x for x in bpy.context.selected_objects]
    bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
    # group dots / small parts with the nearest big glyph so each letter animates as one
    for p in pieces:
        p.data.update()
    root = empty(name + "Root", loc, rot=(rad(90), 0, rot_z))
    for p in pieces:
        p.parent = root
        p["home"] = tuple(p.location)
    pieces.sort(key=lambda p: -p.location.x)  # Persian reads right to left
    xs = [p.location.x for p in pieces]
    for p in pieces:
        p["order"] = (max(xs) - p.location.x) / max(1e-6, max(xs) - min(xs))
    # English subtitle
    cu2 = bpy.data.curves.new(name + "EN", "FONT")
    cu2.body = TITLE_EN
    cu2.font = font
    cu2.align_x = 'CENTER'
    cu2.align_y = 'CENTER'
    cu2.size = size * 0.22
    cu2.space_character = 1.6
    cu2.extrude = 0.01 * size
    en = link(bpy.data.objects.new(name + "EN", cu2))
    en.data.materials.append(M["gold"])
    en.parent = root
    en.location = (0, -size * 0.78, 0)
    en["home"] = tuple(en.location)
    return root, pieces, en

# ----------------------------------------------------------------------------- story / animation

class Story:
    def __init__(self, M):
        self.fox = Fox(M)
        perch_x = [-3.75, -3.2, -2.65, -2.15, -1.75]
        self.birds = []
        self.perch, self.land = [], []
        land_ang = [205, 245, 285, 325, 15]
        for i, px in enumerate(perch_x):
            b = Bird(f"Bird{i}", i, M)
            self.birds.append(b)
            br = 0.13 - (px - TREE.x) / 3.3 * 0.08
            self.perch.append((Vector((px, TREE.y + R.uniform(-0.03, 0.03), BRANCH_Z + br - 0.005)),
                               rad(-90 + R.uniform(-35, 35))))
            a = rad(land_ang[i])  # keep clear of the fox's head (it points at ~155 deg)
            self.land.append(PDEAD + Vector((math.cos(a), math.sin(a), 0)) * R.uniform(1.25, 1.5))
        self.flee_dir = [Vector((R.uniform(0.35, 1.1), 1.0, R.uniform(0.3, 0.5))).normalized() for _ in range(5)]
        self.flock = [Bird(f"Flock{i}", (i + 2) % 6, M, size=1.6) for i in range(7)]
        self.flock_off = [Vector((R.uniform(-2, 2), R.uniform(-1.5, 3), R.uniform(-0.8, 0.8))) for _ in range(7)]
        self.flock_ph = [R.uniform(0, 6) for _ in range(7)]
        # glowing dust motes
        self.motes = []
        for i in range(70):
            o = sphere(f"Mote{i}", (0, 0, 0), (0.011,) * 3, M["mote"], None, seg=8, ring=6)
            base = Vector((R.uniform(-5, 6), R.uniform(-4, 6), R.uniform(0.3, 3.0)))
            self.motes.append((o, base, R.uniform(0, 6.28), R.uniform(0.2, 0.5)))
        # feathers that burst out at the pounce
        self.feathers = []
        for i in range(14):
            fe = empty(f"Feather{i}")
            sphere(f"FeatherV{i}", (0, 0, 0), (0.02, 0.07, 0.004), BIRD_MATS[i % 5][0], fe, seg=16, ring=8)
            self.feathers.append((fe, i % 5, Vector((R.uniform(-1, 1), R.uniform(-1, 1), R.uniform(0.6, 1.6))),
                                  R.uniform(0, 6.28), R.uniform(2, 5)))
        self.titleA = build_title(M, "TitleA", (0, -4.2, 5.6), 1.45)
        ty = FIN_YAW + rad(8)  # left of frame centre, clear of the fox
        d = Vector((math.cos(ty), math.sin(ty), 0))
        tb = FIN_CAM + d * 9.0
        self.titleB = build_title(M, "TitleB", (tb.x, tb.y, FIN_CAM.z + 9 * math.tan(rad(22.5))), 1.4,
                                  rot_z=ty - rad(90))
        self.anim = list(self.fox.parts)
        for b in self.birds + self.flock:
            self.anim += b.parts
        self.anim += [m[0] for m in self.motes] + [f[0] for f in self.feathers]
        for T in (self.titleA, self.titleB):
            self.anim += [T[0], *T[1], T[2]]

    # ---------------- fox
    def fox_pose(self, t):
        f = self.fox
        pos = P0.copy()
        yaw = YAW_PEEK
        body_z, pitch, roll = 0.42, 0.0, 0.0
        head = [0.0, 0.0, 0.0]  # roll, pitch, yaw
        legs = {k: 0.0 for k in f.legs}
        lid_l = lid_r = rad(-45)
        ears = [0.0, 0.0]
        tail_base, tail_curl, tail_amp, tail_speed = rad(-25), rad(9), rad(12), 2.2
        feather = 0.0
        breathe = 1.0 + 0.012 * math.sin(t * 5.0)
        gait = 0.0
        blink = 1.0 if (t % 3.7) < 0.12 else 0.0

        if t < 12.5:
            rise = smooth(9.5, 10.2, t)
            body_z = lerp(0.24, 0.45, rise)
            pitch = rad(-12) * rise
            for k in legs:
                legs[k] = lerp(rad(-35) if k[0] == "F" else rad(45), rad(8) if k[0] == "F" else rad(4), rise)
            head[1] = lerp(rad(-15), rad(8), rise)
            # scan the clearing, then lock on to the birds
            scan = smooth(10.2, 10.6, t) * (1 - smooth(10.9, 11.2, t))
            head[2] = rad(-28) * scan + rad(4) * math.sin(t * 1.3)
            head[0] = rad(12) * smooth(11.3, 11.7, t)
            ears[0] = rad(25) * math.sin((t - 9.0) * 30) * (9.0 < t < 9.25) \
                + rad(25) * math.sin((t - 10.7) * 30) * (10.7 < t < 10.95)
            ears[1] = rad(25) * math.sin((t - 11.6) * 30) * (11.6 < t < 11.85)
            lid_l = lid_r = lerp(rad(-40), rad(18), smooth(11.2, 11.6, t))
            tail_amp = rad(8) + rad(14) * smooth(11.5, 12.0, t)
        elif t < 16.6:
            u = smooth(12.5, 15.6, t)
            dist = u * WALK_LEN
            bu = walk_param(dist)
            pos = bezier(P0, PCURVE, PDEAD, bu)
            tan = bezier(P0, PCURVE, PDEAD, min(1.0, bu + 0.01)) - bezier(P0, PCURVE, PDEAD, max(0.0, bu - 0.01))
            yaw_path = math.atan2(tan.y, tan.x) % (2 * math.pi)
            yaw = lerp(YAW_PEEK, yaw_path, smooth(12.5, 12.95, t))
            gait = dist / 0.55 * 2 * math.pi
            amp = rad(30) * (1 - smooth(15.2, 15.7, t)) * smooth(12.5, 12.8, t)
            body_z = 0.42 + 0.018 * abs(math.sin(gait))
            for k, ph in (("FL", 0), ("HR", 0), ("FR", math.pi), ("HL", math.pi)):
                legs[k] = amp * math.sin(gait + ph)
            head[1] = rad(-5) * math.sin(gait * 2)
            head[2] = rad(25) * smooth(13.6, 14.1, t) * (1 - smooth(14.6, 15.1, t))  # glance at the birds
            lid_l = lid_r = rad(-20)
            lie = smooth(15.6, 16.6, t)
            roll = rad(86) * lie
            body_z = lerp(body_z, 0.205, lie)
            for k in legs:
                legs[k] = lerp(legs[k], rad(-22) if k[0] == "F" else rad(22), lie)
            lid_l = lid_r = lerp(lid_l, rad(92), smooth(16.0, 16.5, t))
            head[1] = lerp(head[1], rad(10), lie)
            tail_base = lerp(tail_base, rad(-5), lie)
            tail_amp = lerp(rad(12), 0.0, lie)
            ears[0] = ears[1] = lerp(0, rad(-35), lie)
        elif t < 25.0:
            pos = PDEAD.copy()
            yaw = YAW_DEAD
            roll = rad(86)
            body_z = 0.205
            for k in legs:
                legs[k] = rad(-22) if k[0] == "F" else rad(22)
                legs[k] += rad(1.5) * math.sin(t * 5 + len(k))
            head[1] = rad(10)
            tail_base, tail_amp = rad(-5), 0.0
            ears = [rad(-35), rad(-35)]
            lid_l = lid_r = rad(92)
            # the trick: one eye secretly opens
            op = smooth(23.0, 23.45, t)
            lid_l = lerp(rad(92), rad(12), op)
            ears[0] = lerp(rad(-35), rad(5), smooth(23.8, 24.1, t))
            tail_amp = rad(18) * smooth(24.0, 24.2, t) * (1 - smooth(24.6, 24.9, t))
            tail_speed = 9.0
        else:
            yaw0, yaw1 = YAW_DEAD, yaw_to(PDEAD, PLAND)
            up = smooth(25.0, 25.45, t)
            yaw = lerp(yaw0, yaw1, up)
            roll = rad(86) * (1 - up)
            lid_l = lid_r = rad(-50)
            ears = [rad(8), rad(8)]
            crouch_z = 0.30
            body_z = lerp(0.205, crouch_z, up)
            for k in legs:
                legs[k] = lerp(rad(-22) if k[0] == "F" else rad(22), rad(-15) if k[0] == "F" else rad(25), up)
            pos = PDEAD.copy()
            tail_base, tail_amp, tail_speed = rad(5), rad(6), 3
            if t >= 25.45:
                u = clamp((t - 25.45) / 1.45)
                pos = vlerp(PDEAD, PLAND, u)
                body_z = crouch_z + 1.05 * 4 * u * (1 - u)
                pitch = rad(-32) * (1 - 2 * u)
                legs["FL"] = legs["FR"] = lerp(rad(-75), rad(-35), u)
                legs["HL"] = legs["HR"] = lerp(rad(75), rad(30), u)
                tail_base = rad(25) - rad(30) * u
                head[1] = -pitch * 0.6
                ears = [rad(-25), rad(-25)]
            if t >= 26.9:
                land = smooth(26.9, 27.5, t)
                sit = smooth(27.3, 28.2, t)
                squash = math.sin(clamp((t - 26.9) / 0.4) * math.pi) * 0.06
                pos = PLAND.copy()
                body_z = lerp(crouch_z - squash, 0.31, sit)
                pitch = lerp(0.0, rad(-30), sit)
                legs["FL"] = legs["FR"] = lerp(rad(-10), rad(30), sit)
                legs["HL"] = legs["HR"] = lerp(rad(25), rad(-40), sit)
                head[1] = lerp(rad(5), rad(14), sit) - rad(10) * smooth(28.4, 29.2, t)
                head[2] = rad(48) * smooth(28.0, 28.8, t)  # turns to the audience with its prize
                head[0] = rad(-8) * smooth(28.2, 29.0, t)
                ears = [lerp(rad(-25), rad(6), land)] * 2
                lid_l = lid_r = lerp(rad(-50), rad(14), smooth(27.8, 28.4, t))
                tail_base, tail_amp, tail_speed = lerp(rad(10), rad(-30), sit), rad(16), 2.5
                feather = smooth(26.88, 26.95, t)
        # apply
        f.root.location = (pos.x, pos.y, 0)
        f.root.rotation_euler = (0, 0, yaw)
        f.body.location = (0, 0, body_z)
        f.body.rotation_euler = (roll, pitch, 0)
        f.body.scale = (1, breathe, breathe)
        f.head.rotation_euler = tuple(head)
        for k, lp in f.legs.items():
            lp.rotation_euler = (0, legs[k], 0)
        for lid, a in zip(f.lids, (lid_l, lid_r)):
            a = max(a, lerp(a, rad(92), blink)) if a < rad(80) else a
            lid.rotation_euler = (0, a, 0)
        for ear, s, a in zip(f.ears, (1, -1), ears):
            ear.rotation_euler = (rad(-s * 14) - s * a * 0.3, a, 0)
        f.tail_root.rotation_euler = (0, tail_base, 0)
        for i, seg in enumerate(f.tail):
            seg.rotation_euler = (0, tail_curl if i else 0, tail_amp * math.sin(tail_speed * t - i * 0.7))
        sc = max(feather, 1e-4)
        f.feather.scale = (sc, sc, sc)

    # ---------------- birds
    def bird_ground(self, i, t, arr):
        """Bird hopping toward the 'dead' fox. Returns pos, hop height, pecking amount."""
        land = self.land[i]
        to_fox = (PDEAD - land)
        maxd = max(0.0, to_fox.length - 0.72 - 0.05 * i)
        d = to_fox.normalized()
        k = (t - arr) / 0.62 + i * 0.3
        n = math.floor(k)
        frac = k - n
        hop_u = clamp(frac / 0.35)
        step = 0.13
        dist = min(maxd, step * (n + hop_u))
        hopping = dist < maxd and frac < 0.35
        h = 0.07 * 4 * hop_u * (1 - hop_u) if hopping else 0.0
        peck = 0.0 if hopping else max(0.0, math.sin((frac - 0.35) / 0.65 * math.pi * 2)) * (i % 2 == 0 or n % 2)
        return land + d * dist, h, peck

    def birds_pose(self, t):
        for i, b in enumerate(self.birds):
            perch, pyaw = self.perch[i]
            dep = 17.55 + i * 0.5
            arr = dep + 1.45
            burst = 25.5 + i * 0.06
            if t < dep:
                chirp = max(0.0, math.sin(t * 2.3 + i * 1.7)) ** 6
                look = rad(35) * math.sin(t * 0.9 + i * 2.1) * (math.sin(t * 0.37 + i) > 0)
                crouch = smooth(dep - 0.35, dep, t)
                flick = rad(40) * (math.sin(t * 1.7 + i * 3) > 0.97)
                b.pose(perch, pyaw, pitch=rad(-8) - rad(12) * chirp + rad(15) * crouch,
                       head_pitch=rad(-25) * chirp, head_yaw=look, head_roll=rad(10) * math.sin(t * 3 + i),
                       tail=rad(10) * chirp, body_z=0.075 - 0.015 * crouch, flap=None if not flick else -rad(20))
            elif t < arr:
                u = (t - dep) / (arr - dep)
                ue = smooth(0, 1, u)
                land = self.land[i]
                ctrl = (perch + land) * 0.5 + Vector((0, 0, 1.4))
                pos = bezier(perch, ctrl, land, ue)
                nxt = bezier(perch, ctrl, land, min(1, ue + 0.02))
                vel = nxt - pos
                yaw = math.atan2(vel.y, vel.x) if vel.length > 1e-5 else pyaw
                flare = smooth(0.8, 0.97, u)
                flap = lerp(rad(20) + rad(55) * math.sin(t * 2 * math.pi * 9 + i), rad(70), flare)
                pitch = lerp(math.atan2(-vel.z, math.hypot(vel.x, vel.y) + 1e-6) * 0.6, rad(-35), flare)
                if u > 0.97:
                    flap = None
                b.pose(pos, yaw, pitch=pitch, flap=flap, tail=rad(15) * flare)
            elif t < burst:
                pos, h, peck = self.bird_ground(i, t, arr)
                yaw = yaw_to(pos, PDEAD) + rad(12) * math.sin(t * 1.3 + i)
                curious = smooth(23.6, 24.0, t)
                pos = pos + Vector((0, 0, h))
                b.pose(pos, yaw, pitch=rad(30) * peck - rad(10) * curious, head_pitch=rad(35) * peck,
                       head_roll=rad(25) * curious * math.sin(i + 1), tail=rad(-12) * peck,
                       flap=(rad(-20) if h > 0.01 else None))
            else:
                p0, _, _ = self.bird_ground(i, burst, arr)
                dt = t - burst
                d = self.flee_dir[i]
                dist = 0.35 * dt + 0.45 * dt * dt + (2.6 * (t - 27.3) ** 2 if t > 27.3 else 0)
                pos = p0 + d * dist
                pos.z += 0.25 * dt
                yaw = math.atan2(d.y, d.x)
                rate = 3.5 if t < 27.3 else 11
                flap = rad(15) + rad(62) * math.sin(2 * math.pi * rate * dt + i)
                b.pose(pos, yaw, pitch=-rad(35) * (1 - smooth(0, 1.5, dt)) - rad(10), flap=flap, tail=rad(15))
        # opening flock
        for i, b in enumerate(self.flock):
            vis = t < 4.3
            x = -14 + t * 6.5 + self.flock_off[i].x
            pos = Vector((x, 1.0 + self.flock_off[i].y, 7.2 + self.flock_off[i].z + 0.15 * math.sin(t * 3 + i)))
            flap = rad(15) + rad(60) * math.sin(2 * math.pi * 7 * t + self.flock_ph[i])
            b.pose(pos, 0.08, pitch=0, flap=flap, visible=vis)

    # ---------------- titles, motes, feathers
    def titles_pose(self, t):
        root, pieces, en = self.titleA
        n = len(pieces)
        for k, p in enumerate(pieces):
            st = 0.45 + p["order"] * 1.1
            u = clamp((t - st) / 0.7)
            s = max(1e-4, ease_out_back(u, 2.2)) * (1 - smooth(3.6, 4.1, t) * 0)
            hx, hy, hz = p["home"]
            p.location = (hx, hy - (1 - smooth(0, 1, u)) * 0.8 + 0.04 * math.sin(t * 2 + k), hz)
            p.rotation_euler = (0, (1 - smooth(0, 1, u)) * rad(-180), 0)
            p.scale = (s, s, s)
        u = smooth(1.9, 2.6, t)
        en.scale = (max(1e-4, u),) * 3
        en.location = (en["home"][0], en["home"][1] - (1 - u) * 0.3, en["home"][2])
        root.rotation_euler = (rad(90), 0, rad(4) * math.sin(t * 0.8))
        rootB, piecesB, enB = self.titleB
        for k, p in enumerate(piecesB):
            st = 27.75 + p["order"] * 0.6
            u = clamp((t - st) / 0.5)
            s = max(1e-4, ease_out_back(u, 2.0))
            hx, hy, hz = p["home"]
            p.location = (hx, hy + (1 - smooth(0, 1, u)) * 1.2 + 0.03 * math.sin(t * 2 + k), hz)
            p.rotation_euler = ((1 - smooth(0, 1, u)) * rad(90), 0, 0)
            p.scale = (s, s, s)
        u = smooth(28.4, 28.9, t)
        enB.scale = (max(1e-4, u),) * 3

    def fx_pose(self, t):
        for o, base, ph, sp in self.motes:
            o.location = base + Vector((0.4 * math.sin(t * sp + ph), 0.4 * math.cos(t * sp * 0.8 + ph),
                                        0.25 * math.sin(t * sp * 1.3 + 2 * ph)))
            s = 0.6 + 0.4 * math.sin(t * 3 + ph * 3)
            o.scale = (0.011 * s,) * 3
        for fe, bi, v, ph, spin in self.feathers:
            burst = 25.55
            if t < burst:
                fe.scale = (1e-4,) * 3
                fe.location = PDEAD + Vector((0, 0, 0.3))
                continue
            pos0, _, _ = self.bird_ground(bi, burst, 17.55 + bi * 0.5 + 1.45)
            dt = t - burst
            # slow, floaty fall with flutter
            horiz = v * (0.9 * (1 - math.exp(-dt * 1.5)))
            z = 0.15 + v.z * 0.9 * (1 - math.exp(-dt * 1.8)) - 0.12 * dt
            pos = pos0 + Vector((horiz.x, horiz.y, 0)) + Vector((0.08 * math.sin(dt * 4 + ph), 0, max(0.02, z)))
            fe.location = pos
            fe.rotation_euler = (dt * spin, 0.6 * math.sin(dt * 5 + ph), dt * spin * 0.7 + ph)
            s = 1.0 - smooth(4.0, 4.5, dt)
            fe.scale = (max(1e-4, s),) * 3

    def pose(self, t):
        self.fox_pose(t)
        self.birds_pose(t)
        self.titles_pose(t)
        self.fx_pose(t)

# ----------------------------------------------------------------------------- cameras

SHOTS = [  # (name, start_s, end_s)
    ("S1_Flyover", 0.0, 4.0), ("S2_Birds", 4.0, 8.5), ("S3_Peek", 8.5, 12.5), ("S4_PlayDead", 12.5, 17.5),
    ("S5_Approach", 17.5, 22.5), ("S6_Eye", 22.5, 25.0), ("S7_Pounce", 25.0, 27.5), ("S8_Finale", 27.5, 30.0)]


def head_world(story):
    return story.fox.head.matrix_world.translation.copy()


def shot_cam(name, t, story):
    """Return (location, target, lens, fstop)."""
    if name == "S1_Flyover":
        u = smooth(-0.2, 4.3, t)
        loc = vlerp(Vector((-1.5, -27, 9.5)), Vector((0.15, -10.6, 5.75)), u)
        tgt = vlerp(Vector((0, -2, 3.5)), Vector((0, -4.2, 5.45)), smooth(0, 2.2, t))
        return loc, tgt, 32, 8.0
    if name == "S2_Birds":
        u = (t - 4.0) / 4.5
        loc = Vector((lerp(-1.4, -3.4, smooth(0, 1, u)), 0.75, lerp(2.05, 2.25, u)))
        tgt = Vector((lerp(-2.4, -3.1, u), TREE.y, BRANCH_Z + 0.2))
        return loc, tgt, 50, 2.8
    if name == "S3_Peek":
        u = smooth(8.5, 12.5, t)
        hw = head_world(story)
        loc = vlerp(Vector((2.45, 0.3, 0.62)), Vector((3.0, 0.05, 0.66)), u)
        tgt = vlerp(P0 + Vector((-0.4, 0.15, 0.7)), hw + Vector((0, 0, 0.04)), smooth(9.6, 10.4, t))
        return loc, tgt, 55, 3.2
    if name == "S4_PlayDead":
        u = smooth(12.5, 17.5, t)
        fp = story.fox.body.matrix_world.translation.copy()
        loc = vlerp(Vector((2.2, -3.9, 1.6)), Vector((-0.8, -2.5, 0.85)), u)
        tgt = Vector((fp.x, fp.y, lerp(0.45, 0.25, smooth(15.5, 16.6, t))))
        return loc, tgt, 35, 4.0
    if name == "S5_Approach":
        u = smooth(17.5, 22.6, t)
        a = rad(lerp(-62, -12, u))
        r = lerp(3.6, 2.4, u)
        loc = PDEAD + Vector((r * math.cos(a), r * math.sin(a), lerp(1.4, 0.75, u)))
        tgt = vlerp(Vector((-1.5, 2.2, 1.6)), PDEAD + Vector((0, 0, 0.15)), smooth(17.5, 19.6, t))
        return loc, tgt, 38, 4.0
    if name == "S6_Eye":
        u = smooth(22.5, 25.0, t)
        hm = story.fox.head.matrix_world
        fwd = hm.col[0].xyz.normalized()
        left = hm.col[1].xyz.normalized()
        eye = story.fox.lids[0].matrix_world.translation.copy()
        hup = hm.col[2].xyz.normalized()
        face = eye + fwd * 0.07 - left * 0.03
        loc = face + fwd * lerp(0.85, 0.55, u) + left * lerp(0.3, 0.22, u)
        return loc, face, 50, 2.8, (hup + Vector((0, 0, 1))).normalized()
    if name == "S7_Pounce":
        u = smooth(25.0, 27.5, t)
        fp = story.fox.body.matrix_world.translation.copy()
        mid = (PDEAD + PLAND) * 0.5
        perp = Vector((-(PLAND - PDEAD).y, (PLAND - PDEAD).x, 0)).normalized()
        loc = mid - perp * lerp(3.4, 3.9, u) + Vector((0.4, -0.3, lerp(0.6, 0.85, u)))
        shake = 0.03 * smooth(25.5, 25.7, t) * (1 - smooth(26.4, 27.0, t))
        loc += Vector((shake * math.sin(t * 61), shake * math.sin(t * 47), shake * math.sin(t * 53)))
        tgt = vlerp(PDEAD + Vector((0, 0, 0.35)), fp, 0.75)
        return loc, tgt, 28, 5.6
    if name == "S8_Finale":
        u = smooth(27.5, 30.0, t)
        d = (FIN_TGT - FIN_CAM).normalized()
        loc = FIN_CAM + d * 0.25 * u + Vector((0, 0, 0.1 * u))
        tgt = vlerp(PLAND + Vector((0.0, 0.0, 0.75)), FIN_TGT, smooth(27.7, 28.7, t))
        return loc, tgt, 30, 5.6
    raise KeyError(name)


def build_cameras():
    cams = {}
    for name, _, _ in SHOTS:
        cd = bpy.data.cameras.new(name)
        cd.dof.use_dof = True
        cd.sensor_width = 36
        cam = link(bpy.data.objects.new(name, cd))
        foc = empty(name + "Focus")
        cd.dof.focus_object = foc
        cams[name] = (cam, foc)
    return cams

# ----------------------------------------------------------------------------- baking

def bake(story, cams):
    scene = bpy.context.scene
    objs = list(dict.fromkeys(story.anim))
    track = {o: [] for o in objs}
    cam_track = {}
    lens_track = {}
    for f in range(1, N_FRAMES + 1):
        t = (f - 1) / FPS
        story.pose(t)
        bpy.context.view_layer.update()
        for o in objs:
            track[o].append((tuple(o.location), tuple(o.rotation_euler), tuple(o.scale)))
        for name, a, b in SHOTS:
            if a - 0.1 <= t <= b + 0.1:
                cam, foc = cams[name]
                res = shot_cam(name, t, story)
                loc, tgt, lens, fstop = res[:4]
                hand = Vector((wobble(t, 1, 0.012), wobble(t, 2, 0.012), wobble(t, 3, 0.008)))
                loc = loc + hand
                prev = cam_track[cam][-1][2] if cam in cam_track else None
                if len(res) > 4:
                    zax = (loc - tgt).normalized()
                    xax = res[4].cross(zax).normalized()
                    yax = zax.cross(xax)
                    mat = Matrix((xax, yax, zax)).transposed()
                    rot = mat.to_euler('XYZ', Euler(prev)) if prev else mat.to_euler()
                else:
                    q = (tgt - loc).to_track_quat('-Z', 'Y')
                    rot = q.to_euler('XYZ', Euler(prev)) if prev else q.to_euler()
                cam_track.setdefault(cam, []).append((f, tuple(loc), tuple(rot)))
                foc.location = tgt
                cam_track.setdefault(foc, []).append((f, tuple(tgt), (0, 0, 0)))
                cam.data.lens = lens
                cam.data.dof.aperture_fstop = fstop
                lens_track[cam] = (lens, fstop)
    for o, vals in track.items():
        write_fcurves(o, [(i + 1, v[0], v[1], v[2]) for i, v in enumerate(vals)])
    for o, vals in cam_track.items():
        write_fcurves(o, [(f, l, r, None) for f, l, r in vals])
    # timeline markers switch the active camera per shot
    for name, a, b in SHOTS:
        mk = scene.timeline_markers.new(name, frame=int(round(a * FPS)) + 1)
        mk.camera = cams[name][0]
    scene.camera = cams[SHOTS[0][0]][0]


def write_fcurves(o, rows):
    o.animation_data_create()
    act = bpy.data.actions.new(o.name + "Action")
    o.animation_data.action = act
    n = len(rows)
    for path, k in (("location", 1), ("rotation_euler", 2), ("scale", 3)):
        if rows[0][k] is None:
            continue
        for i in range(3):
            vals = [r[k][i] for r in rows]
            if max(vals) - min(vals) < 1e-7:
                getattr(o, path)[i] = vals[0]
                continue
            fc = act.fcurves.new(path, index=i)
            fc.keyframe_points.add(n)
            co = []
            for r, v in zip(rows, vals):
                co += [r[0], v]
            fc.keyframe_points.foreach_set("co", co)
            fc.keyframe_points.foreach_set("interpolation", [1] * n)  # LINEAR
            fc.update()

# ----------------------------------------------------------------------------- render settings

def setup_render(samples=8):
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.samples = samples
    s.cycles.adaptive_threshold = 0.05
    s.cycles.denoising_prefilter = 'ACCURATE'
    s.cycles.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    s.cycles_curves.shape = 'RIBBONS' 
    s.cycles.use_denoising = True
    s.cycles.denoiser = 'OPENIMAGEDENOISE'
    s.cycles.max_bounces = 4
    s.cycles.diffuse_bounces = 2
    s.cycles.glossy_bounces = 2
    s.cycles.transmission_bounces = 2
    s.cycles.transparent_max_bounces = 4
    s.cycles.caustics_reflective = False
    s.cycles.caustics_refractive = False
    s.cycles.blur_glossy = 1.0
    s.render.resolution_x, s.render.resolution_y = RES
    s.render.resolution_percentage = 100
    s.render.fps = FPS
    s.frame_start, s.frame_end = 1, N_FRAMES
    s.render.use_motion_blur = True
    s.render.motion_blur_shutter = 0.5
    s.render.use_persistent_data = True
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGB'
    s.render.use_overwrite = False
    s.render.use_placeholder = True
    s.view_settings.view_transform = 'AgX'
    try:
        s.view_settings.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass
    s.view_settings.exposure = 0.4


def build(path):
    global WALK_TABLE, WALK_LEN
    WALK_TABLE = bezier_len_table()
    WALK_LEN = WALK_TABLE[-1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    M = make_materials()
    bird_materials()
    build_world()
    build_ground(M)
    build_forest(M)
    build_big_tree(M)
    build_props(M)
    story = Story(M)
    cams = build_cameras()
    bake(story, cams)
    setup_render()
    build_compositor()
    bpy.ops.wm.save_as_mainfile(filepath=path)
    print("BUILT", path)


def render(path, out_dir, start=1, end=N_FRAMES, samples=None):
    bpy.ops.wm.open_mainfile(filepath=path)
    s = bpy.context.scene
    if samples:
        s.cycles.samples = samples
    s.frame_start, s.frame_end = start, end
    s.render.filepath = out_dir.rstrip("/") + "/f_####"
    bpy.ops.render.render(animation=True)


def still(path, frame, out, samples=None, pct=100):
    bpy.ops.wm.open_mainfile(filepath=path)
    s = bpy.context.scene
    if samples:
        s.cycles.samples = samples
    s.render.resolution_percentage = pct
    s.frame_set(frame)
    # pick the camera bound to the latest marker <= frame
    mk = max((m for m in s.timeline_markers if m.frame <= frame), key=lambda m: m.frame)
    s.camera = mk.camera
    s.render.filepath = out
    s.render.use_overwrite = True
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    argv = sys.argv[1:]
    cmd = argv[0]
    if cmd == "build":
        build(argv[1])
    elif cmd == "render":
        a = [int(x) for x in argv[3:]]
        render(argv[1], argv[2], *(a[:2] or []), *(a[2:3] or []))
    elif cmd == "still":
        still(argv[1], int(argv[2]), argv[3], int(argv[4]) if len(argv) > 4 else None,
              int(argv[5]) if len(argv) > 5 else 100)
