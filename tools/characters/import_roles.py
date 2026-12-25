"""Import the role characters into UE 5.6 and point the class data assets at them.

UnrealEditor-Cmd DE.uproject -run=pythonscript -script="tools/characters/import_roles.py [--textures] <export dir>"

--textures imports only the character textures; materials and data assets keep their references.
"""
import json
import sys
from pathlib import Path
import unreal as u

SRC = Path(sys.argv[-1])
ROOT = '/Game/Game/Characters/Roles'
ROLES = {'Lancer': ('Strike', 'SM_Lancer_Rifle'), 'Vanguard': ('Vanguard', 'SM_Vanguard_Cannon'), 'Healer': ('Support', 'SM_Healer_Staff')}
CLIPS = {'Idle': 'idle', 'Run_F': 'run_forward', 'Run_B': 'run_backward', 'Run_L': 'run_left', 'Run_R': 'run_right', 'Attack': 'attack', 'Heal': 'heal', 'Hit': 'hit'}
tools = u.AssetToolsHelpers.get_asset_tools()
assets = u.EditorAssetLibrary
lib = u.MaterialEditingLibrary


def save(obj):
    if not assets.save_loaded_asset(obj, False):
        raise RuntimeError(obj.get_path_name())


def run(name, ext, folder, options=None, factory=None):
    t = u.AssetImportTask()
    t.filename = str(SRC / (name + ext))
    t.destination_path = f'{ROOT}/{folder}'
    t.automated = t.replace_existing = t.replace_existing_settings = True
    t.factory = factory or u.FbxFactory()
    if options:
        t.options = options
    tools.import_asset_tasks([t])
    obj = u.load_asset(f'{ROOT}/{folder}/{name}')
    if not obj:
        raise RuntimeError(f'{name}: {[o.get_path_name() for o in t.get_objects()]}')
    return obj


