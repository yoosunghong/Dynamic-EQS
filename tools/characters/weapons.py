"""Model the three role weapons.

blender -b --factory-startup -P weapons.py -- <out dir> [preview dir]
Local frame: +Y barrel / shaft, +Z up, +X right, origin = right-hand grip, 1 unit = 1 cm.
Every face samples one cell of a shared palette, so weapons use the character material.
"""
import bpy, bmesh, sys, math
import numpy as np
from mathutils import Vector as V, Matrix

args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]
DARK, STEEL, PLATE, TEAM, GLOW, BLACK = range(6)
# base grey, team, glow, roughness
PALETTE = [(.075, 0, 0, .55), (.30, 0, 0, .32), (.62, .18, 0, .42), (.72, 1, 0, .45), (.95, 1, 1, .3), (.02, 0, 0, .8)]


class Mesh:
    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')

    def add(self, part, mat, bevel=0.0, m=Matrix()):
        if bevel:
            sharp = [e for e in part.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > .5]
            bmesh.ops.bevel(part, geom=sharp, offset=bevel, segments=1, affect='EDGES', profile=.5)
        bmesh.ops.recalc_face_normals(part, faces=part.faces)
        part.transform(m)
        base = {}
        for v in part.verts:
            base[v] = self.bm.verts.new(v.co)
        for f in part.faces:
            g = self.bm.faces.new([base[v] for v in f.verts])
            g.smooth = False
            for l in g.loops:
                l[self.uv].uv = ((mat + .5) / 8, .5)
        part.free()

    def profile(self, pts, x0, x1, mat, bevel=.35, m=Matrix()):
        """Extrude a (y, z) polygon from x0 to x1."""
        b = bmesh.new()
        lo = [b.verts.new((x0, y, z)) for y, z in pts]
        hi = [b.verts.new((x1, y, z)) for y, z in pts]
        b.faces.new(lo)
        b.faces.new(hi[::-1])
        for i in range(len(pts)):
            j = (i + 1) % len(pts)
            b.faces.new((lo[i], hi[i], hi[j], lo[j]))
        self.add(b, mat, bevel, m)

    def box(self, c, s, mat, bevel=.35, m=Matrix()):
        y, z, h, d = c[1], c[2], s[1] / 2, s[2] / 2
        self.profile([(y - h, z - d), (y + h, z - d), (y + h, z + d), (y - h, z + d)], c[0] - s[0] / 2, c[0] + s[0] / 2, mat, bevel, m)

    def lathe(self, rings, mat, n=12, c=(0, 0), m=Matrix()):
        """Revolve (y, radius) rings around the Y axis through (x, z) = c."""
        b = bmesh.new()
        rs = []
        for y, r in rings:
            rs.append([b.verts.new((c[0] + r * math.cos(2 * math.pi * (i + .5) / n), y, c[1] + r * math.sin(2 * math.pi * (i + .5) / n))) for i in range(n)])
        for a, d in zip(rs, rs[1:]):
            for i in range(n):
                b.faces.new((a[i], a[(i + 1) % n], d[(i + 1) % n], d[i]))
        b.faces.new(rs[0])
        b.faces.new(rs[-1][::-1])
        self.add(b, mat, 0, m)

    def arc(self, R, a0, a1, w, t, mat, y=0, n=14, taper=.25, m=Matrix()):
        """Blade-like arc in the XY plane centred on (0, y)."""
        b = bmesh.new()
        rs = []
        for i in range(n + 1):
            u = i / n
            a = math.radians(a0 + (a1 - a0) * u)
            k = taper + (1 - taper) * math.sin(math.pi * u)
            c, s = math.cos(a), math.sin(a)
            rs.append([b.verts.new(((R + dr) * c, y + (R + dr) * s, dz)) for dr, dz in ((-w * k / 2, 0), (0, t * k / 2), (w * k / 2, 0), (0, -t * k / 2))])
        for p, q in zip(rs, rs[1:]):
            for i in range(4):
                b.faces.new((p[i], p[(i + 1) % 4], q[(i + 1) % 4], q[i]))
        b.faces.new(rs[0])
        b.faces.new(rs[-1][::-1])
        self.add(b, mat, 0, m)

    def finish(self, name):
        me = bpy.data.meshes.new(name)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        self.bm.to_mesh(me)
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def rifle():
    w = Mesh()
    w.profile([(-3.5, -8), (.5, -8.6), (3.4, 4), (-1.5, 4)], -1.5, 1.5, BLACK, .5)                   # pistol grip
    w.profile([(-9, 4), (22, 3), (25, 6), (25, 12), (18, 14), (-7, 14), (-11, 10)], -2.7, 2.7, DARK, .5)   # receiver
    w.profile([(-4, 7), (15, 6.2), (19, 9), (14, 12.4), (-5, 12.4)], -3.2, 3.2, PLATE, .3)
    w.profile([(-3, 8.6), (13, 8.2), (15.5, 9.4), (13, 10.2), (-3, 10.2)], -3.4, 3.4, TEAM, .1)
    w.profile([(-10, 6), (-10, 12.5), (-30, 11), (-31, -3), (-26, -4), (-22, 5)], -1.7, 1.7, DARK, .4)     # stock
    w.profile([(-14, 8), (-14, 11.4), (-27, 10), (-28, 5), (-22, 7)], -2.1, 2.1, PLATE, .3)
    w.profile([(-30.6, 11.2), (-32.6, 10.8), (-33.4, -3.6), (-31.4, -4)], -2.0, 2.0, BLACK, .3)
    w.profile([(24, 3.4), (58, 5.2), (62, 7), (24, 7.2)], -1.9, 1.9, DARK, .3)                     # lower rail
    w.profile([(24, 10.8), (54, 10.6), (60, 9.8), (60, 11.4), (52, 13.4), (24, 13.4)], -1.9, 1.9, PLATE, .3)   # upper rail
    w.lathe([(22, .95), (66, .95)], GLOW, 8, (0, 9))
    for y in (30, 38, 46, 54):
        w.lathe([(y, 1.7), (y + 2.2, 1.7)], STEEL, 8, (0, 9))
    w.lathe([(60, 1.8), (62, 2.7), (71, 2.4), (74, 1.8)], STEEL, 8, (0, 9))
    w.lathe([(74, 1.1), (74.6, .8)], GLOW, 8, (0, 9))
    w.profile([(26, 3.2), (42, 3.8), (40, 1.4), (28, .8)], -1.7, 1.7, BLACK, .4)                   # hand stop
    w.profile([(6.5, 3.4), (14, 3), (16, -6), (9.5, -6.6)], -1.4, 1.4, DARK, .3)                   # cell
    w.profile([(8.6, 1.6), (13, 1.4), (14, -4.4), (10.2, -4.8)], -1.65, 1.65, GLOW, .1)
    w.box((0, 6, 15), (1.8, 12, 2.4), DARK)
    w.lathe([(-4, 1.9), (-3, 2.4), (3, 2.4), (5, 1.9), (13, 1.9), (15, 2.8), (20, 2.8)], DARK, 10, (0, 18.4))
    w.lathe([(20, 2.1), (20.4, 1.9)], GLOW, 10, (0, 18.4))
    w.lathe([(6, 2.15), (8, 2.15)], TEAM, 10, (0, 18.4))
    return w.finish('SM_Lancer_Rifle')


