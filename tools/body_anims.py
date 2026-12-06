"""Natural full-body animations (everything except 'sit').

Executed by render_anim.py with its globals (arm, bone, rot_world_axis, tex,
faces, scene, cam, FR, STILL, outdir, anim, name ...).

Approach
  * Poses are built from named channels (hips height, spine bend, head,
    per-arm raise/forward/elbow, per-leg IK) instead of raw bone angles.
  * Planted feet use a tiny 2-bone IK so knees bend when the body dips.
  * Motion is keyed with eased curves (anticipation -> action -> settle),
    not plain sine waves.
  * Secondary motion (ears, hair, tail, sleeves, head follow-through) is
    simulated with damped springs driven by the body's real acceleration.
  * Writes meta.json with per-frame screen positions of hands/head so the
    asset step can emit particles from them.
"""
import json, math, os, bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

T = FR / 24.0
dt = 1 / 24.0
TAU = 2 * math.pi

# ---------------------------------------------------------------- helpers
def smooth(x):           # smoothstep 0..1
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)

def ease_out_back(x, s=1.7):
    x = min(1.0, max(0.0, x)) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2

def pulse(t, c, w):      # gaussian bump, wraps around the loop
    d = ((t - c + T / 2) % T) - T / 2
    return math.exp(-(d / w) ** 2)

def keys(x, pts):
    """piecewise smooth interpolation through (pos, value) pairs, x in 0..1, loops."""
    x %= 1.0
    pts = sorted(pts)
    pts = [(pts[-1][0] - 1, pts[-1][1])] + pts + [(pts[0][0] + 1, pts[0][1])]
    for (x0, v0), (x1, v1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            u = 0 if x1 == x0 else (x - x0) / (x1 - x0)
            return v0 + (v1 - v0) * smooth(u)
    return pts[-1][1]

class Spring:
    def __init__(s, k, d):
        s.k, s.d, s.x, s.v = k, d, 0.0, 0.0
    def step(s, target):
        for _ in range(10):
            h = dt / 10
            s.v += (s.k * (target - s.x) - s.d * s.v) * h
            s.x += s.v * h
        return s.x

# ------------------------------------------------------------- leg IK
def blen(n):
    b = arm.data.bones[n]
    return (b.tail_local - b.head_local).length
L1 = blen('Bone_L.001')
L2 = blen('Bone_L.002')
REST_D = None

def leg_ik(drop):
    """knee bend so the ankle stays directly under the hip after the hips drop.
    returns (thigh_fwd, knee_bend, foot_fix) in radians."""
    D = (L1 + L2) * 0.995 - drop
    D = max(0.35 * (L1 + L2), min(D, (L1 + L2) * 0.999))
    lo, hi = 0.0, 1.5
    for _ in range(40):
        a = (lo + hi) / 2
        g = math.asin(max(-1, min(1, L1 * math.sin(a) / L2)))
        if L1 * math.cos(a) + L2 * math.cos(g) > D:
            lo = a
        else:
            hi = a
    a = (lo + hi) / 2
    g = math.asin(max(-1, min(1, L1 * math.sin(a) / L2)))
    return a, a + g, -g

# ------------------------------------------------------------ channels
RELAX = ((0.32, 0.12, -1.0), (0.14, 0.4, -1.0), None)

def lerp3(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))

def lerp_arm(A, B, t):
    return tuple(None if (a is None or b is None) else lerp3(a, b, t) for a, b in zip(A, B))

def base():
    return dict(
        z=0.0, drop=0.0,                    # body height in air / knee dip on ground
        spine_fwd=0.0, spine_side=0.0, spine_twist=0.0,
        head_tilt=0.0, head_nod=0.0, head_turn=0.0,
        # arms: world directions for upper arm / forearm / paw as (out, forward, up)
        aL=RELAX, aR=RELAX,
        # legs: free leg pose when airborne (thigh + forward, knee bend)
        lL_thigh=0.0, lL_knee=0.0, lR_thigh=0.0, lR_knee=0.0, air=0.0,
        wag=0.0, tail_lift=0.0, earL=0.0, earR=0.0, face=0,
    )

