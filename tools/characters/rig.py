"""Rig one role model in Blender: joints, bone-heat weights, rigid plates, cloth chains.

blender -b --factory-startup -P rig.py -- <Role> <source.fbx> <texture dir> <out.blend>
1 Blender unit = 1 cm. The character faces -Y, its left side is +X.
"""
import bpy, sys, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

role, src, tex, out = sys.argv[sys.argv.index('--') + 1:]
V = Vector

# Joint positions in model units (height = 1), read from gridded renders.
COMMON = ('pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01', 'head', 'head_end')
SIDE = ('clavicle', 'upperarm', 'lowerarm', 'hand', 'fingers_01', 'fingers_end', 'thumb_01', 'thumb_end',
        'thigh', 'calf', 'foot', 'ball', 'toe_end')


def mirror(d):
    return {**{k + '_l': v for k, v in d.items()}, **{k + '_r': (-v[0], v[1], v[2]) for k, v in d.items()}}


SPEC = {
    'Lancer': dict(height=182, center=dict(zip(COMMON, [
        (0, -.040, .600), (0, -.045, .655), (0, -.045, .715), (0, -.030, .780), (0, -.008, .862), (0, -.018, .900), (0, -.025, 1.0)])),
        side={**{k + '_l': v for k, v in dict(clavicle=(.020, -.010, .835), upperarm=(.098, .020, .818), lowerarm=(.127, .045, .682),
              hand=(.147, .052, .548), fingers_01=(.152, .046, .502), fingers_end=(.140, .046, .455), thumb_01=(.136, .030, .520), thumb_end=(.128, .022, .482),
              thigh=(.055, -.030, .570), calf=(.068, .000, .325), foot=(.062, .065, .095), ball=(.108, .030, .025), toe_end=(.145, .005, .012)).items()},
              **{k + '_r': v for k, v in dict(clavicle=(-.020, -.010, .835), upperarm=(-.105, -.012, .818), lowerarm=(-.130, -.002, .682),
              hand=(-.150, -.057, .548), fingers_01=(-.153, -.066, .502), fingers_end=(-.135, -.068, .455), thumb_01=(-.132, -.080, .520), thumb_end=(-.127, -.090, .478),
              thigh=(-.055, -.040, .570), calf=(-.080, -.052, .325), foot=(-.112, .008, .095), ball=(-.123, -.058, .025), toe_end=(-.132, -.098, .012)).items()}}),
    'Vanguard': dict(height=194, center=dict(zip(COMMON, [
        (0, .005, .590), (0, .005, .650), (0, .010, .715), (0, .015, .785), (0, .005, .858), (0, -.008, .895), (0, -.015, 1.0)])),
        side=mirror(dict(clavicle=(.035, .010, .835), upperarm=(.128, .018, .822), lowerarm=(.188, .035, .683), hand=(.212, -.012, .545),
              fingers_01=(.212, -.036, .497), fingers_end=(.175, -.036, .470), thumb_01=(.185, -.045, .520), thumb_end=(.165, -.060, .490),
              thigh=(.078, .015, .555), calf=(.115, .000, .345), foot=(.145, .040, .125), ball=(.150, -.065, .030), toe_end=(.150, -.125, .020)))),
    'Healer': dict(height=182, center=dict(zip(COMMON, [
        (0, -.075, .610), (0, -.080, .660), (0, -.083, .715), (0, -.080, .770), (0, -.066, .843), (0, -.078, .885), (0, -.080, .985)])),
        side=mirror(dict(clavicle=(.015, -.072, .825), upperarm=(.075, -.058, .808), lowerarm=(.137, -.058, .700), hand=(.206, -.082, .618),
              fingers_01=(.240, -.090, .568), fingers_end=(.265, -.090, .520), thumb_01=(.222, -.108, .585), thumb_end=(.232, -.122, .545),
              thigh=(.045, -.072, .575), calf=(.045, -.070, .365), foot=(.050, -.038, .100), ball=(.050, -.095, .022), toe_end=(.050, -.138, .010)))),
}
S = SPEC[role]
H = S['height']

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.import_scene.fbx(filepath=src)
sc.unit_settings.system = 'METRIC'
sc.unit_settings.scale_length = 0.01
ob = next(o for o in sc.objects if o.type == 'MESH')
ob.data.transform(Matrix.Scale(H, 4) @ ob.matrix_world)
ob.parent = None
ob.matrix_world = Matrix()
for o in list(sc.objects):
    if o is not ob:
        bpy.data.objects.remove(o)
