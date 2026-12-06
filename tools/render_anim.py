"""Render an animated FUWAMOCO sprite sequence from a supplied .blend.

usage: python3 render_anim.py <blend> <outdir> <anim> [frames] [size] [still]
anims: sit (here), idle, wag, bounce, excited, sleepy, wave (body_anims.py)
All motion is procedural: spring-damped secondary motion on ears/tail/hair
driven by the body's bounce, so it overshoots and jiggles.
"""
import sys, os, math, bpy
from mathutils import Euler, Vector, Quaternion

blend, outdir, anim = sys.argv[1], sys.argv[2], sys.argv[3]
FR = int(sys.argv[4]) if len(sys.argv) > 4 else 48
SIZE = int(sys.argv[5]) if len(sys.argv) > 5 else 256
STILL = len(sys.argv) > 6
os.makedirs(outdir, exist_ok=True)

bpy.ops.wm.open_mainfile(filepath=blend)
srcdir = os.path.dirname(blend)
scene = bpy.context.scene
arm = [o for o in bpy.data.objects if o.type == 'ARMATURE'][0]
mesh = [o for o in bpy.data.objects if o.type == 'MESH'][0]
name = mesh.name

# ---- material: crisp pixel texture, toon-ish ----
mat = mesh.data.materials[0]
nt = mat.node_tree
tex = [n for n in nt.nodes if n.type == 'TEX_IMAGE'][0]
tex.interpolation = 'Closest'
faces = []
for i in range(1, 5):
    p = os.path.join(srcdir, f"{name}texture_face{i}.png")
    img = bpy.data.images.load(p, check_existing=True)
    faces.append(img)
tex.image = faces[0]

# ---- render setup: workbench, textured, studio light, transparent ----
scene.render.engine = 'BLENDER_WORKBENCH'
sh = scene.display.shading
sh.light = os.environ.get('LIGHT','FLAT')
sh.color_type = 'TEXTURE'
sh.show_object_outline = True
sh.object_outline_color = (0.25, 0.18, 0.28)
sh.show_cavity = False
sh.show_specular_highlight = False
scene.display.render_aa = '8'
scene.render.film_transparent = True
scene.render.resolution_x = SIZE
scene.render.resolution_y = SIZE
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.view_settings.view_transform = 'Standard'

for o in list(bpy.data.objects):
    if o.type in ('CAMERA', 'LIGHT'):
        bpy.data.objects.remove(o)
cam_data = bpy.data.cameras.new("cam")
cam_data.type = 'ORTHO'
cam_data.ortho_scale = 2.3
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
# 3/4 front view, slightly from above. Front of model faces -Y.
default_yaw = float(os.environ.get('BODY_YAW', '16')) if anim != 'sit' else 14   # mostly toward camera, still 3/4
# Fuwawa stands on the left and turns toward screen-right, Mococo the opposite, so the twins face each other
yaw = math.radians(float(os.environ['CAM_YAW']) if 'CAM_YAW' in os.environ else (default_yaw if name == 'fuwawa' else -default_yaw))
dist = 6
cam.location = Vector((math.sin(yaw) * dist * -1, -math.cos(yaw) * dist, 1.95))
target = Vector((0, 0.1, 1.08))
cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()

# ---- smoother tail: 4-bone chain + subdivided mesh (set FWMC_SIMPLE_TAIL=1 to skip) ----
if not os.environ.get('FWMC_SIMPLE_TAIL'):
    exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tail_rig.py')).read(), globals())

# ---- procedural animation ----
pb = arm.pose.bones
for b in pb:
    b.rotation_mode = 'XYZ'

def bone(n):
    return pb.get(n)

def rot_world_axis(b, axis_world, ang):
    """rotate pose bone by ang around a world-space axis (rest-relative)."""
    if b is None:
        return
    rest = b.bone.matrix_local.to_3x3()
    ax = (rest.inverted() @ Vector(axis_world)).normalized()
    q = Quaternion(ax, ang)
    b.rotation_euler = (q @ b.rotation_euler.to_quaternion()).to_euler('XYZ')