def blink(t, times, w=0.07):
    return any(abs(((t - c + T / 2) % T) - T / 2) < w for c in times)

def channels(t):
    c = base()
    u = (t % T) / T          # 0..1 through the loop
    ph = TAU * u
    side = 1 if name == 'fuwawa' else -1   # mirror so the twins face each other

    if anim == 'idle':
        # relaxed standing: breathing, slow weight shift, head follows late
        c['drop'] = 0.012 + 0.008 * math.sin(ph * 2)
        c['spine_fwd'] = 0.03 + 0.02 * math.sin(ph * 2 - 0.8)       # breath
        c['spine_side'] = 0.05 * math.sin(ph)
        c['head_tilt'] = -0.07 * math.sin(ph - 0.9) + 0.06 * side
        c['head_nod'] = 0.03 * math.sin(ph * 2 - 1.4)
        for s, sg in (('L', 1), ('R', -1)):
            sw = 0.06 * math.sin(ph + (0 if sg > 0 else math.pi))
            c[f'a{s}'] = ((0.3, 0.1 + sw, -1.0), (0.12, 0.38 + sw, -1.0), None)
        c['wag'] = 0.35 * math.sin(ph * 2)
        c['tail_lift'] = 0.05
        c['earL'] = 0.55 * pulse(t, T * 0.3, 0.05)
        c['earR'] = 0.45 * pulse(t, T * 0.78, 0.05)
        c['face'] = 1 if blink(t, [T * 0.55]) else 0

    elif anim == 'wag':
        # happy puppy: paws up in front of the chest, hips wiggle with the tail
        w = math.sin(ph * 3)
        c['drop'] = 0.025 + 0.02 * abs(w)
        c['spine_side'] = 0.07 * w
        c['spine_twist'] = -0.06 * w
        c['spine_fwd'] = 0.05
        c['head_tilt'] = -0.05 * math.sin(ph * 3 - 0.7) + 0.12 * math.sin(ph)
        c['head_nod'] = -0.04
        for s in ('L', 'R'):
            bob = 0.12 * math.sin(ph * 6 + (0 if s == 'L' else math.pi))
            c[f'a{s}'] = ((0.25, 0.75, -0.55), (-0.25, 0.55, 0.75 + bob), (-0.05, 0.6, -0.8))
        c['wag'] = 0.95 * math.sin(ph * 6)
        c['tail_lift'] = 0.4
        c['earL'] = 0.5 * pulse(t, T * 0.2, 0.05) + 0.4 * pulse(t, T * 0.28, 0.04)
        c['earR'] = 0.5 * pulse(t, T * 0.65, 0.05)
        c['face'] = 1 if (0.35 < u < 0.6) or blink(t, [T * 0.9]) else 0

    elif anim in ('bounce', 'excited'):
        hops = 2
        hu = (u * hops) % 1.0          # 0..1 within a hop
        k = int(u * hops)              # which hop (alternate legs for excited)
        # timeline per hop: 0-.18 crouch, .18-.28 push, .28-.78 air, .78-.9 land squash, .9-1 settle
        air = 0.0
        if 0.28 <= hu < 0.78:
            a = (hu - 0.28) / 0.5
            air = 4 * a * (1 - a)
        c['air'] = 1.0 if 0.28 <= hu < 0.78 else 0.0
        H = 0.22 if anim == 'bounce' else 0.17
        c['z'] = H * air
        c['drop'] = keys(hu, [(0.0, 0.03), (0.16, 0.11), (0.26, 0.0), (0.78, 0.0), (0.86, 0.12), (0.96, 0.04)])
        c['spine_fwd'] = keys(hu, [(0.0, 0.05), (0.16, 0.2), (0.3, -0.08), (0.55, -0.02), (0.84, 0.2), (0.97, 0.06)])
        if anim == 'bounce':
            # arms swing back on the crouch and up on the jump
            BACK = ((0.3, -0.6, -0.8), (0.25, -0.5, -0.8), None)
            UP = ((0.55, 0.35, 0.8), (0.45, 0.3, 0.85), None)
            sw = keys(hu, [(0.0, 0.0), (0.16, -1.0), (0.36, 1.0), (0.6, 0.9), (0.84, 0.15), (0.95, 0.0)])
            for s in ('L', 'R'):
                c[f'a{s}'] = lerp_arm(RELAX, UP, sw) if sw >= 0 else lerp_arm(RELAX, BACK, -sw)
            tuck = keys(hu, [(0.28, 0.0), (0.45, 0.55), (0.62, 0.45), (0.78, 0.0)]) if c['air'] else 0.0
            for s in ('L', 'R'):
                c[f'l{s}_thigh'], c[f'l{s}_knee'] = tuck * 0.6, tuck * 1.4
            c['head_nod'] = keys(hu, [(0.1, 0.06), (0.4, -0.1), (0.85, 0.1)])
            c['face'] = 1 if 0.3 < hu < 0.8 else 0
            c['wag'] = 0.7 * math.sin(ph * 4)
            c['tail_lift'] = 0.3
        else:
            # joyful jump: fists thrust up in a V, one leg kicks back, eyes squeezed shut
            pump = keys(hu, [(0.0, 0.0), (0.16, -0.15), (0.34, 1.0), (0.6, 0.85), (0.86, 0.35), (0.96, 0.1)])
            LOW = ((0.75, 0.15, 0.15), (0.3, 0.25, 0.95), None)      # elbows out, fists by the head
            HIGH = ((0.6, 0.1, 0.8), (0.5, 0.05, 0.86), None)        # punched up in a V
            for s in ('L', 'R'):
                c[f'a{s}'] = lerp_arm(LOW, HIGH, max(0.0, pump))
            kick_side = 'L' if k % 2 == 0 else 'R'
            other = 'R' if kick_side == 'L' else 'L'
            kick = keys(hu, [(0.26, 0.0), (0.42, 1.0), (0.66, 0.9), (0.8, 0.0)]) if c['air'] else 0.0
            c[f'l{kick_side}_thigh'] = -0.35 * kick       # thigh swings back
            c[f'l{kick_side}_knee'] = 1.5 * kick          # shin flicks up behind
            c[f'l{other}_thigh'] = 0.12 * kick
            c[f'l{other}_knee'] = 0.15 * kick
            lean = 1 if k % 2 == 0 else -1
            c['spine_side'] = 0.08 * lean * smooth(min(1, hu * 3)) * (1 - smooth((hu - 0.8) * 5))
            c['head_tilt'] = 0.14 * lean * smooth(min(1, hu * 3)) * (1 - smooth((hu - 0.8) * 5))
            c['head_nod'] = keys(hu, [(0.1, 0.06), (0.4, -0.16), (0.7, -0.12), (0.88, 0.05)])
            c['face'] = 1
            c['wag'] = 1.0 * math.sin(ph * 8)
            c['tail_lift'] = 0.5

    elif anim == 'sleepy':
        # dozing off standing up: head sinks, body sways, then a little jolt awake
        sink = smooth(u / 0.78)
        jolt = u >= 0.78
        c['head_nod'] = 0.5 * sink if not jolt else 0.5 * (1 - smooth((u - 0.78) / 0.07))
        c['spine_fwd'] = 0.08 + 0.12 * sink if not jolt else 0.2 * (1 - smooth((u - 0.78) / 0.1)) + 0.04
        c['spine_side'] = 0.05 * math.sin(ph) * (0.5 + sink)
        c['head_tilt'] = 0.18 * sink * side
        c['drop'] = 0.02 + 0.02 * sink
        for s in ('L', 'R'):
            c[f'a{s}'] = ((0.22, 0.05 + 0.3 * sink, -1.0), (0.12, 0.1 + 0.35 * sink, -1.0), None)
        c['wag'] = 0.12 * math.sin(ph)
        c['tail_lift'] = -0.35
        droop = -0.45 * sink
        c['earL'] = droop + (0.7 * pulse(t, T * 0.8, 0.03))
        c['earR'] = droop + (0.7 * pulse(t, T * 0.81, 0.03))
        c['face'] = 3 if 0.8 < u < 0.93 else 1     # eyes pop open (small pupils) on the jolt

    elif anim == 'wave':
        # waving with the outer arm (the one facing the camera), weight on the other side
        wv = 'R' if name == 'fuwawa' else 'L'
        sg = 1 if wv == 'L' else -1
        osd = 'L' if wv == 'R' else 'R'
        c['drop'] = 0.015 + 0.012 * abs(math.sin(ph * 3))
        c['spine_side'] = -0.06 * sg
        c['head_tilt'] = 0.14 * sg + 0.03 * math.sin(ph * 3)
        c['head_nod'] = -0.03
        w = 0.55 * math.sin(ph * 3)
        c[f'a{wv}'] = ((0.85, 0.3, 0.1), (0.25 + math.sin(w), 0.35, math.cos(w)), (0.25 + math.sin(w * 1.4), 0.3, math.cos(w * 1.4)))
        c[f'a{osd}'] = ((0.28, 0.12, -1.0), (0.1, 0.35, -1.0), None)
        c['wag'] = 0.6 * math.sin(ph * 3)
        c['tail_lift'] = 0.25
        c['earL'] = 0.45 * pulse(t, T * 0.4, 0.05)
        c['earR'] = 0.45 * pulse(t, T * 0.46, 0.05)
        c['face'] = 1 if blink(t, [T * 0.2]) else 0
    return c