ob.name = ob.data.name = f'SK_{role}'
me = ob.data
P = np.array([v.co[:] for v in me.vertices])

# Welded islands, largest first.
par = list(range(len(P)))
def find(a):
    while par[a] != a:
        par[a] = par[par[a]]
        a = par[a]
    return a
for e in me.edges:
    a, b = map(find, e.vertices)
    par[a] = b
groups = {}
for i in range(len(P)):
    groups.setdefault(find(i), []).append(i)
isl = [np.array(g) for g in sorted(groups.values(), key=len, reverse=True)]
side_of = lambda i: 'l' if P[isl[i], 0].mean() > 0 else 'r'

J = {k: V(v) * H for k, v in {**S['center'], **S['side']}.items()}

# Pull elbows, wrists, knees and ankles to the middle of the flesh along Y.
cloth = {'Lancer': [2], 'Vanguard': [13, 14], 'Healer': [1, 2, 11, 12]}[role]
skip = set(i for c in cloth for i in isl[c].tolist())
polys = [tuple(p.vertices) for p in me.polygons if p.vertices[0] not in skip]
bvh = BVHTree.FromPolygons([V(p) for p in P], polys)
for k in ('upperarm', 'lowerarm', 'hand', 'thigh', 'calf', 'foot'):
    for s in '_l', '_r':
        p, y, hits = J[k + s], -100.0, []
        while True:
            h = bvh.ray_cast(V((p.x, y, p.z)), V((0, 1, 0)))
            if h[0] is None:
                break
            hits.append(h[0].y)
            y = h[0].y + 1e-3
        pairs = [(a, b) for a, b in zip(hits[::2], hits[1::2]) if b - a > .4]
        if pairs:
            m = min((0.5 * (a + b) for a, b in pairs), key=lambda m: abs(m - p.y))
            print('JOINT %-11s y %.1f -> %.1f' % (k + s, p.y, m))
            if k in ('lowerarm', 'hand', 'calf') and abs(m - p.y) < 6:
                p.y = m

if role == 'Healer':
    # The top of the cloak is hidden under the shoulder cape. Tuck it in so that moving
    # arms cannot push it through the cape.
    capeb = BVHTree.FromPolygons([V(p) for p in P], [tuple(p.vertices) for p in me.polygons if p.vertices[0] in set(isl[2].tolist())])
    bodyb = BVHTree.FromPolygons([V(p) for p in P], [tuple(p.vertices) for p in me.polygons if p.vertices[0] in set(isl[0].tolist())])
    moved = 0
    for i in isl[1]:
        p = V(P[i])
        k = min(max((p.z / H - .625) / .045, 0), 1)
        d = V((p.x, p.y + 13, 0))
        if k == 0 or d.length < 9:
            continue
        d.normalize()
        if capeb.ray_cast(p, d, 25)[0] is None and p.z < .70 * H:
            continue
        hit = bodyb.ray_cast(p, -d, 40)
        room = max(0, (hit[3] if hit[0] else 12) - 1.0)
        me.vertices[int(i)].co = p - d * min(5.5, room) * k
        moved += 1
    # Slim the upper arm where the cape covers it.
    for s in '_l', '_r':
        a, b = np.array(J['upperarm' + s]), np.array(J['lowerarm' + s])
        ax = (b - a) / np.linalg.norm(b - a)
        for i in isl[0]:
            t = (P[i] - a) @ ax / np.linalg.norm(b - a)
            c = a + ax * np.linalg.norm(b - a) * np.clip(t, 0, 1)
            r = P[i] - c
            if -.1 < t < .95 and np.linalg.norm(r) < 8 and abs(P[i][0]) > .07 * H and (r[1] > 0 or r[2] > 0) and capeb.ray_cast(V(P[i]), V(r).normalized(), 12)[0]:
                me.vertices[int(i)].co = V(P[i] - r * .42 * min(1, (t + .1) / .25, (.95 - t) / .2))
                moved += 1
    print('TUCK cloak verts', moved)
    P = np.array([v.co[:] for v in me.vertices])

