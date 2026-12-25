"""Retarget gait and posture, lock both hands to the weapon, bake cloth, save actions.

blender -b --factory-startup -P animate.py -- <Role> <rig.blend> <weapons.blend> <source npz dir> <out.blend>
Source clips are world matrices sampled at 60 Hz by sample_source.py. Output is 30 fps.
"""
import bpy, sys, math
import numpy as np

role, rigf, weapf, srcd, out = sys.argv[sys.argv.index('--') + 1:]
FPS = 30
D2R = math.pi / 180
A = lambda *v: np.array(v, float)


def unit(v):
    return v / max(np.linalg.norm(v), 1e-9)


def perp(v, axis):
    return v - axis * (v @ axis)


def frame(d, hint):
    y = unit(d)
    z = unit(perp(hint, y))
    return np.column_stack([np.cross(y, z), y, z])


def rot(axis, deg):
    a, x = deg * D2R, unit(np.asarray(axis, float))
    K = A([0, -x[2], x[1]], [x[2], 0, -x[0]], [-x[1], x[0], 0])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def log(R):
    c = np.clip((np.trace(R) - 1) / 2, -1, 1)
    a = math.acos(c)
    v = A(R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1])
    return np.zeros(3) if a < 1e-7 else v * (a / (2 * math.sin(a))) if a < 3.1 else unit(v) * a


def exp(v):
    a = np.linalg.norm(v)
    return np.eye(3) if a < 1e-9 else rot(v, a / D2R)


def slerp(P, Q, t):
    return P @ exp(log(P.T @ Q) * t)


def swing(a, b):
    a, b = unit(a), unit(b)
    v = np.cross(a, b)
    s = np.linalg.norm(v)
    return np.eye(3) if s < 1e-8 else rot(v, math.atan2(s, a @ b) / D2R)


def ortho(R):
    u, _, v = np.linalg.svd(R)
    return u @ v


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# char(right, forward, up) -> world. The character faces -Y with its right on -X.
char = lambda r, f, u: A(-r, -f, u)


def aim(yaw, pitch, roll=0):
    """Weapon axes (X right, Y barrel, Z up); yaw turns to the character's left."""
    base = np.column_stack([A(-1, 0, 0), A(0, -1, 0), A(0, 0, 1)])
    return rot((0, 0, 1), yaw) @ base @ rot((1, 0, 0), pitch) @ rot((0, 1, 0), roll)


# grip = right-hand grip relative to the point between the shoulders (right, forward, up).
CFG = {
    'Lancer': dict(src='Wraith', period=.60, lateral=0.0, curl=(58, 72, 18), left=dict(at=(0, 24, 1.2), k=(0, 1, 0), n=(.45, 0, .9)), radius=1.8,
                   muzzle=(0, 75, 9), idle_T=4.0, breath=.9, weapon='SM_Lancer_Rifle', poleR=(.75, -.35, -.75), poleL=(-.55, .1, -.9), lean=0,
                   pose=dict(Idle=((9, 22, -27), (14, -12, -4)), Run=((9, 19, -27), (34, 6, -8)), Attack=((9, 25, -14), (6, 0, 0)), Hit=None)),
    'Vanguard': dict(src='Murdock', period=.7333, lateral=5.5, curl=(8, 8, 5), left=dict(at=(-12.6, 26, 9.5), k=(0, 0, 1), n=(1, 0, 0)), radius=1.9,
                     muzzle=(0, 70, 15), idle_T=3.0, breath=1.2, weapon='SM_Vanguard_Cannon', poleR=(.8, -.6, -.3), poleL=(-.9, -.1, -.4), lean=0,
                     pose=dict(Idle=((21, 9, -48), (8, -8, 0)), Run=((20, 10, -46), (20, 3, 0)), Attack=((20, 13, -43), (3, 0, 0)), Hit=None)),
    'Healer': dict(src='Muriel', period=.6667, lateral=1.0, curl=(62, 78, 25), left=None, radius=1.5,
                   muzzle=(0, 79, 0), idle_T=4.0, breath=.8, weapon='SM_Healer_Staff', poleR=(.7, -.7, -.3), poleL=(-.7, -.7, -.3), lean=0,
                   pose=dict(Idle=((27, 15, -33), (0, 88, 0)), Run=((27, 8, -31), (6, 24, 0)), Attack=((17, 27, -20), (2, 28, 0)), Heal=((17, 25, -12), (4, 56, 0)), Hit=None)),
}[role]

