"""Import generated FBX/TGA sources and assemble UE 5.6 surface and particle shaders."""
from pathlib import Path
import sys
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
from finishes import SURFACES, PARTICLES

SOURCE = Path(__file__).resolve().parents[2] / 'Saved/CrosscourtArt'
ROOT = '/Game/Game/Maps/Training/Crosscourt/Industrial'
tools = u.AssetToolsHelpers.get_asset_tools()
assets = u.EditorAssetLibrary
lib = u.MaterialEditingLibrary


def save(obj):
    if not assets.save_loaded_asset(obj, False):
        raise RuntimeError(obj.get_path_name())
    return obj


def asset(name, cls, factory):
    if assets.does_asset_exist(ROOT + '/' + name):
        return u.load_asset(ROOT + '/' + name)
    return tools.create_asset(name, ROOT, cls, factory())


def source(name, mesh=False):
    t = u.AssetImportTask()
    t.filename = str(SOURCE / (name + ('.fbx' if mesh else '.tga')))
    t.destination_path = ROOT
    t.automated = True
    t.replace_existing = True
    t.replace_existing_settings = True
    if mesh:
        t.factory = u.FbxFactory()
        o = u.FbxImportUI()
        o.automated_import_should_detect_type = False
        o.mesh_type_to_import = u.FBXImportType.FBXIT_STATIC_MESH
        o.import_as_skeletal = o.import_textures = o.import_materials = False
        d = o.static_mesh_import_data
        d.combine_meshes = d.convert_scene = d.convert_scene_unit = True
        d.auto_generate_collision = d.generate_lightmap_u_vs = d.build_nanite = False
        d.normal_import_method = u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS
        t.options = o
    else:
        t.factory = u.TextureFactory()
    tools.import_asset_tasks([t])
    result, = t.get_objects()
    if result.get_name() != name:
        raise RuntimeError(result.get_path_name())
    return result


def node(mat, kind, x, y, **kwargs):
    obj = lib.create_material_expression(mat, getattr(u, 'MaterialExpression' + kind), x, y)
    for k, v in kwargs.items():
        obj.set_editor_property(k, v)
    return obj


def link(src, dest, pin):
    if not lib.connect_material_expressions(src, '', dest, pin):
        raise RuntimeError(f'Cannot connect {dest.get_name()}.{pin}')


def output(expr, prop):
    if not lib.connect_material_property(expr, '', getattr(u.MaterialProperty, 'MP_' + prop)):
        raise RuntimeError(prop)


def custom(mat, x, y, code, **inputs):
    pins = []
    for key in inputs:
        pin = u.CustomInput()
        pin.set_editor_property('input_name', key)
        pins.append(pin)
    expr = node(mat, 'Custom', x, y, inputs=pins, code=code,
                output_type=u.CustomMaterialOutputType.CMOT_FLOAT3)
    for key, val in inputs.items():
        link(val, expr, key)
    return expr


def master(name):
    mat = asset(name, u.Material, u.MaterialFactoryNew)
    lib.delete_all_material_expressions(mat)
    return mat


def surface(stone, patina, normal, name=None):
    mat = master(name or ('M_Cast' if stone else 'M_Coated'))
    mask = node(mat, 'TextureSample', -1000, 0, texture=patina,
                sampler_type=u.MaterialSamplerType.SAMPLERTYPE_MASKS)
    tint = node(mat, 'VectorParameter', -1000, -300, parameter_name='Pigment',
                default_value=u.LinearColor(.5,.5,.5,1))
    albedo = custom(mat, -430, -270,
                    'return lerp(PigmentRGB * SurfaceMask.r, float3(.135,.119,.093), '
                    'saturate((SurfaceMask.b-.37)*1.8));', PigmentRGB=tint, SurfaceMask=mask)
    output(albedo, 'BASE_COLOR')
    rough = node(mat, 'ScalarParameter', -950, 400, parameter_name='Roughness', default_value=.55)
    output(custom(mat, -430, 160, 'return saturate(Rough + (MaskRGB.g - .5)*.4).xxx;',
                  MaskRGB=mask, Rough=rough), 'ROUGHNESS')
    output(node(mat, 'ScalarParameter', -420, -80, parameter_name='Metalness'), 'METALLIC')
    output(node(mat, 'TextureSample', -430, 420, texture=normal,
                sampler_type=u.MaterialSamplerType.SAMPLERTYPE_NORMAL), 'NORMAL')
    output(node(mat, 'VectorParameter', -430, 790, parameter_name='Radiance',
                default_value=u.LinearColor(0,0,0,1)), 'EMISSIVE_COLOR')
    lib.recompile_material(mat)
    return save(mat)