# ---------------------------------------------------------------- armature
arm = bpy.data.armatures.new('Armature')
rig = bpy.data.objects.new('Armature', arm)
sc.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
eb = arm.edit_bones


def bone(name, a, b, parent, hint, deform=True):
    e = eb.new(name)
    e.head, e.tail = a, b
    e.align_roll(V(hint))
    e.parent = eb[parent] if parent else None
    e.use_deform = deform
    return e


fwd, up = (0, -1, 0), (0, 0, 1)
bone('root', (0, 0, 0), (0, 0, 12), None, fwd, False)
chain = ['pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01', 'head', 'head_end']
for a, b, p in zip(chain, chain[1:], ['root'] + chain):
    bone(a, J[a], J[b], p, fwd)
for s in '_l', '_r':
    for a, b, p, h in (('clavicle', 'upperarm', 'spine_03', fwd), ('upperarm', 'lowerarm', 'clavicle', fwd), ('lowerarm', 'hand', 'upperarm', fwd),
                       ('hand', 'fingers_01', 'lowerarm', fwd), ('thigh', 'calf', 'pelvis', fwd), ('calf', 'foot', 'thigh', fwd),
                       ('foot', 'ball', 'calf', up), ('ball', 'toe_end', 'foot', up)):
        bone(a + s, J[a + s], J[b + s], p + ('' if p in ('pelvis', 'spine_03') else s), h)
    # Two finger joints shared by the four fingers, plus a thumb: enough to close on a grip.
    f0, f1 = J['fingers_01' + s], J['fingers_end' + s]
    bone('fingers_01' + s, f0, f0.lerp(f1, .45), 'hand' + s, fwd)
    bone('fingers_02' + s, f0.lerp(f1, .45), f1, 'fingers_01' + s, fwd)
    bone('thumb_01' + s, J['thumb_01' + s], J['thumb_end' + s], 'hand' + s, fwd)
# Weapon frame: Blender bone Y = barrel / shaft direction.
bone('weapon', J['hand_r'], J['hand_r'] + V((0, -20, 0)), 'root', up, False)
bone('Muzzle_01', J['hand_r'] + V((0, -60, 0)), J['hand_r'] + V((0, -65, 0)), 'weapon', up, False)

knee_isl = {'Vanguard': (13, 14), 'Healer': (11, 12)}.get(role, ())
for i in knee_isl:
    s = '_' + side_of(i)
    c = J['calf' + s]
    bone('kneepad' + s, c, c + V((0, -8, 0)), 'thigh' + s, up)
if role == 'Vanguard':
    for i in (4, 5):
        s = '_' + side_of(i)
        u = J['upperarm' + s]
        bone('pauldron' + s, u, u + V((math.copysign(12, u.x), 0, 0)), 'clavicle' + s, up)

cloth_chains = {}
if role == 'Lancer':
    q = P[isl[2]]
    z = np.linspace(q[:, 2].max() - 1, q[:, 2].min(), 6)
    pts = [V(q[np.argsort(abs(q[:, 2] - h))[:10]].mean(0)) for h in z]
    cloth_chains['tail'] = pts