# ---------------------------------------------------------------- rig
bpy.ops.wm.open_mainfile(filepath=rigf)
sc = bpy.context.scene
sc.render.fps, sc.render.fps_base = FPS, 1
rig, ob = bpy.data.objects['Armature'], bpy.data.objects[f'SK_{role}']
with bpy.data.libraries.load(weapf) as (a, b):
    b.objects = [CFG['weapon']]
wob = b.objects[0]
sc.collection.objects.link(wob)

arm = rig.data
order = [b.name for b in arm.bones]
parent = {b.name: b.parent.name if b.parent else None for b in arm.bones}
RR = {b.name: np.array(b.matrix_local.to_3x3()) for b in arm.bones}
RP = {b.name: np.array(b.head_local) for b in arm.bones}
RT = {b.name: np.array(b.tail_local) for b in arm.bones}
H = rig['height']
SPINE = ['pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01', 'head']
chains = {c: [n for n in order if n.startswith(c + '_') and n[len(c) + 1:].isdigit()] for c in rig['cloth']}
length = lambda a, b: np.linalg.norm(RP[a] - RP[b])

# ---------------------------------------------------------------- hands
hand = {}
for s, sg in (('_r', 1), ('_l', -1)):
    f = unit(RP['fingers_01' + s] - RP['hand' + s])
    k = unit(perp(RP['thumb_01' + s] - RP['hand' + s], f))
    n = np.cross(k, f) * sg                                    # palm normal
    hand[s] = dict(F0=np.column_stack([k, f, n]), f=f, k=k, n=n, L=length('hand' + s, 'fingers_01' + s))


def grip_hand(s, at, k, n, Wp, WR):
    """World hand delta and wrist position for a palm placed on a weapon-space grip."""
    h, sg = hand[s], 1 if s == '_r' else -1
    k = unit(np.asarray(k, float))
    n = unit(perp(np.asarray(n, float), k))
    f = np.cross(n, k) * sg
    F = WR @ np.column_stack([k, f, n])
    D = F @ h['F0'].T
    palm = .017 * H + CFG['radius']
    wrist = Wp + WR @ np.asarray(at, float) - (WR @ f) * h['L'] * .88 - (WR @ n) * palm
    return D, wrist


RIGHT = dict(Lancer=dict(k=(0, .22, .97), n=(-1, 0, 0)), Vanguard=dict(k=(0, .2, .98), n=(-1, 0, 0)), Healer=dict(k=(0, 1, 0), n=(-1, 0, 0)))[role]

# Put the weapon and muzzle bones where the closed right hand holds them.
Dw, wr = grip_hand('_r', (0, 0, 0), RIGHT['k'], RIGHT['n'], A(0, 0, 0), np.eye(3))
Wrest_R = Dw.T                                                 # weapon axes in the rest hand
Wrest_P = RP['hand_r'] + Dw.T @ (-wr)
from mathutils import Matrix, Vector
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
for n, p in (('weapon', A(0, 0, 0)), ('Muzzle_01', A(*CFG['muzzle']))):
    e = arm.edit_bones[n]
    e.parent = arm.edit_bones['hand_r' if n == 'weapon' else 'weapon']
    q = Wrest_P + Wrest_R @ p
    e.head = Vector(q)
    e.tail = Vector(q + Wrest_R @ A(0, 10, 0))
    e.align_roll(Vector(Wrest_R @ A(0, 0, 1)))
bpy.ops.object.mode_set(mode='OBJECT')
for n in ('weapon', 'Muzzle_01'):
    b = arm.bones[n]
    RR[n], RP[n], parent[n] = np.array(b.matrix_local.to_3x3()), np.array(b.head_local), b.parent.name
order = [b.name for b in arm.bones]


# ---------------------------------------------------------------- source clips
class Clip:
    def __init__(self, name):
        z = np.load(f'{srcd}/{CFG["src"]}_{name}.npz')
        self.b = list(z['bones'])
        M, R = z['M'], z['rest']
        self.D = M[..., :3, :3] @ np.swapaxes(R[..., :3, :3], -1, -2)
        self.P, self.R0, self.P0 = M[..., :3, 3], R[..., :3, :3], R[..., :3, 3]
        self.n = len(M) - 2                                    # last sample duplicates the loop end

    def at(self, t):
        x = np.clip(t * 60, 0, self.n - 1e-6)
        i, f = int(x), x - int(x)
        P = self.P[i] * (1 - f) + self.P[i + 1] * f
        D = np.array([ortho(p * (1 - f) + q * f) for p, q in zip(self.D[i], self.D[i + 1])])
        return D, P


