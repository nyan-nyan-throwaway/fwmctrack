"""Turn the single-bone tail into a smooth 4-bone chain at render time.

* subdivides the tail faces so the mesh can actually bend smoothly
* splits bone 'Bone.006' into a connected chain Bone.006 -> tail.1 -> tail.2 -> tail.3
* re-skins tail vertices with overlapping weights along the chain
* tail_pose(wag, lift): drives the chain as a travelling wave (each segment
  follows the one before it a little later, so the wag whips through to the tip)

Executed inside render_anim.py (needs bpy, arm, mesh in globals). The original
.blend file is never modified.
"""
import bmesh, math

TAIL = 'Bone.006'
N = 4
CHAIN = [TAIL] + [f'tail.{i}' for i in range(1, N)]

def _build():
    b = arm.data.bones[TAIL]
    head, tail = b.head_local.copy(), b.tail_local.copy()
    axis = tail - head
    L = axis.length
    u = axis.normalized()
    mw = mesh.matrix_world
    am = arm.matrix_world.inverted()

    # 1) subdivide faces that belong only to the tail
    gi = mesh.vertex_groups[TAIL].index
    bm = bmesh.new()
    bm.from_mesh(mesh.data)
    dl = bm.verts.layers.deform.verify()
    tailv = {v for v in bm.verts if v[dl].get(gi, 0) > 0.5}
    faces = [f for f in bm.faces if all(v in tailv for v in f.verts)]
    edges = list({e for f in faces for e in f.edges})
    if edges:
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=2, use_grid_fill=True)
    bm.to_mesh(mesh.data)
    bm.free()
    mesh.data.update()

    # 2) split the bone into a chain
    bpy.context.view_layer.objects.active = arm
    for o in bpy.context.selected_objects:
        o.select_set(False)
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    first = eb[TAIL]
    roll = first.roll
    pts = [head + axis * (i / N) for i in range(N + 1)]
    first.tail = pts[1]
    prev = first
    for i in range(1, N):
        nb = eb.new(CHAIN[i])
        nb.head, nb.tail, nb.roll = pts[i], pts[i + 1], roll
        nb.parent = prev
        nb.use_connect = True
        prev = nb
    bpy.ops.object.mode_set(mode='OBJECT')

    # 3) re-skin: overlapping hat weights along the tail
    groups = [mesh.vertex_groups[TAIL]] + [mesh.vertex_groups.get(n) or mesh.vertex_groups.new(name=n) for n in CHAIN[1:]]
    for v in mesh.data.vertices:
        w = 0.0
        for g in v.groups:
            if g.group == gi:
                w = g.weight
        if w <= 0:
            continue
        p = am @ (mw @ v.co)                      # armature rest space
        s = max(0.0, (p - head).dot(u) / L) * N   # 0..N along the chain (tip may exceed N)
        raw = [max(0.0, 1 - abs(s - (i + 0.5)) / 1.0) for i in range(N)]
        if s >= N - 0.5:
            raw = [0.0] * (N - 1) + [1.0]
        if s <= 0.5:
            raw = [1.0] + [0.0] * (N - 1)
        tot = sum(raw) or 1.0
        for i, g in enumerate(groups):
            g.add([v.index], w * raw[i] / tot, 'REPLACE')
    for pbn in arm.pose.bones:
        pbn.rotation_mode = 'XYZ'

_build()

# history of the overall wag angle, one entry per simulated frame
TAIL_HIST = []

def tail_record(wag):
    TAIL_HIST.append(wag)
    if len(TAIL_HIST) > 64:
        TAIL_HIST.pop(0)

def _delayed(frames_back):
    if not TAIL_HIST:
        return 0.0
    i = len(TAIL_HIST) - 1 - frames_back
    i0 = max(0, int(math.floor(i)))
    i1 = max(0, min(len(TAIL_HIST) - 1, i0 + 1))
    f = i - math.floor(i)
    return TAIL_HIST[i0] * (1 - f) + TAIL_HIST[i1] * f

def tail_pose(lift, delay=1.4, curl=0.12):
    """apply the chain pose. Absolute angle of segment i is the wag from i*delay
    frames ago (a little stronger toward the tip); each bone gets the difference."""
    prev_abs = 0.0
    n = len(CHAIN)
    for i, name in enumerate(CHAIN):
        a = _delayed(i * delay) * (0.55 + 0.25 * i)
        b = bone(name)
        rot_world_axis(b, (0, 0, 1), a - prev_abs)
        # lift spread over the chain, plus a soft upward curl toward the tip
        rot_world_axis(b, (1, 0, 0), -(lift / n) - curl * (i / (n - 1)))
        prev_abs = a