if role == 'Healer':
    q = P[isl[1]]
    q = q[(np.hypot(q[:, 0], q[:, 1] + 13) > 14)]
    # Columns around the body: angle measured from the back (+Y), positive to the left.
    for name, deg in (('back', 0), ('back_l', 38), ('back_r', -38), ('side_l', 78), ('side_r', -78), ('front_l', 118), ('front_r', -118)):
        a = math.radians(deg)
        d = np.array([math.sin(a), math.cos(a)])
        pts = []
        for h in np.linspace(.74, .07, 6) * H:
            w = q[abs(q[:, 2] - h) < 7]
            rel = w[:, :2] - np.array([0, -13])
            ang = rel @ d / np.maximum(np.linalg.norm(rel, axis=1), 1e-3)
            w = w[ang > np.cos(np.radians(22))]
            pts.append(V((*w[:, :2].mean(0), h)) if len(w) else None)
        have = [i for i, p in enumerate(pts) if p]
        for i, p in enumerate(pts):
            if p is None:
                j = min(have, key=lambda k: abs(k - i))
                pts[i] = V((pts[j].x, pts[j].y, np.linspace(.74, .07, 6)[i] * H))
        cloth_chains['cloak_' + name] = pts
for n, pts in cloth_chains.items():
    prev = 'spine_03'
    for i, (a, b) in enumerate(zip(pts, pts[1:]), 1):
        bone(f'{n}_{i:02d}', a, b, prev, (0, 1, 0))
        prev = f'{n}_{i:02d}'
bpy.ops.object.mode_set(mode='OBJECT')
rig['cloth'] = list(cloth_chains)
rig['height'] = H

# ---------------------------------------------------------------- weights
extra = [b.name for b in arm.bones if b.name.startswith(('kneepad', 'pauldron', 'cloak', 'tail', 'fingers', 'thumb'))]
for n in extra:
    arm.bones[n].use_deform = False
bpy.ops.object.select_all(action='DESELECT')
ob.select_set(True)
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.parent_set(type='ARMATURE_AUTO')
for n in extra:
    arm.bones[n].use_deform = True
names = [b.name for b in arm.bones if b.use_deform]
ix = {n: i for i, n in enumerate(names)}
W = np.zeros((len(P), len(names)))
gname = {g.index: g.name for g in ob.vertex_groups}
for v in me.vertices:
    for g in v.groups:
        if gname[g.group] in ix:
            W[v.index, ix[gname[g.group]]] = g.weight
print('HEAT unweighted verts', int((W.sum(1) < 1e-4).sum()), 'of', len(P))