def mix(a, b, w):
    return np.array([slerp(p, q, w) for p, q in zip(a[0], b[0])]), a[1] * (1 - w) + b[1] * w


def cycle(name, travel):
    """One gait cycle, phase zero at left-foot touchdown, looped by cross-fade."""
    c = Clip(name)
    fl = (c.P[:, c.b.index('foot_l')] - c.P[:, c.b.index('pelvis')]) @ travel
    allp = c.P - c.P[:, :1]
    best = min((np.abs(allp[l:c.n] - allp[:c.n - l]).mean() + (0 if .85 < l / 60 / CFG['period'] < 1.15 else 9e9), l) for l in range(25, min(c.n - 2, 60)))
    err, lag = best
    if err > 4:                                                 # clip is a single cycle already
        lag = c.n
    s0 = int(np.argmax(fl[:min(lag, c.n - 1)]))
    N = round(CFG['period'] * FPS)
    res = []
    for i in range(N):
        t = s0 + lag * i / N
        a = t % c.n if lag == c.n else t
        while a > c.n - 1 and lag != c.n:
            a -= lag
        p = c.at(a / 60)
        w = smooth(.75, 1, i / N)                               # close the seam against the previous cycle
        if lag != c.n and a - lag >= 0 and w > 0:
            p = mix(p, c.at((a - lag) / 60), w)
        res.append(p)
    print('CYCLE %-9s lag %.3f s start %.3f err %.1f frames %d' % (name, lag / 60, s0 / 60, err, N))
    return c, res


def loop_idle(T):
    c = Clip('Idle')
    N = round(T * FPS)
    X = .8
    if c.n / 60 < T + X:
        return c, [c.at(min(i / N, 1) * c.n / 60) for i in range(N)]
    res = []
    for i in range(N):
        t = i / FPS
        p = c.at(X + t)
        w = smooth(T - X, T, t)
        res.append(mix(p, c.at(t - (T - X)), w) if w > 0 else p)
    return c, res


# ---------------------------------------------------------------- pose solving
def limb(a, t, L1, L2, pole):
    d = t - a
    r = np.linalg.norm(d)
    q = min(max(r, abs(L1 - L2) + .5), (L1 + L2) * .996)
    x = d / r
    e = unit(perp(pole, x))
    c = (L1 * L1 + q * q - L2 * L2) / (2 * L1 * q)
    mid = a + x * L1 * c + e * L1 * math.sqrt(max(0, 1 - c * c))
    return mid, a + x * q, e, r / (L1 + L2)


leg_s = {}
SOLE = {}
for _b in ('foot_l', 'ball_l', 'foot_r', 'ball_r'):
    _g = ob.vertex_groups[_b].index
    SOLE[_b] = np.array([v.co[:] for v in ob.data.vertices if v.co.z < .02 * H and any(g.group == _g and g.weight > .5 for g in v.groups)])
    assert len(SOLE[_b]) > 3, _b
stats = {}