class Spring:
    """damped spring for secondary jiggle; follows a target value."""
    def __init__(s, k=180.0, d=9.0):
        s.k, s.d, s.x, s.v = k, d, 0.0, 0.0
    def step(s, target, dt):
        for _ in range(8):
            h = dt / 8
            a = s.k * (target - s.x) - s.d * s.v
            s.v += a * h
            s.x += s.v * h
        return s.x

if anim != 'sit':
    # every animation except 'sit' uses the newer natural-motion system
    exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'body_anims.py')).read(), globals())
    sys.exit(0)

T = FR / 24.0  # loop length in seconds
dt = 1 / 24.0
earL, earR, hair, tailS, headS = Spring(260, 7), Spring(240, 7), Spring(140, 6), Spring(120, 5), Spring(200, 10)

def params(t):
    """returns dict of driven values at time t (seconds)."""
    p = dict(bounce=0, squash=0, lean=0, head_tilt=0, head_nod=0, wag=0,
             tail_lift=0, earL=0, earR=0, armL=0, armR=0, face=0, legL=0, legR=0, spin=0,
             sit=0, sway=0, tap=0, press=0)
    ph = 2 * math.pi * t / T
    def blink(times, width=0.09):
        return any(abs((t % T) - bt) < width for bt in times)
    if anim == 'idle':
        p['bounce'] = 0.02 * (math.sin(ph * 2) * 0.5 + 0.5)
        p['head_tilt'] = 0.10 * math.sin(ph)
        p['wag'] = 0.55 * math.sin(ph * 4)
        p['earL'] = 0.5 if (t % T) > T * 0.30 and (t % T) < T * 0.34 else 0
        p['earR'] = 0.5 if (t % T) > T * 0.72 and (t % T) < T * 0.76 else 0
        p['armL'] = 0.06 * math.sin(ph * 2); p['armR'] = -0.06 * math.sin(ph * 2)
        p['face'] = 1 if blink([T * 0.5]) else 0
    elif anim == 'wag':
        p['bounce'] = 0.015 * abs(math.sin(ph * 3))
        p['lean'] = 0.05 * math.sin(ph * 3)
        p['wag'] = 0.85 * math.sin(ph * 6)
        p['tail_lift'] = 0.25
        p['head_tilt'] = 0.18 * math.sin(ph)
        twitch = lambda c: 0.6 * math.exp(-((t % T - c) * 18) ** 2)
        p['earL'] = twitch(T * 0.25) + twitch(T * 0.33)
        p['earR'] = twitch(T * 0.66)
        p['face'] = 1 if blink([T * 0.8]) else 0
    elif anim == 'bounce':
        hop = abs(math.sin(ph * 2))           # two hops per loop
        p['bounce'] = 0.24 * hop
        land = max(0.0, 1 - hop / 0.25)
        p['squash'] = 0.16 * land
        p['wag'] = 0.6 * math.sin(ph * 4)
        p['tail_lift'] = 0.3
        p['armL'] = 0.7 * hop; p['armR'] = 0.7 * hop
        p['legL'] = 0.35 * hop; p['legR'] = 0.35 * hop
        p['head_nod'] = -0.08 * hop
        p['face'] = 1 if hop > 0.55 else 0   # happy closed eyes at top
    elif anim == 'excited':
        hop = abs(math.sin(ph * 4))
        p['bounce'] = 0.12 * hop
        p['squash'] = 0.1 * max(0.0, 1 - hop / 0.3)
        p['wag'] = 1.0 * math.sin(ph * 10)
        p['tail_lift'] = 0.45
        p['armL'] = 1.6 + 0.35 * math.sin(ph * 8)
        p['armR'] = 1.6 - 0.35 * math.sin(ph * 8)
        p['head_tilt'] = 0.15 * math.sin(ph * 2)
        p['earL'] = 0.35 * math.sin(ph * 8); p['earR'] = -0.35 * math.sin(ph * 8)
        p['face'] = 3 if (t % T) < T * 0.5 else 1
    elif anim == 'sleepy':
        p['bounce'] = 0.0
        p['head_nod'] = 0.22 + 0.1 * math.sin(ph)
        p['head_tilt'] = 0.25
        p['lean'] = 0.04 * math.sin(ph)
        p['wag'] = 0.15 * math.sin(ph * 2)
        p['tail_lift'] = -0.2
        p['earL'] = -0.4; p['earR'] = -0.4 + (0.5 if (t % T) > T * 0.6 and (t % T) < T * 0.65 else 0)
        p['face'] = 1
        p['armL'] = -0.05; p['armR'] = -0.05
    elif anim == 'sit':
        # plopped down on the floor, legs out front, swaying side to side
        p['sit'] = 1
        p['sway'] = 0.18 * math.sin(ph)
        p['head_tilt'] = -0.12 * math.sin(ph - 0.6)     # head lags and counter-tilts
        p['head_nod'] = 0.04 + 0.03 * math.sin(ph * 2)
        p['wag'] = 0.45 * math.sin(ph * 4)
        p['tail_lift'] = -0.35
        p['tap'] = 0.18 * max(0.0, math.sin(ph * 2)) ** 2  # both feet flop together, soft ease
        p['press'] = 0.0
        twitch = lambda c: 0.55 * math.exp(-((t % T - c) * 18) ** 2)
        p['earL'] = twitch(T * 0.2) + twitch(T * 0.27)
        p['earR'] = twitch(T * 0.62)
        p['face'] = 1 if blink([T * 0.45, T * 0.9]) else 0
    elif anim == 'wave':
        p['bounce'] = 0.02 * (math.sin(ph * 2) * 0.5 + 0.5)
        side = 'armR' if name == 'fuwawa' else 'armL'
        p[side] = 2.3 + 0.35 * math.sin(ph * 4)
        p['head_tilt'] = 0.2
        p['wag'] = 0.7 * math.sin(ph * 4)
        p['tail_lift'] = 0.2
        p['earL'] = 0.5 * math.exp(-((t % T - T * 0.4) * 16) ** 2)
        p['earR'] = 0.5 * math.exp(-((t % T - T * 0.45) * 16) ** 2)
        p['face'] = 1 if blink([T * 0.15]) else 0
    return p