def segdist(p, a, b):
    a, b = np.array(a), np.array(b)
    t = np.clip(((p - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
    return np.linalg.norm(p - (a + t[:, None] * (b - a)), axis=1)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def rigid(i, name):
    W[isl[i]] = 0
    W[isl[i], ix[name]] = 1


def by_distance(idx, bones, power=4):
    d = np.stack([segdist(P[idx], arm.bones[b].head_local, arm.bones[b].tail_local) for b in bones], 1)
    w = 1 / np.maximum(d, .3) ** power
    W[idx] = 0
    W[np.ix_(idx, [ix[b] for b in bones])] = w / w.sum(1, keepdims=True)


bad = np.where(W.sum(1) < 1e-4)[0]
if len(bad):
    by_distance(bad, [n for n in names if n not in extra])


def allow(idx, bones):
    keep = np.zeros(len(names), bool)
    keep[[ix[b] for b in bones]] = True
    W[np.ix_(idx, np.where(~keep)[0])] = 0
    z = idx[W[idx].sum(1) < 1e-3]
    if len(z):
        by_distance(z, bones)


def armset(s):
    return [b + s for b in ('clavicle', 'upperarm', 'lowerarm', 'hand')]


def close_hand(idx, s):
    """Split hand weight into finger and thumb joints along the finger direction."""
    a, b = np.array(J['fingers_01' + s]), np.array(J['fingers_end' + s])
    ax = b - a
    L = np.linalg.norm(ax)
    ax /= L
    t = (P[idx] - a) @ ax / L
    dt = segdist(P[idx], J['thumb_01' + s], J['thumb_end' + s])
    df = segdist(P[idx], J['fingers_01' + s], J['fingers_end' + s])
    th = smooth(-.6, .6, df - dt) * smooth(0.0, .35, ((P[idx] - np.array(J['thumb_01' + s])) @ np.array((J['thumb_end' + s] - J['thumb_01' + s]).normalized())) / L + .15)
    f = smooth(-.12, .12, t)
    f2 = smooth(.35, .55, t)
    hand = W[idx, ix['hand' + s]].copy()
    W[idx, ix['thumb_01' + s]] = hand * th
    W[idx, ix['fingers_01' + s]] = hand * (1 - th) * f * (1 - f2)
    W[idx, ix['fingers_02' + s]] = hand * (1 - th) * f * f2
    W[idx, ix['hand' + s]] = hand * (1 - th) * (1 - f)


legs = lambda s: [b + s for b in ('thigh', 'calf', 'foot', 'ball')]
torso = ['pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01', 'head']
if role == 'Lancer':
    rigid(1, 'head')
    b = isl[0]
    # The arms hang next to the hips. Below the armpit they are separate surface patches,
    # so flood fill decides what is arm; distance alone would grab the thigh holster.
    low = set(b[P[b, 2] < .72 * H].tolist())
    adj = {i: [] for i in low}
    for e in me.edges:
        i, j = e.vertices
        if i in low and j in low:
            adj[i].append(j)
            adj[j].append(i)
    armv = {'_l': [], '_r': []}
    while low:
        st = [low.pop()]
        patch = list(st)
        while st:
            for j in adj[st.pop()]:
                if j in low:
                    low.remove(j)
                    st.append(j)
                    patch.append(j)
        q = P[patch]
        for s in '_l', '_r':
            if segdist(q, J['lowerarm' + s], J['hand' + s]).mean() < .06 * H and abs(q[:, 0]).mean() > .11 * H and q[:, 2].min() > .44 * H:
                armv[s] += patch
    for s in '_l', '_r':
        ia = np.array(armv[s])
        print('ARM patch', s, len(ia), 'z %.2f..%.2f' % (P[ia, 2].min() / H, P[ia, 2].max() / H))
        allow(ia, armset(s))
        nota = np.setdiff1d(b[P[b, 2] < .72 * H], ia)
        W[np.ix_(nota, [ix[k + s] for k in ('upperarm', 'lowerarm', 'hand')])] = 0
        close_hand(ia[P[ia, 2] < .56 * H], s)
    z = P[b, 2] / H
    empty = b[W[b].sum(1) < 1e-3]
    if len(empty):
        by_distance(empty, torso[:4] + legs('_l') + legs('_r'))
    for s in '_l', '_r':
        W[np.ix_(b[z > .66], [ix[k] for k in legs(s)])] = 0
    # Scarf collar follows the chest, not the head.
    r = np.hypot(P[b, 0], P[b, 1] + .008 * H) / H
    collar = b[(z > .815) & (r > .034) & (z > .86 - .35 * np.clip(r - .05, 0, 1))]
    W[np.ix_(collar, [ix['head'], ix['neck_01']])] *= .25
elif role == 'Vanguard':
    allow(isl[3], ['neck_01', 'head'])
    t = smooth(.862, .880, P[isl[3], 2] / H)
    W[isl[3]] = 0
    W[isl[3], ix['head']] = t
    W[isl[3], ix['neck_01']] = 1 - t
    for i in (1, 2):
        s = '_' + side_of(i)
        by = armset(s)
        allow(isl[i], by)
        W[isl[i], ix['clavicle' + s]] *= .3
        low = isl[i][P[isl[i], 2] < .56 * H]
        close_hand(low, s)
    for i in (4, 5):
        rigid(i, 'pauldron_' + side_of(i))
    for i in range(6, 13):
        rigid(i, 'pelvis')
    allow(isl[0], torso + ['clavicle_l', 'clavicle_r'] + legs('_l') + legs('_r'))
    z = P[isl[0], 2] / H
    W[np.ix_(isl[0], [ix['head']])] = 0
else:
    for i in (3, 4):
        s = '_' + side_of(i)
        t = smooth(-.05, .05, (P[isl[i]] - np.array(J['hand' + s])) @ np.array((J['fingers_01' + s] - J['hand' + s]).normalized()) / 10)
        W[isl[i]] = 0
        W[isl[i], ix['hand' + s]] = t
        W[isl[i], ix['lowerarm' + s]] = 1 - t
        close_hand(isl[i], s)
    for i in (5, 6, 13):
        rigid(i, 'pelvis')
    for i in (7, 9):
        rigid(i, 'foot_' + side_of(i))
    for i in (8, 10):
        rigid(i, 'calf_' + side_of(i))
    # Hood and shoulder cape.
    b = isl[2]
    z, x = P[b, 2] / H, abs(P[b, 0]) / H
    W[b] = 0
    head = smooth(.835, .885, z)
    armw = .92 * smooth(.050, .105, x) * (1 - head)
    back = smooth(0.005, .04, P[b, 1] / H) * smooth(.80, .68, z)
    for s, m in (('_l', P[b, 0] > 0), ('_r', P[b, 0] <= 0)):
        W[b, ix['upperarm' + s]] = armw * m * (1 - .45 * back)
    W[b, ix['head']] = head * .85
    W[b, ix['neck_01']] = head * .15
    W[b, ix['spine_03']] = 1 - W[b].sum(1)
for i in knee_isl:
    rigid(i, 'kneepad_' + side_of(i))

# Cloth: bilinear weights between neighbouring chains and segments.
if role == 'Lancer':
    b = isl[2]
    W[b] = 0
    pts = np.array([p[:] for p in cloth_chains['tail']])
    f = np.interp(-P[b, 2], -pts[:, 2], np.arange(6)) - .5
    for k in range(5):
        W[b, ix[f'tail_{k + 1:02d}']] = np.clip(1 - abs(np.clip(f, 0, 4) - k), 0, 1)
    top = smooth(.8, 0, np.clip(f + .5, 0, 1))
    W[b] *= (1 - top)[:, None]
    W[b, ix['spine_03']] += top
if role == 'Healer':
    b = isl[1]
    body = BVHTree.FromPolygons([V(p) for p in P], [tuple(p.vertices) for p in me.polygons if p.vertices[0] in set(isl[0].tolist())])
    dist = np.array([body.find_nearest(V(p))[3] or 99 for p in P[b]])
    order = [('cloak_front_r', -118), ('cloak_side_r', -78), ('cloak_back_r', -38), ('cloak_back', 0), ('cloak_back_l', 38), ('cloak_side_l', 78), ('cloak_front_l', 118)]

    def column_weights(idx):
        ang = np.degrees(np.arctan2(P[idx, 0], P[idx, 1] + 13))
        fa = np.interp(ang, [a for _, a in order], np.arange(len(order)))
        f = np.clip(np.interp(-P[idx, 2] / H, -np.linspace(.74, .07, 6), np.arange(6)) - .5, 0, 4)
        w = np.zeros((len(idx), len(names)))
        for c, (n, _) in enumerate(order):
            for k in range(5):
                w[:, ix[f'{n}_{k + 1:02d}']] = np.clip(1 - abs(fa - c), 0, 1) * np.clip(1 - abs(f - k), 0, 1)
        return w
    W[b] = column_weights(b)
    # The shoulder cape lies on the cloak: its chest share moves with the same columns.
    cape = isl[2]
    share = W[cape, ix['spine_03']] * smooth(.765, .70, P[cape, 2] / H)
    W[cape, ix['spine_03']] -= share
    W[cape] += column_weights(cape) * share[:, None]
    top = smooth(.70, .765, P[b, 2] / H)
    W[b] *= (1 - top)[:, None]
    W[b, ix['spine_03']] += top
    z = P[b, 2] / H
    belt = smooth(.022 * H, .010 * H, dist) * smooth(.555, .575, z) * smooth(.715, .695, z)
    print('BELT verts', int((belt > .5).sum()))
    W[b] *= (1 - belt)[:, None]
    W[b, ix['pelvis']] += belt

if role == 'Healer':
    # Cape and cloak are thin double shells lying on each other. Average weights in space
    # (not along edges) so lining, outer side and the layer below all move alike.
    sel = np.concatenate([isl[1][(P[isl[1], 2] > .58 * H) & (belt < .05)], isl[2][P[isl[2], 2] < .82 * H]])
    d2 = ((P[sel][:, None] - P[sel][None]) ** 2).sum(2)
    K = np.exp(-d2 / (2 * 3.2 ** 2))
    new = (K @ (W[sel] / np.maximum(W[sel].sum(1, keepdims=True), 1e-9))) / K.sum(1, keepdims=True)
    k = smooth(.58, .64, P[sel, 2] / H)[:, None] * smooth(.82, .78, P[sel, 2] / H)[:, None]
    W[sel] = W[sel] * (1 - k) + new * k
    # Cloth lying on the upper arm has to lift with it.
    for s in '_l', '_r':
        a = .7 * smooth(.062 * H, .036 * H, segdist(P[sel], J['upperarm' + s], J['lowerarm' + s])) * smooth(.80, .77, P[sel, 2] / H)
        W[sel] *= (1 - a)[:, None]
        W[sel, ix['upperarm' + s]] += a

# Laplacian smoothing on the large soft island only, then 4 influences.
nb = [[] for _ in range(len(P))]
for e in me.edges:
    a, b = e.vertices
    nb[a].append(b)
    nb[b].append(a)
soft = np.concatenate([isl[0]] + ([isl[1], isl[2]] if role in ('Healer', 'Vanguard') else []))
W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
for _ in range(3):
    N = W.copy()
    for i in soft:
        N[i] = .5 * W[i] + .5 * W[nb[i]].mean(0)
    W = N
W[W < np.sort(W, 1)[:, [-4]]] = 0
W[W < .01] = 0
W /= W.sum(1, keepdims=True)
ob.vertex_groups.clear()
for n in names:
    g = ob.vertex_groups.new(name=n)
    for i in np.where(W[:, ix[n]] > 0)[0]:
        g.add([int(i)], float(W[i, ix[n]]), 'REPLACE')
print('WEIGHTS max influences', int((W > 0).sum(1).max()), 'min sum %.4f' % W.sum(1).min())

# ---------------------------------------------------------------- preview material
m = bpy.data.materials.new(f'M_{role}')
nt = m.node_tree
bsdf = nt.nodes['Principled BSDF']
im = [nt.nodes.new('ShaderNodeTexImage') for _ in range(2)]
for n, k in zip(im, ('BaseColor', 'Mask')):
    n.image = bpy.data.images.load(f'{tex}/T_{role}_{k}.png')
im[1].image.colorspace_settings.name = 'Non-Color'
sep = nt.nodes.new('ShaderNodeSeparateColor')
team = nt.nodes.new('ShaderNodeRGB')
team.name = 'TeamColor'
team.outputs[0].default_value = (.05, .25, 1, 1)
mix = nt.nodes.new('ShaderNodeMix')
mix.data_type, mix.blend_type = 'RGBA', 'MULTIPLY'
L = nt.links.new
L(im[1].outputs[0], sep.inputs[0])
L(sep.outputs[0], mix.inputs[0])
L(im[0].outputs[0], mix.inputs[6])
L(team.outputs[0], mix.inputs[7])
L(mix.outputs[2], bsdf.inputs['Base Color'])
L(sep.outputs[2], bsdf.inputs['Roughness'])
L(team.outputs[0], bsdf.inputs['Emission Color'])
L(sep.outputs[1], bsdf.inputs['Emission Strength'])
me.materials.clear()
me.materials.append(m)
bpy.ops.wm.save_as_mainfile(filepath=out)
print('SAVED', out)