def particle_material():
    # Two crossing quads per particle. Per-particle UV1 is constant across both quads.
    # No gameplay tick, collision, random stream, or network state is required.
    mat = master('M_RisingSparks')
    mat.set_editor_property('blend_mode', u.BlendMode.BLEND_ADDITIVE)
    mat.set_editor_property('shading_model', u.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property('two_sided', True)
    uv = node(mat, 'TextureCoordinate', -940, -350)
    seed = node(mat, 'TextureCoordinate', -940, -120, coordinate_index=1)
    clock = node(mat, 'Time', -940, 100)
    rise = node(mat, 'ScalarParameter', -940, 340, parameter_name='RiseCM', default_value=260.)
    tint = node(mat, 'VectorParameter', -940, -630, parameter_name='LightColor',
                default_value=u.LinearColor(8,3,.5,1))
    phase = 'float age = frac(SparkUV.x + Seconds * (.28 + .32 * SparkUV.y));\n'
    motion = custom(mat, -360, 170, phase + '''
float angle = SparkUV.x * 62.831853 + age * 3.0;
return float3(cos(angle)*age*16, sin(angle)*age*16, HeightCM * age * (.45 + .55*SparkUV.y));
''', SparkUV=seed, Seconds=clock, HeightCM=rise)
    glow = custom(mat, -360, -390, phase + '''
float2 delta = 2 * QuadUV - 1;
float r2 = dot(delta,delta);
float core = exp2(-32*r2) + .075*exp2(-5*r2);
return Energy * core * smoothstep(0,.08,age) * (1-smoothstep(.3,1,age));
''', QuadUV=uv, SparkUV=seed, Seconds=clock, Energy=tint)
    output(motion, 'WORLD_POSITION_OFFSET')
    output(glow, 'EMISSIVE_COLOR')
    output(node(mat, 'Constant', -360, -100, r=1.), 'OPACITY')
    lib.recompile_material(mat)
    return save(mat)


def instance(name, parent, **values):
    mi = asset('MI_' + name, u.MaterialInstanceConstant, u.MaterialInstanceConstantFactoryNew)
    lib.set_material_instance_parent(mi, parent)
    for key, value in values.items():
        if isinstance(value, tuple):
            lib.set_material_instance_vector_parameter_value(mi, key, u.LinearColor(*value, 1))
        else:
            lib.set_material_instance_scalar_parameter_value(mi, key, float(value))
    lib.update_material_instance(mi)
    return save(mi)


def build_materials():
    textures = []
    for name in ('T_Patina', 'T_Stone_N', 'T_Alloy_N'):
        tex = source(name)
        tex.set_editor_property('srgb', False)
        tex.set_editor_property('compression_settings', u.TextureCompressionSettings.TC_MASKS
                                if name == 'T_Patina' else u.TextureCompressionSettings.TC_NORMALMAP)
        textures.append(save(tex))
    cast = surface(True, textures[0], textures[1])
    coated = surface(False, textures[0], textures[2])
    fx = particle_material()
    for k, (color, metal, rough, strength) in SURFACES.items():
        parent = cast if k in ('Pavement', 'Service', 'Cement') else coated
        instance(k, parent, Pigment=color, Metalness=metal, Roughness=rough,
                 Radiance=tuple(x * strength for x in color))
    for k, (base, height) in PARTICLES.items():
        instance(k, fx, RiseCM=height*100, LightColor=tuple(18*x for x in SURFACES[base][0]))
    u.log('FOUNDRY materials ready')


def build_meshes():
    for key in ('Deck', 'Barricades', 'Perimeter', 'Claim', 'DeployRed', 'DeployBlue'):
        mesh = source('SM_' + key, True)
        slots = mesh.static_materials
        for slot in slots:
            mat = u.load_asset(ROOT + '/MI_' + str(slot.material_slot_name))
            if not mat:
                raise RuntimeError(str(slot.material_slot_name))
            slot.set_editor_property('material_interface', mat)
        mesh.set_editor_property('static_materials', slots)
        if key in PARTICLES:
            mesh.set_editor_property('positive_bounds_extension', u.Vector(25, 25, 420))
            mesh.set_editor_property('negative_bounds_extension', u.Vector(25, 25, 10))
        save(mesh)
        u.log(f'FOUNDRY {key} {mesh.get_num_triangles(0)} tris {mesh.get_bounds()}')


if __name__ == '__main__':
    args = u.SystemLibrary.get_command_line()
    if '-MeshesOnly' not in args:
        build_materials()
    if '-MaterialsOnly' not in args:
        build_meshes()