hips = bone('Bone')
base_loc = hips.location.copy()

def apply(p, sec):
    for b in pb:
        b.rotation_euler = Euler((0, 0, 0)); b.location = Vector((0, 0, 0)); b.scale = Vector((1, 1, 1))
    sq = p['squash']
    # whole-body bounce & squash via armature object
    arm.location = Vector((0, 0, p['bounce'] - 0.02 * sq))
    arm.scale = Vector((1 + sq * 0.6, 1 + sq * 0.6, 1 - sq))
    rot_world_axis(bone('Bone'), (0, 1, 0), p['lean'])
    rot_world_axis(bone('Bone.001'), (0, 1, 0), p['lean'] * 0.5 + p['sway'])
    rot_world_axis(bone('Bone.001'), (1, 0, 0), float(os.environ.get('LEAN', '0.35')) * p['sit'])  # lean forward toward the hands
    if p['sit']:
        arm.location.z -= float(os.environ.get('SIT_DROP', '0.26')) * p['sit']
        arm.location.y += 0.45 * p['sit']  # scoot back so outstretched legs stay in frame
        for side, sgn in (('L', 1), ('R', -1)):
            k = 0.0  # legs stay put; only the feet move
            rot_world_axis(bone(f'Bone_{side}.001'), (1, 0, 0), -1.45 * p['sit'] + k)
            rot_world_axis(bone(f'Bone_{side}.001'), (0, 0, 1), float(os.environ.get('SPLAY', '0.7')) * sgn * p['sit'])  # legs out in a V
            rot_world_axis(bone(f'Bone_{side}.002'), (1, 0, 0), float(os.environ.get('KNEE', '0.3')) * p['sit'])
            rot_world_axis(bone(f'Bone_{side}.003'), (1, 0, 0), p['tap'])  # toes tip back
    rot_world_axis(bone('Bone.003'), (0, 1, 0), p['head_tilt'] + sec['head'])
    rot_world_axis(bone('Bone.003'), (1, 0, 0), -p['head_nod'])
    # tail: wag sideways around world Z, lift around X
    if 'tail_pose' in globals():
        tail_pose(p['tail_lift'])
    else:
        rot_world_axis(bone('Bone.006'), (0, 0, 1), p['wag'] + sec['tail'])
        rot_world_axis(bone('Bone.006'), (1, 0, 0), -p['tail_lift'])
    # ears: twitch = rotate outward/back + spring jiggle
    rot_world_axis(bone('Bone.003_L'), (0, 1, 0), -(p['earL'] + sec['earL']))
    rot_world_axis(bone('Bone.003_L'), (1, 0, 0), 0.4 * (p['earL'] + sec['earL']))
    rot_world_axis(bone('Bone.003_R'), (0, 1, 0), (p['earR'] + sec['earR']))
    rot_world_axis(bone('Bone.003_R'), (1, 0, 0), 0.4 * (p['earR'] + sec['earR']))
    rot_world_axis(bone('Bone.004'), (1, 0, 0), sec['hair'])
    # arms: raise around world Y (L arm at +x)
    rot_world_axis(bone('Bone.001_L'), (0, 1, 0), 0.25 - p['armL'] * 0.45)
    rot_world_axis(bone('Bone.001_L.001'), (0, 1, 0), -p['armL'] * 0.55)
    rot_world_axis(bone('Bone.001_R'), (0, 1, 0), -0.25 + p['armR'] * 0.45)
    rot_world_axis(bone('Bone.001_R.001'), (0, 1, 0), p['armR'] * 0.55)
    if p['sit']:
        # hands planted on the floor in front, between the legs
        for side, sgn in (('L', 1), ('R', -1)):
            rot_world_axis(bone(f'Bone.001_{side}.001'), (0, 1, 0), float(os.environ.get('AIN', '0.62')) * sgn * p['sit'])
            rot_world_axis(bone(f'Bone.001_{side}.001'), (1, 0, 0), -float(os.environ.get('AFWD', '0.6')) * p['sit'] + p['press'])
            rot_world_axis(bone(f'Bone.001_{side}.002'), (1, 0, 0), -float(os.environ.get('ELB', '0.1')) * p['sit'])
            rot_world_axis(bone(f'Bone.001_{side}.002'), (0, 1, 0), float(os.environ.get('FIN', '0.3')) * sgn * p['sit'])
            # wrist: lay the paw flat on the floor, pointing forward
            rot_world_axis(bone(f'Bone.001_{side}.003'), (1, 0, 0), -float(os.environ.get('HAND', '-0.6')) * p['sit'])
            # counter the body sway so the paws stay pinned in place
            rot_world_axis(bone(f'Bone.001_{side}.001'), (0, 1, 0), -float(os.environ.get('PIN', '0.6')) * p['sway'])
    # legs tuck on hops
    rot_world_axis(bone('Bone_L.001'), (1, 0, 0), -p['legL'])
    rot_world_axis(bone('Bone_L.002'), (1, 0, 0), 2 * p['legL'])
    rot_world_axis(bone('Bone_R.001'), (1, 0, 0), -p['legR'])
    rot_world_axis(bone('Bone_R.002'), (1, 0, 0), 2 * p['legR'])
    tex.image = faces[p['face']]