def cannon():
    w = Mesh()
    w.profile([(-3.4, -9), (1.6, -9.4), (4.6, 6), (-1.8, 6)], -2.0, 2.0, BLACK, .6)                   # rear grip
    up = Matrix.Translation((0, 0, 4.5))                                                             # clears the gauntlet
    w.profile([(-26, 4), (-20, 1), (24, 0), (32, 4), (32, 17), (26, 21), (-18, 21), (-26, 15)], -6.5, 6.5, DARK, 1, m=up)
    w.profile([(-22, 14), (-15, 22.5), (24, 22.5), (30, 18), (30, 15), (-22, 13)], -7.4, 7.4, PLATE, .8, m=up)
    w.profile([(-14, 5), (20, 4), (26, 8), (20, 12), (-16, 11)], -7.6, 7.6, PLATE, .5, m=up)
    w.profile([(-10, 7), (17, 6.4), (20, 8), (17, 9.6), (-11, 9)], -7.9, 7.9, TEAM, .15, m=up)
    w.profile([(-30, 5), (-25, 3), (-25, 17), (-30, 14)], -4.5, 4.5, BLACK, .8, m=up)
    for a in (90, 210, 330):                                                                          # barrels
        c = (4.6 * math.cos(math.radians(a)), 10.5 + 4.6 * math.sin(math.radians(a)))
        w.lathe([(30, 2.9), (58, 2.6), (59, 3.3), (68, 3.3), (68.5, 2.4)], STEEL, 10, c, m=up)
        w.lathe([(68.3, 1.9), (68.9, 1.7)], GLOW, 10, c, m=up)
    w.lathe([(38, 9), (39, 9.6), (43, 9.6), (44, 9)], DARK, 12, (0, 10.5), m=up)
    w.lathe([(54, 8.6), (55, 9.2), (58, 9.2), (59, 8.6)], PLATE, 12, (0, 10.5), m=up)
    w.lathe([(30, 2.1), (62, 2.1)], GLOW, 8, (0, 10.5), m=up)
    w.lathe([(4, 5), (5, 6.6), (17, 6.6), (18, 5)], DARK, 12, (0, -4.5), m=up)  # drum
    w.lathe([(8, 6.85), (9.6, 6.85)], GLOW, 12, (0, -4.5), m=up)
    w.lathe([(12.4, 6.85), (14, 6.85)], GLOW, 12, (0, -4.5), m=up)
    w.profile([(-8, 22), (-4, 27), (14, 27), (18, 22), (15, 22), (12, 25), (-2, 25), (-5, 22)], -1.4, 1.4, DARK, .3, m=up)
    w.box((-9.4, 26, 14.5), (6, 4, 3), DARK, .4, m=up)  # left handle
    w.lathe([(-9, 1.7), (9, 1.7)], BLACK, 8, m=Matrix.Translation((-12.6, 26, 9.5)) @ Matrix.Rotation(math.radians(90), 4, 'X'))
    w.box((-11, 26, -4.2), (6, 4, 1.8), DARK, .4, m=up)
    w.box((-7.6, 26, -1), (1.8, 4, 8), DARK, .4, m=up)
    return w.finish('SM_Vanguard_Cannon')