def texture(name, folder, srgb, palette=False):
    t = run(name, '.png', folder, factory=u.TextureFactory())
    t.set_editor_property('srgb', srgb)
    t.set_editor_property('compression_settings', u.TextureCompressionSettings.TC_DEFAULT if srgb else u.TextureCompressionSettings.TC_MASKS)
    if palette:
        t.set_editor_property('filter', u.TextureFilter.TF_NEAREST)
        t.set_editor_property('mip_gen_settings', u.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        t.set_editor_property('compression_settings', u.TextureCompressionSettings.TC_EDITOR_ICON if srgb else u.TextureCompressionSettings.TC_VECTOR_DISPLACEMENTMAP)
    save(t)
    return t


def fbx(kind):
    o = u.FbxImportUI()
    o.automated_import_should_detect_type = False
    o.mesh_type_to_import = o.original_import_type = kind
    o.import_materials = o.import_textures = False
    return o


def master(base, mask):
    path = f'{ROOT}/M_RoleCharacter'
    mat = u.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset('M_RoleCharacter', ROOT, u.Material, u.MaterialFactoryNew())
    lib.delete_all_material_expressions(mat)

    def node(kind, x, y, **kw):
        n = lib.create_material_expression(mat, getattr(u, 'MaterialExpression' + kind), x, y)
        for k, v in kw.items():
            n.set_editor_property(k, v)
        return n

    def link(a, pin, b, to):
        if not lib.connect_material_expressions(a, pin, b, to):
            raise RuntimeError(f'{b.get_name()}.{to}')

    def out(a, prop, pin=''):
        if not lib.connect_material_property(a, pin, prop):
            raise RuntimeError(str(prop))

    b = node('TextureSampleParameter2D', -900, -200, parameter_name='BaseColor', texture=base, sampler_type=u.MaterialSamplerType.SAMPLERTYPE_COLOR)
    m = node('TextureSampleParameter2D', -900, 200, parameter_name='Mask', texture=mask, sampler_type=u.MaterialSamplerType.SAMPLERTYPE_MASKS)
    team = node('VectorParameter', -900, 500, parameter_name='TeamColor', default_value=u.LinearColor(.3, .3, .3, 1))
    paint = node('Custom', -500, 0, output_type=u.CustomMaterialOutputType.CMOT_FLOAT3,
                 code='''// The blue team colour (0.06, 0, 1) turns lilac on pale armour. Some green, in
// proportion to blue, keeps it blue; the red team is hardly affected.
float3 t = Team + float3(0.02, 0.05 + 0.17 * Team.b, 0.04);
return Base * lerp(1, t, saturate(Mask.r * 2.0));''')
    glow = node('Custom', -500, 400, output_type=u.CustomMaterialOutputType.CMOT_FLOAT3,
                code='return (Team + float3(0.02, 0.05 + 0.17 * Team.b, 0.04)) * Mask.g * Strength;')
    strength = node('ScalarParameter', -900, 750, parameter_name='GlowStrength', default_value=4.0)
    for n, names in ((paint, ('Base', 'Mask', 'Team')), (glow, ('Mask', 'Team', 'Strength'))):
        pins = []
        for k in names:
            p = u.CustomInput()
            p.set_editor_property('input_name', k)
            pins.append(p)
        n.set_editor_property('inputs', pins)
        for k in names:
            s, pin = dict(Base=(b, 'RGB'), Mask=(m, 'RGB'), Team=(team, ''), Strength=(strength, ''))[k]
            link(s, pin, n, k)
    out(paint, u.MaterialProperty.MP_BASE_COLOR)
    out(glow, u.MaterialProperty.MP_EMISSIVE_COLOR)
    out(m, u.MaterialProperty.MP_ROUGHNESS, 'B')
    lib.set_material_usage(mat, u.MaterialUsage.MATUSAGE_SKELETAL_MESH)
    lib.recompile_material(mat)
    save(mat)
    return mat


def instance(name, folder, parent, base, mask):
    path = f'{ROOT}/{folder}/{name}'
    mi = u.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset(name, f'{ROOT}/{folder}', u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew())
    lib.set_material_instance_parent(mi, parent)
    lib.set_material_instance_texture_parameter_value(mi, 'BaseColor', base)
    lib.set_material_instance_texture_parameter_value(mi, 'Mask', mask)
    save(mi)
    return mi


tex = {r: (texture(f'T_{r}_BaseColor', r, True), texture(f'T_{r}_Mask', r, False)) for r in ROLES}
if '--textures' in sys.argv:
    print('ROLES DONE (textures)')
    raise SystemExit
weapon_tex = texture('T_Weapon_BaseColor', 'Weapons', True), texture('T_Weapon_Mask', 'Weapons', False)
parent = master(*tex['Lancer'])
weapon_mat = instance('MI_Weapon', 'Weapons', parent, *weapon_tex)
visuals = {}
for role, (cls, weapon) in ROLES.items():
    info = json.loads((SRC / f'{role}.json').read_text())
    mi = instance(f'MI_{role}', role, parent, *tex[role])
    o = fbx(u.FBXImportType.FBXIT_SKELETAL_MESH)
    o.import_as_skeletal = o.import_mesh = o.create_physics_asset = True
    o.import_animations = False
    d = o.skeletal_mesh_import_data
    d.set_editor_property('normal_import_method', u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
    d.set_editor_property('use_t0_as_ref_pose', False)
    d.set_editor_property('convert_scene', True)
    mesh = run(f'SK_{role}', '.fbx', role, o)
    # Iterating the array yields copies, so build the slots anew.
    slots = []
    for s in mesh.get_editor_property('materials'):
        s = s.copy()
        s.set_editor_property('material_interface', mi)
        slots.append(s)
    mesh.set_editor_property('materials', slots)
    if [s.get_editor_property('material_interface') for s in mesh.get_editor_property('materials')] != [mi]:
        raise RuntimeError(f'{role}: material slots {slots}')
    save(mesh)
    skeleton = mesh.get_editor_property('skeleton')
    save(skeleton)
    physics = mesh.get_editor_property('physics_asset')
    if not physics:
        raise RuntimeError(f'{role}: no physics asset')
    save(physics)

    anims = u.DERoleAnimSet()
    for clip, prop in CLIPS.items():
        name = f'A_{role}_{clip}'
        if name not in info['clips']:
            continue
        o = fbx(u.FBXImportType.FBXIT_ANIMATION)
        o.import_mesh, o.import_animations, o.skeleton = False, True, skeleton
        d = o.anim_sequence_import_data
        d.set_editor_property('animation_length', u.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
        d.set_editor_property('import_bone_tracks', True)
        d.set_editor_property('convert_scene', True)
        a = run(name, '.fbx', role, o)
        save(a)
        length, want = a.get_editor_property('sequence_length'), (info['clips'][name]['frames'] - 1) / 30
        if abs(length - want) > .01:
            raise RuntimeError(f'{name}: {length} s, expected {want}')
        anims.set_editor_property(prop, a)
    anims.set_editor_property('run_speed', info['run_speed'])

    o = fbx(u.FBXImportType.FBXIT_STATIC_MESH)
    o.import_as_skeletal = False
    d = o.static_mesh_import_data
    d.combine_meshes = d.convert_scene = True
    d.auto_generate_collision = d.generate_lightmap_u_vs = d.build_nanite = False
    d.normal_import_method = u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS
    w = run(weapon, '.fbx', 'Weapons', o)
    w.set_material(0, weapon_mat)
    if w.get_material(0) != weapon_mat or len(w.get_editor_property('static_materials')) != 1:
        raise RuntimeError(f'{weapon}: material')
    save(w)
    b = mesh.get_bounds().box_extent
    e = w.get_bounds().box_extent
    print(f'ROLE {role}: height {b.z * 2:.1f} cm, weapon {[round(v * 2, 1) for v in (e.x, e.y, e.z)]} cm, {skeleton.get_path_name()}')

    for team in ('Blue', 'Red'):
        data = u.load_asset(f'/Game/Game/Data/Classes/DA_{team}_{cls}')
        data.set_editor_property('skeletal_mesh', mesh)
        data.set_editor_property('anims', anims)
        data.set_editor_property('weapon_mesh', w)
        data.set_editor_property('weapon_socket', 'weapon')
        save(data)
        print('DATA', data.get_path_name(), data.get_editor_property('character_class'), data.get_editor_property('max_health'))
print('ROLES DONE')