# warm up springs over one loop so the output loops seamlessly
prev = params(0)
def secondary(t):
    global prev
    p = params(t)
    vel = (p['bounce'] - prev['bounce']) / dt
    acc_lat = (p['lean'] + p['head_tilt'] - prev['lean'] - prev['head_tilt']) / dt
    prev = p
    s = {}
    s['earL'] = earL.step(-vel * 0.35 + acc_lat * 0.05, dt)
    s['earR'] = earR.step(-vel * 0.35 - acc_lat * 0.05, dt)
    s['hair'] = hair.step(-vel * 0.25, dt)
    s['tail'] = tailS.step(p['wag'] * 0.25, dt) - p['wag'] * 0.25
    if 'tail_record' in globals():
        tail_record(p['wag'] + s['tail'])
    s['head'] = headS.step(acc_lat * 0.02, dt) * 0.3
    return p, s

for f in range(FR * 2):
    secondary(f * dt)
frames = [int(os.environ.get('STILL_FRAME', '0'))] if STILL else range(FR)
for f in (range(max(frames) + 1) if STILL else frames):
    p, s = secondary(f * dt)
    if f not in frames:
        continue
    apply(p, s)
    bpy.context.view_layer.update()
    scene.render.filepath = os.path.join(outdir, f"f{f:03d}.png")
    bpy.ops.render.render(write_still=True)
print("done", outdir)