def staff():
    w = Mesh()
    w.lathe([(-112, .5), (-104, 1.6), (-98, 2.1), (-96, 1.5)], STEEL, 8)
    w.lathe([(-96, 1.45), (46, 1.45)], DARK, 8)
    w.lathe([(-12, 1.75), (14, 1.75)], BLACK, 8)
    for y in (-60, -34, 26):
        w.lathe([(y, 1.6), (y + 1, 2.3), (y + 3.5, 2.3), (y + 4.5, 1.6)], PLATE, 8)
        w.lathe([(y + 1.7, 2.45), (y + 2.8, 2.45)], GLOW, 8)
    w.lathe([(42, 1.6), (45, 3.2), (49, 3.6), (52, 2.2), (54, 1.0)], PLATE, 8)
    w.lathe([(46.4, 3.62), (47.8, 3.72)], TEAM, 8)
    w.arc(12.5, -205, 25, 4.2, 2.2, PLATE, y=66)
    w.arc(9.7, -195, 15, 1.4, 1.0, GLOW, y=66)
    w.arc(15.6, -150, -30, 2.0, 1.4, TEAM, y=66)
    for a in (90, -90):                                                                               # swept wings
        w.profile([(60, 12.4), (66.5, 13.2), (74, 23.5), (75, 28), (69.5, 22.5), (63, 17.5)], -.7, .7, TEAM, .2, Matrix.Rotation(math.radians(a), 4, 'Y'))
    w.lathe([(57, .2), (66, 4.0), (78, .2)], GLOW, 6)
    return w.finish('SM_Healer_Staff')


bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.scale_length = .01
obs = [rifle(), cannon(), staff()]


def palette(name, px, srgb):
    im = bpy.data.images.new(name, 64, 8)
    a = np.ones((8, 64, 4), np.float32)
    for i in range(8):
        a[:, i * 8:i * 8 + 8, :3] = px(PALETTE[min(i, 5)])
    im.pixels = a.ravel()
    im.filepath_raw = f'{OUT}/{name}.png'
    im.file_format = 'PNG'
    im.save()


# Values are written as stored; base colour is imported as sRGB, the mask as linear.
palette('T_Weapon_BaseColor', lambda p: (p[0] ** (1 / 2.2),) * 3, True)
palette('T_Weapon_Mask', lambda p: p[1:], False)
for o in obs:
    print('WEAPON', o.name, 'tris', sum(len(p.vertices) - 2 for p in o.data.polygons), [round(x, 1) for x in o.dimensions])
bpy.ops.wm.save_as_mainfile(filepath=f'{OUT}/weapons.blend')