def solve(c, D, P, wpose, mod, t):
    """One frame -> world delta rotation and head position per bone."""
    ix = c.b.index
    S = {}
    X = {}
    hip0 = (RP['thigh_l'] + RP['thigh_r']) / 2
    sh0 = (c.P0[ix('thigh_l')] + c.P0[ix('thigh_r')]) / 2
    scale = (length('thigh_l', 'calf_l') + length('calf_l', 'foot_l')) / (np.linalg.norm(c.P0[ix('thigh_l')] - c.P0[ix('calf_l')]) + np.linalg.norm(c.P0[ix('calf_l')] - c.P0[ix('foot_l')]))
    hs = (P[ix('thigh_l')] + P[ix('thigh_r')]) / 2
    ankle0 = (RP['foot_l'][2] + RP['foot_r'][2]) / 2
    sank0 = c.P0[ix('foot_l')][2]
    hip = A(hs[0] * scale, hs[1] * scale, ankle0 + (hs[2] - sank0) * scale) + mod.get('hip', A(0, 0, 0))
    ex = np.eye(3)
    for b in SPINE:
        # Unwind part of a side-on source stance over the spine; neck and head undo it.
        u = {'spine_01': .2, 'spine_02': .35, 'spine_03': .45, 'neck_01': -.5, 'head': -.5}.get(b, 0) * mod.get('unwind', 0)
        ex = mod.get(b, np.eye(3)) @ rot((0, 0, 1), u) @ ex
        S[b] = ex @ D[ix(b)]
    X['pelvis'] = hip + S['pelvis'] @ (RP['pelvis'] - hip0)
    for p, b in zip(SPINE, SPINE[1:]):
        X[b] = X[p] + S[p] @ (RP[b] - RP[p])
    # legs
    for s in '_l', '_r':
        X['thigh' + s] = X['pelvis'] + S['pelvis'] @ (RP['thigh' + s] - RP['pelvis'])
        f0, sf0 = RP['ball' + s] - RP['foot' + s], c.P0[ix('ball' + s)] - c.P0[ix('foot' + s)]
        yaw = math.atan2(sf0[1], sf0[0]) - math.atan2(f0[1], f0[0])
        Y = rot((0, 0, 1), yaw / D2R)
        sa = P[ix('foot' + s)]
        T = A(sa[0] * scale + (1 if s == '_l' else -1) * CFG['lateral'], sa[1] * scale, RP['foot' + s][2] + (sa[2] - c.P0[ix('foot' + s)][2]) * scale)
        S['foot' + s] = D[ix('foot' + s)] @ Y
        S['ball' + s] = D[ix('ball' + s)] @ Y
        sh, sk = P[ix('thigh' + s)], P[ix('calf' + s)]
        # These boots are longer than the source's: keep the whole sole above the floor.
        heel = (SOLE['foot' + s] - RP['foot' + s]) @ S['foot' + s].T
        ball = (SOLE['ball' + s] - RP['ball' + s]) @ S['ball' + s].T + S['foot' + s] @ f0
        T[2] -= min(T[2] + min(heel[:, 2].min(), ball[:, 2].min()), 0)
        toe = D[ix('foot' + s)] @ unit(A(sf0[0], sf0[1], 0))
        ax = unit(sa - sh)
        pole = unit(perp(sk - sh, ax)) * np.linalg.norm(perp(sk - sh, ax)) + unit(perp(toe, ax)) * 6
        L1, L2 = length('thigh' + s, 'calf' + s), length('calf' + s, 'foot' + s)
        kn, an, e, reach = limb(X['thigh' + s], T, L1, L2, pole)
        stats['leg'] = max(stats.get('leg', 0), reach)
        fwd0 = unit(A(f0[0], f0[1], 0))
        for b, d1, d0 in (('thigh', kn - X['thigh' + s], RP['calf' + s] - RP['thigh' + s]), ('calf', an - kn, RP['foot' + s] - RP['calf' + s])):
            S[b + s] = frame(d1, -e) @ frame(d0, -fwd0).T
        X['calf' + s], X['foot' + s] = kn, an
        X['ball' + s] = an + S['foot' + s] @ f0
        if 'kneepad' + s in RP:
            S['kneepad' + s] = slerp(S['thigh' + s], S['calf' + s], .5)
            flex = math.acos(np.clip(unit(kn - X['thigh' + s]) @ unit(an - kn), -1, 1))
            X['kneepad' + s] = kn - S['kneepad' + s] @ fwd0 * (dict(Vanguard=.016, Healer=.002)[role] + .030 * math.sin(flex / 2)) * H
    # weapon
    mid = X['spine_03'] + S['spine_03'] @ ((RP['upperarm_l'] + RP['upperarm_r']) / 2 - RP['spine_03'])
    dC = S['spine_03'] @ mod['chest0'].T
    (r, f, u), ang = wpose
    WR = exp(log(dC) * .45) @ aim(*ang)
    Wp = mid + exp(log(dC) * .7) @ char(r, f, u)
    for s in '_r', '_l':
        cl, ua, la, ha = ('clavicle' + s, 'upperarm' + s, 'lowerarm' + s, 'hand' + s)
        S[cl] = S['spine_03']
        X[cl] = X['spine_03'] + S['spine_03'] @ (RP[cl] - RP['spine_03'])
        L1, L2 = length(ua, la), length(la, ha)
        if s == '_r':
            HD, T = grip_hand(s, (0, 0, 0), RIGHT['k'], RIGHT['n'], Wp, WR)
        elif CFG['left']:
            HD, T = grip_hand(s, CFG['left']['at'], CFG['left']['k'], CFG['left']['n'], Wp, WR)
        else:
            # Free hand: source wrist relative to its shoulder, or an authored reach.
            HD = None
            T = mod.get('left')
            if T is None:
                k = (L1 + L2) / (np.linalg.norm(c.P0[ix('upperarm_l')] - c.P0[ix('lowerarm_l')]) + np.linalg.norm(c.P0[ix('lowerarm_l')] - c.P0[ix('hand_l')]))
                v = (P[ix('hand_l')] - P[ix('upperarm_l')]) * k
                v[0] = max(v[0], 11)
                T = X[cl] + S[cl] @ (RP[ua] - RP[cl]) + v
            else:
                T = mid + dC @ char(*T)
        sh = X[cl] + S[cl] @ (RP[ua] - RP[cl])
        # Shoulder girdle follows long reaches.
        over = np.linalg.norm(T - sh) / (L1 + L2)
        cd = sh - X[cl]
        want = unit(T - X[cl])
        ang = min(22, 60 * max(0, over - .82))
        sw = log(swing(cd, want))
        S[cl] = exp(unit(sw) * min(np.linalg.norm(sw), ang * D2R)) @ S[cl] if np.linalg.norm(sw) > 1e-6 else S[cl]
        sh = X[cl] + S[cl] @ (RP[ua] - RP[cl])
        pole = dC @ char(*CFG['pole' + s[1].upper()])
        el, wr_, e, reach = limb(sh, T, L1, L2, pole)
        stats['arm' + s] = max(stats.get('arm' + s, 0), reach)
        fwd0 = A(0, -1, 0)
        X[ua], X[la], X[ha] = sh, el, wr_
        S[ua] = frame(el - sh, -e) @ frame(RP[la] - RP[ua], fwd0).T
        low = frame(wr_ - el, -e) @ frame(RP[ha] - RP[la], fwd0).T
        if HD is None:
            HD = low @ rot(RP[ha] - RP[la], 0)
        l0 = unit(RP[ha] - RP[la])
        q = Matrix((low.T @ HD).tolist()).to_quaternion()
        tw = 2 * math.atan2(A(q.x, q.y, q.z) @ l0, q.w)
        tw = (tw + math.pi) % (2 * math.pi) - math.pi
        stats['twist' + s] = max(stats.get('twist' + s, 0), abs(tw) / D2R)
        S[la] = low @ rot(l0, tw * .55 / D2R)
        S[ua] = S[ua] @ rot(unit(RP[la] - RP[ua]), tw * .18 / D2R)
        S[ha] = HD
        if 'pauldron' + s in RP:
            S['pauldron' + s] = slerp(S[cl], S[ua], .4)
            X['pauldron' + s] = sh
        # fingers close around the thumb-side axis
        h = hand[s]
        relax = 1 if s == '_r' or role == 'Vanguard' else .35 if role == 'Healer' else .6
        c1, c2, ct = (x * relax for x in CFG['curl'])
        ax = np.cross(h['f'], h['n'])
        S['fingers_01' + s] = HD @ rot(ax, c1)
        S['fingers_02' + s] = HD @ rot(ax, c1 + c2)
        S['thumb_01' + s] = HD @ rot(h['f'], ct * (1 if s == '_r' else -1)) @ rot(ax, ct)
        X['fingers_01' + s] = X[ha] + HD @ (RP['fingers_01' + s] - RP[ha])
        X['fingers_02' + s] = X['fingers_01' + s] + S['fingers_01' + s] @ (RP['fingers_02' + s] - RP['fingers_01' + s])
        X['thumb_01' + s] = X[ha] + HD @ (RP['thumb_01' + s] - RP[ha])
    S['weapon'] = S['hand_r']
    S['Muzzle_01'] = S['hand_r']
    return S, X