# --------------------------------------------------------- secondary
S = dict(
    earL=Spring(300, 9), earR=Spring(280, 9), hair=Spring(160, 7),
    tail=Spring(140, 6), head=Spring(220, 13), sleeveL=Spring(240, 10), sleeveR=Spring(240, 10),
    ears_side=Spring(260, 10),
)
hist = []

def body_height(c):
    return c['z'] - c['drop']

def secondary(t):
    c = channels(t)
    hist.append(c)
    if len(hist) > 3:
        hist.pop(0)
    if len(hist) < 3:
        acc = 0.0; vel = 0.0; side_vel = 0.0
    else:
        h0, h1, h2 = (body_height(x) for x in hist)
        acc = (h2 - 2 * h1 + h0) / dt ** 2
        vel = (h2 - h1) / dt
        side_vel = ((hist[2]['spine_side'] + hist[2]['head_tilt']) - (hist[1]['spine_side'] + hist[1]['head_tilt'])) / dt
    s = {}
    a = max(-30, min(30, acc))
    s['ear'] = None
    s['earL'] = S['earL'].step(a * 0.012 + side_vel * 0.08)
    s['earR'] = S['earR'].step(a * 0.012 - side_vel * 0.08)
    s['hair'] = S['hair'].step(a * 0.010)
    s['tail'] = S['tail'].step(c['wag'] * 0.3 - a * 0.006) - c['wag'] * 0.3
    if 'tail_record' in globals():
        tail_record(c['wag'] + s['tail'])
    s['head'] = S['head'].step(-side_vel * 0.025)
    s['sleeveL'] = S['sleeveL'].step(a * 0.01)
    s['sleeveR'] = S['sleeveR'].step(a * 0.01)
    return c, s

