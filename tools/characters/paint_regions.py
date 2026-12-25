"""Write the UV triangles of the parts that carry the team colour, with a weight per corner.

usage: blender -b <role.blend> -P paint_regions.py -- <role> <out dir>
"""
from pathlib import Path
import sys
import bpy
import numpy as np

role, out = sys.argv[-2:]
# Bones whose parts are painted, and the height range (cm) over which the paint fades out.
PAINTED = {
    'Vanguard': (('pauldron', 'kneepad', 'lowerarm'), None),
    'Healer': (('cloak',), (32, 68)),
}
bones, fade = PAINTED[role]

obj = bpy.data.objects[f'SK_{role}']
mesh = obj.data
mesh.calc_loop_triangles()
names = [g.name for g in obj.vertex_groups]


def weight(v):
    if not names[max(v.groups, key=lambda g: g.weight).group].startswith(bones):
        return 0
    if not fade:
        return 1
    t = min(max((fade[1] - (obj.matrix_world @ v.co).z) / (fade[1] - fade[0]), 0), 1)
    return t * t * (3 - 2 * t)


w = [weight(v) for v in mesh.vertices]
uv = mesh.uv_layers.active.data
# Hard parts are painted only where the whole triangle belongs to them.
pick = any if fade else all
tris = [[(*uv[i].uv, w[v]) for i, v in zip(t.loops, t.vertices)] for t in mesh.loop_triangles if pick(w[v] for v in t.vertices)]
if not tris:
    raise RuntimeError(f'{role}: no painted triangles')
np.save(Path(out) / f'{role}_painted.npy', np.array(tris, np.float32))
print('PAINTED', role, len(tris), 'of', len(mesh.loop_triangles))