# ---------------------------------------------------------------- cloth
def cloth(frames, wind, loop, drag=2.2):
    """Verlet chains with shape memory, leg / torso capsules and column spacing."""
    if not chains:
        return
    cn = list(chains)
    rest = np.array([[RP[b] for b in chains[c]] + [RT[chains[c][-1]]] for c in cn])        # chain, point, xyz
    seg = np.linalg.norm(rest[:, 1:] - rest[:, :-1], axis=2)
    nC, nP = rest.shape[:2]
    ring = [(cn.index(a), cn.index(b)) for a, b in zip(('cloak_front_r', 'cloak_side_r', 'cloak_back_r', 'cloak_back', 'cloak_back_l', 'cloak_side_l'),
                                                       ('cloak_side_r', 'cloak_back_r', 'cloak_back', 'cloak_back_l', 'cloak_side_l', 'cloak_front_l'))] if nC > 1 else []
    gap = {(a, b): np.linalg.norm(rest[a] - rest[b], axis=1) for a, b in ring}
    sub, N = 6, len(frames)
    dt = 1 / (FPS * sub)
    reps = max(1, math.ceil(3.0 * FPS / N)) + 1 if loop else 1
    stiff = np.linspace(90, 22, nP)[None, :, None] * (1 if nC > 1 else .6)
    anchor = lambda i: np.array([(S['spine_03'] @ (rest - RP['spine_03']).reshape(-1, 3).T).T.reshape(rest.shape) + X['spine_03'] for S, X in [frames[i % N]]])[0]
    tgt = [anchor(i) for i in range(N)]
    r_leg = (.052 * H, .040 * H)

    def caps(i):
        S, X = frames[i % N]
        o = [(X['pelvis'], X['spine_03'], .072 * H)] + ([] if loop else [(X['thigh_l'], X['thigh_r'], .085 * H)])
        for s in '_l', '_r':
            o += [(X['thigh' + s], X['calf' + s], r_leg[0]), (X['calf' + s], X['foot' + s], r_leg[1])]
        return o
    C = [caps(i) for i in range(N)]
    # Never push the cloth further out than it already sits in the bind pose.
    bind = [(RP['pelvis'], RP['spine_03'], .072 * H)] + ([] if loop else [(RP['thigh_l'], RP['thigh_r'], .085 * H)]) + [q for s in ('_l', '_r') for q in ((RP['thigh' + s], RP['calf' + s], r_leg[0]), (RP['calf' + s], RP['foot' + s], r_leg[1]))]

    def dist(p, a, b):
        t = np.clip(((p - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
        q = p - (a + t[..., None] * (b - a))
        return q, np.linalg.norm(q, axis=-1)
    rad = [np.minimum(r, dist(rest, a, b)[1] * .95) for a, b, r in bind]
    p = tgt[0].copy()
    v = np.zeros_like(p)
    keep = []
    settle = 0 if loop else 60                                  # one-shots start from hanging cloth
    for step in range(-settle * sub, reps * N * sub):
        i, u = divmod(max(step, 0), sub)
        u /= sub
        a, b = i % N, (i + 1) % N if loop else min(i + 1, N - 1)
        T = tgt[a] * (1 - u) + tgt[b] * u
        if step >= 0 and u == 0 and i >= (reps - 1) * N:
            keep.append(p.copy())
        acc = stiff * (T - p) + A(0, 0, -240) + drag * (wind - v)
        v = (v + acc * dt) * .985
        q = p + v * dt
        q[:, 0] = T[:, 0]
        if nC > 1:                                              # under the shoulder cape the cloak rides on the chest
            q[:, 1] += (T[:, 1] - q[:, 1]) * .5
        for _ in range(3):
            for k in range(nP - 1):
                d = q[:, k + 1] - q[:, k]
                L = np.linalg.norm(d, axis=1, keepdims=True)
                q[:, k + 1] = q[:, k] + d / L * seg[:, k:k + 1]
            for (x, y), g in gap.items():
                d = q[y] - q[x]
                L = np.linalg.norm(d, axis=1)
                corr = (np.clip(L, .7 * g, 1.2 * g) - L) / np.maximum(L, 1e-6) * .5
                corr[0] = 0
                q[x] -= d * corr[:, None]
                q[y] += d * corr[:, None]
            for (c0, c1, _), (d0, d1, _), r in zip(C[a], C[b], rad):
                e, L = dist(q, c0 * (1 - u) + d0 * u, c1 * (1 - u) + d1 * u)
                push = np.maximum(0, r - L)
                push[:, 0] = 0
                q += e / np.maximum(L, 1e-6)[..., None] * push[..., None]
            q[..., 2] = np.maximum(q[..., 2], 3)
        v = (q - p) / dt
        p = q
    if loop:
        err = np.abs(p - keep[0]).max()
        print('   cloth loop residual %.2f cm' % err)
        for i in range(N):
            keep[i] = keep[i] + (keep[0] - p) * smooth(0, 1, i / N)
    for (S, X), q in zip(frames, keep):
        for ci, c in enumerate(cn):
            D = S['spine_03']
            for k, b in enumerate(chains[c]):
                D = swing(D @ (rest[ci, k + 1] - rest[ci, k]), q[ci, k + 1] - q[ci, k]) @ D
                S[b] = D
                X[b] = q[ci, k]


def posture(fs, c, limit):
    """Mean chest rotation, and the yaw to unwind so that the chest turns at most `limit` degrees."""
    m = ortho(np.mean([D[c.b.index('spine_03')] for D, _ in fs], 0))
    yaw = math.atan2(m[1, 0], m[0, 0]) / D2R
    u = min(0, yaw + limit) if yaw < 0 else 0
    return dict(unwind=-u, chest0=rot((0, 0, 1), -u) @ m)


# ---------------------------------------------------------------- clips
idle_c, idle_f = loop_idle(CFG['idle_T'])
IDLE = posture(idle_f, idle_c, 34)
chest_idle = IDLE['chest0']
X_AX = A(1, 0, 0)                                              # +angle about X leans the chest forward
made = {}


def bake(name, frames, loop, wind=A(0, 0, 0), drag=2.2):
    cloth(frames, wind, loop, drag)
    if loop:
        frames = frames + [frames[0]]
    act = bpy.data.actions.new(f'A_{role}_{name}')
    act.use_fake_user = True
    rig.animation_data_create().action = act
    qlast = {}
    for f, (S, X) in enumerate(frames):
        for n in order:
            if n == 'root' or n not in S:
                continue
            pb = rig.pose.bones[n]
            pb.rotation_mode = 'QUATERNION'
            p = parent[n]
            Dp = S.get(p, np.eye(3))
            loc = RR[n].T @ Dp.T @ S[n] @ RR[n]
            q = Matrix(ortho(loc).tolist()).to_quaternion()
            if n in qlast and q.dot(qlast[n]) < 0:
                q.negate()
            qlast[n] = q
            pb.rotation_quaternion = q
            pb.keyframe_insert('rotation_quaternion', frame=f)
            if n == 'pelvis' or n.startswith('kneepad'):
                fk = X[p] + Dp @ (RP[n] - RP[p]) if p in X else RP[n]
                pb.location = (RR[n].T @ Dp.T @ (X[n] - fk)).tolist()
                pb.keyframe_insert('location', frame=f)
    act.use_frame_range = True
    act.frame_start, act.frame_end = 0, len(frames) - 1
    made[name] = len(frames)


breath = lambda t, T: math.sin(2 * math.pi * t / T)
N = len(idle_f)
Ti = N / FPS
g, ang = CFG['pose']['Idle']


def idle_mod(t):
    b, b2 = breath(t, Ti / 2) * CFG['breath'], breath(t - .25, Ti / 2) * CFG['breath']
    return dict(**IDLE, hip=A(0, 0, -.35 * b), spine_02=rot(X_AX, -.8 * b), neck_01=rot(X_AX, .6 * b2)), ((g[0], g[1], g[2] + .5 * b2), (ang[0], ang[1] + .7 * b2, ang[2]))


fr = []
for i, (D, P) in enumerate(idle_f):
    m, w = idle_mod(i / FPS)
    fr.append(solve(idle_c, D, P, w, m, i / FPS))
print('IDLE chest yaw %.0f' % (math.atan2(chest_idle[1, 0], chest_idle[0, 0]) / D2R), {k: round(v, 2) for k, v in stats.items()})
bake('Idle', fr, True)

speeds = {}
for name, src, tr in (('Run_F', 'Jog_Fwd', (0, -1, 0)), ('Run_B', 'Jog_Bwd', (0, 1, 0)), ('Run_L', 'Jog_Left', (1, 0, 0)), ('Run_R', 'Jog_Right', (-1, 0, 0))):
    stats.clear()
    tr = A(*tr)
    c, fs = cycle(src, tr)
    base = posture(fs, c, 22)
    g, ang = CFG['pose']['Run']
    fr = []
    for i, (D, P) in enumerate(fs):
        ph = 2 * math.pi * i / len(fs)
        bob = math.cos(2 * ph - .9)
        fwd = (P[c.b.index('hand_r')] - P[c.b.index('spine_03')]) @ A(0, -1, 0)
        sw = 4.5 * math.sin(ph) if role == 'Healer' else 0
        w = ((g[0], g[1] + sw, g[2] + 1.1 * bob), (ang[0] + 1.5 * math.sin(ph), ang[1] + 1.6 * bob, ang[2]))
        fr.append(solve(c, D, P, w, base, i / FPS))
    # Ground speed of the planted foot decides the play rate in game.
    v = []
    for s in '_l', '_r':
        pos = np.array([X['ball' + s] for _, X in fr])
        vel = -((np.roll(pos, -1, 0) - pos) @ tr) * FPS
        low = pos[:, 2] < pos[:, 2].min() + 2.0
        v += list(vel[low & (vel > 0)])
    speeds[name] = float(np.median(v))
    print('RUN', name, 'speed %.0f cm/s' % speeds[name], {k: round(v, 2) for k, v in stats.items()})
    bake(name, fr, True, -tr * dict(Run_F=330, Run_B=45).get(name, 190), 2.2 if name == 'Run_F' else 4.5)

g, ang = CFG['pose']['Idle']
D0, P0 = idle_f[0]


def kick(t, peak, end):
    """Fast rise, eased return, slight overshoot."""
    if t <= peak:
        return smooth(0, peak, t)
    u = (t - peak) / (end - peak)
    return (1 - smooth(0, 1, min(u * 1.25, 1))) - .10 * math.sin(math.pi * np.clip((u - .55) / .45, 0, 1))


stats.clear()
T_hit = {'Lancer': .5, 'Vanguard': .5333, 'Healer': .5667}[role]
amp = {'Lancer': 1.5, 'Vanguard': 1.15, 'Healer': 1.15}[role]
fr = []
for i in range(round(T_hit * FPS) + 1):
    t = i / FPS
    e, h = amp * kick(t, .08, T_hit), amp * kick(max(0, t - .034), .09, T_hit - .034)
    m0, w0 = idle_mod(0)
    m = dict(**IDLE, hip=m0['hip'] + char(0, (-4.0 if role != 'Healer' else -1.0) * e, -4.5 * e),
             spine_01=rot(X_AX, -5 * e), spine_02=m0['spine_02'] @ rot(X_AX, -8 * e) @ rot((0, 0, 1), -7 * e), spine_03=rot(X_AX, -8 * e) @ rot((0, 0, 1), -8 * e),
             neck_01=m0['neck_01'] @ rot(X_AX, 9 * e - 6 * h), head=rot(X_AX, 12 * e - 14 * h) @ rot((0, 0, 1), 9 * h))
    w = ((w0[0][0] + 1.5 * e, w0[0][1] - 4 * e, w0[0][2] + 3.5 * e), (w0[1][0] - 7 * e, w0[1][1] + (8 if role != 'Healer' else -7) * e, w0[1][2] + 7 * e))
    if i == round(T_hit * FPS):
        m, w = m0, w0
    fr.append(solve(idle_c, D0, P0, w, m, t))
print('HIT', {k: round(v, 2) for k, v in stats.items()})
bake('Hit', fr, False)

stats.clear()
g, ang = CFG['pose']['Attack']
rec = {'Lancer': (4.5, 3.0, 5), 'Vanguard': (7, 2.5, 6), 'Healer': (-9, 2.0, 7)}[role]
T_att = {'Lancer': .4, 'Vanguard': .6, 'Healer': .4667}[role]
fr = []
for i in range(round(T_att * FPS) + 1):
    t = i / FPS
    e = kick(t, .05 if role != 'Healer' else .1, T_att)
    lean = {'Lancer': 5, 'Vanguard': 7, 'Healer': 6}[role]
    m = dict(**IDLE, spine_01=rot(X_AX, lean * .4), spine_02=rot(X_AX, lean * .6 - 2.0 * e), spine_03=rot(X_AX, -2.5 * e) @ rot((0, 0, 1), -2.5 * e), neck_01=rot(X_AX, -lean * .6 + 2 * e),
             left=(-22, 10, -33))
    w = ((g[0], g[1] - rec[0] * e, g[2] + .8 * e), (ang[0], ang[1] + rec[1] * e, ang[2]))
    fr.append(solve(idle_c, D0, P0, w, m, t))
print('ATTACK', {k: round(v, 2) for k, v in stats.items()})
bake('Attack', fr, False)

if role == 'Healer':
    stats.clear()
    g, ang = CFG['pose']['Heal']
    T = 2.0
    fr = []
    for i in range(round(T * FPS)):
        a, b = math.sin(2 * math.pi * i / FPS / T), math.sin(2 * math.pi * i / FPS / T - .8)
        m = dict(**IDLE, spine_01=rot(X_AX, 2), spine_02=rot(X_AX, 2 - 1.5 * a), spine_03=rot(X_AX, -1.5 * b), neck_01=rot(X_AX, -2 + b),
                 left=(-15 - 1.5 * b, 33 + 1.5 * a, -8 + 2.5 * b))
        fr.append(solve(idle_c, D0, P0, ((g[0], g[1] + a, g[2] + 2 * b), (ang[0] + 1.5 * a, ang[1] + 2 * b, 0)), m, i / FPS))
    print('HEAL', {k: round(v, 2) for k, v in stats.items()})
    bake('Heal', fr, True)

wob.parent, wob.parent_type, wob.parent_bone = rig, 'BONE', 'weapon'
wob.matrix_parent_inverse = Matrix.Translation((0, -arm.bones['weapon'].length, 0))
rig['speeds'] = [speeds[k] for k in ('Run_F', 'Run_B', 'Run_L', 'Run_R')]
bpy.ops.wm.save_as_mainfile(filepath=out)
print('BAKED', role, made)
