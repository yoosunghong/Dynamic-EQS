"""Check the baked clips and export FBX for Unreal.

blender -b --factory-startup -P export.py -- <Role|Weapons> <blend> <out dir>
"""
import bpy, sys, json, os
import numpy as np

role, blend, out = sys.argv[sys.argv.index('--') + 1:]
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene
COMMON = dict(check_existing=False, use_selection=True, global_scale=1.0, apply_unit_scale=True, apply_scale_options='FBX_SCALE_NONE',
              axis_forward='-Z', axis_up='Y', add_leaf_bones=False, mesh_smooth_type='FACE', use_mesh_modifiers=False, path_mode='STRIP')


def select(*obs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]


if role == 'Weapons':
    for o in list(sc.objects):
        select(o)
        m = bpy.data.materials.get('M_Weapon') or bpy.data.materials.new('M_Weapon')
        o.data.materials.clear()
        o.data.materials.append(m)
        bpy.ops.export_scene.fbx(filepath=f'{out}/{o.name}.fbx', object_types={'MESH'}, bake_anim=False, **COMMON)
        print('EXPORT', o.name)
    sys.exit()

rig, ob = bpy.data.objects['Armature'], bpy.data.objects[f'SK_{role}']
H = rig['height']
report = {}
for act in sorted((a for a in bpy.data.actions if a.name.startswith(f'A_{role}_')), key=lambda a: a.name):
    rig.animation_data.action = act
    f0, f1 = int(act.frame_start), int(act.frame_end)
    V, G, B = [], [], []
    dg = bpy.context.evaluated_depsgraph_get()
    feet = [v.index for v in ob.data.vertices if any(ob.vertex_groups[g.group].name.startswith(('foot', 'ball')) and g.weight > .4 for g in v.groups)]
    edges = np.array([e.vertices[:] for e in ob.data.edges])
    rest = np.array([v.co[:] for v in ob.data.vertices])
    L0 = np.linalg.norm(rest[edges[:, 0]] - rest[edges[:, 1]], axis=1)
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        dg.update()
        ev = ob.evaluated_get(dg)
        me = ev.data
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', co)
        V.append(co.reshape(-1, 3))
        w, h = rig.pose.bones['weapon'], rig.pose.bones['hand_l']
        G.append(np.array(w.matrix.inverted() @ h.head))
        B.append([np.array(p.matrix) for p in rig.pose.bones])
    V, B = np.array(V), np.array(B)
    st = np.linalg.norm(V[:, edges[:, 0]] - V[:, edges[:, 1]], axis=2)
    bad = (st > np.maximum(L0 * 2.5, L0 + 3)).sum(1).max()
    r = dict(frames=f1 - f0 + 1, floor=round(float(V[:, feet, 2].min()), 2),
             seam=round(float(np.abs(V[0] - V[-1]).max()), 3),
             max_step=round(float(np.linalg.norm(np.diff(V, axis=0), axis=2).max()), 1),
             left_grip_drift=round(float(np.ptp(np.array(G), axis=0).max()), 2), torn_edges=int(bad))
    if any(k in act.name for k in ('Idle', 'Hit', 'Attack', 'Heal')):
        n = [b.name for b in rig.pose.bones]
        p = np.array([[B[:, n.index('foot' + s)][:, :3, 3]] for s in ('_l', '_r')])
        r['foot_slide'] = round(float(np.ptp(p, axis=2).max()), 2)
    report[act.name] = r
    print('CHECK', act.name, r)

for a in bpy.data.actions:
    a.use_fake_user = True
rig.animation_data.action = None
for p in rig.pose.bones:
    p.matrix_basis.identity()
sc.frame_set(0)
ob.data.materials[0].name = f'M_{role}'
select(rig, ob)
bpy.ops.export_scene.fbx(filepath=f'{out}/SK_{role}.fbx', object_types={'ARMATURE', 'MESH'}, bake_anim=False, **COMMON)
select(rig)
for name in report:
    act = bpy.data.actions[name]
    rig.animation_data.action = act
    sc.frame_start, sc.frame_end = int(act.frame_start), int(act.frame_end)
    bpy.ops.export_scene.fbx(filepath=f'{out}/{name}.fbx', object_types={'ARMATURE'}, bake_anim=True, bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                             bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0, **COMMON)
json.dump(dict(role=role, run_speed=float(rig['speeds'][0]), clips=report), open(f'{out}/{role}.json', 'w'), indent=1)
print('EXPORTED', role, len(report))