# --------------------------------------------------------- apply pose
AW = None
def aim(pb, d):
    """rotate pose bone so it points along world direction d (minimal rotation)."""
    global AW
    if AW is None:
        AW = arm.matrix_world.to_3x3().normalized().inverted()
    bpy.context.view_layer.update()
    m = pb.matrix.to_3x3().normalized()
    cur = m.col[1].normalized()
    want = (AW @ d).normalized()
    rd = cur.rotation_difference(want).to_matrix()
    local = m.inverted() @ rd @ m
    pb.rotation_euler = (pb.rotation_euler.to_matrix() @ local).to_euler('XYZ')

def apply_body(c, s):
    for b in arm.pose.bones:
        b.rotation_euler = (0, 0, 0); b.location = (0, 0, 0); b.scale = (1, 1, 1)
    arm.scale = Vector((1, 1, 1))
    arm.location = Vector((0, 0, c['z'] - c['drop']))
    # spine & head
    sp = bone('Bone.001')
    rot_world_axis(sp, (1, 0, 0), c['spine_fwd'])
    rot_world_axis(sp, (0, 1, 0), c['spine_side'])
    rot_world_axis(sp, (0, 0, 1), c['spine_twist'])
    hd = bone('Bone.003')
    rot_world_axis(hd, (0, 1, 0), c['head_tilt'] + s['head'] - c['spine_side'] * 0.5)
    rot_world_axis(hd, (1, 0, 0), -c['head_nod'] - c['spine_fwd'] * 0.4)
    rot_world_axis(hd, (0, 0, 1), c['head_turn'])
    # legs: grounded -> IK keeps feet planted; airborne -> free pose
    for side in ('L', 'R'):
        thigh, knee, foot = leg_ik(c['drop'])
        if c['air']:
            thigh, knee, foot = 0.0, 0.0, 0.0
        thigh += c[f'l{side}_thigh']
        knee += c[f'l{side}_knee']
        foot += -c[f'l{side}_knee'] * 0.3
        rot_world_axis(bone(f'Bone_{side}.001'), (1, 0, 0), -thigh)
        rot_world_axis(bone(f'Bone_{side}.002'), (1, 0, 0), knee)
        rot_world_axis(bone(f'Bone_{side}.003'), (1, 0, 0), foot)
    # arms: aim upper arm, forearm and paw along world directions (out, fwd, up)
    for side, sg in (('L', 1), ('R', -1)):
        U, F, H = c['a' + side]
        sleeve = s['sleeve' + side]
        w = lambda d: Vector((sg * d[0], -d[1], d[2]))
        Fv = w(F); Fv.z -= sleeve                      # sleeves lag behind vertical motion
        aim(bone(f'Bone.001_{side}.001'), w(U))
        aim(bone(f'Bone.001_{side}.002'), Fv)
        Hv = w(H) if H else Fv.normalized() + Vector((0, -0.15, -0.25 - sleeve))
        aim(bone(f'Bone.001_{side}.003'), Hv)
    # tail
    if 'tail_pose' in globals():
        tail_pose(c['tail_lift'])
    else:
        rot_world_axis(bone('Bone.006'), (0, 0, 1), c['wag'] + s['tail'])
        rot_world_axis(bone('Bone.006'), (1, 0, 0), -c['tail_lift'])
    # ears (twitch outward/back + spring flop) and back hair
    eL = c['earL'] + s['earL']; eR = c['earR'] + s['earR']
    rot_world_axis(bone('Bone.003_L'), (0, 1, 0), -eL)
    rot_world_axis(bone('Bone.003_L'), (1, 0, 0), 0.4 * eL)
    rot_world_axis(bone('Bone.003_R'), (0, 1, 0), eR)
    rot_world_axis(bone('Bone.003_R'), (1, 0, 0), 0.4 * eR)
    rot_world_axis(bone('Bone.004'), (1, 0, 0), s['hair'])
    tex.image = faces[c['face']]

# --------------------------------------------------------- render
def screen(co):
    v = world_to_camera_view(scene, cam, co)
    return [round(v.x * SIZE, 2), round((1 - v.y) * SIZE, 2)]

for f in range(FR * 2):            # warm springs up for a seamless loop
    secondary(f * dt)
frames = [int(os.environ.get('STILL_FRAME', '0'))] if STILL else list(range(FR))
meta = {}
for f in range(max(frames) + 1):
    c, s = secondary(f * dt)
    if f not in frames:
        continue
    apply_body(c, s)
    bpy.context.view_layer.update()
    mw = arm.matrix_world
    pbn = arm.pose.bones
    meta[f] = {
        'handL': screen(mw @ pbn['Bone.001_L.003'].tail),
        'handR': screen(mw @ pbn['Bone.001_R.003'].tail),
        'head': screen(mw @ pbn['Bone.003'].tail),
    }
    scene.render.filepath = os.path.join(outdir, f"f{f:03d}.png")
    bpy.ops.render.render(write_still=True)
with open(os.path.join(outdir, 'meta.json'), 'w') as fh:
    json.dump(meta, fh)
print("done", outdir)
