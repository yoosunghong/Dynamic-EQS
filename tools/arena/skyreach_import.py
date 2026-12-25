"""Build the Skyreach meshes and dedicated materials."""
from pathlib import Path
import sys
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skyreach_layout as plan
import import_foundry as art
from import_foundry import node, output, custom, save, instance, lib


def fx(name, mask):
    mat = art.master("M_" + name)
    mat.set_editor_property('blend_mode', u.BlendMode.BLEND_ADDITIVE)
    mat.set_editor_property('shading_model', u.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property('two_sided', True)
    if name in ('Flow','Spray'):
        uv = node(mat,'TextureCoordinate',-1320,0)
        def layer(speed,y):
            pan=node(mat,'Panner',-1070,y,speed_y=speed)
            art.link(uv,pan,'Coordinate')
            tex=node(mat,'TextureSample',-780,y,texture=mask,
                     sampler_type=u.MaterialSamplerType.SAMPLERTYPE_MASKS)
            art.link(pan,tex,'UVs')
            return tex
        if name=='Flow':
            glow=custom(mat,-360,0,'''
float mist = smoothstep(.52,.87,Water.z*.55+Fine.z*.45);
float streams = smoothstep(.36,.87,Water.x*.53 + Fine.y*.52);
return float3(.41,.61,.86) * (.012 + streams*.57 + mist*.26);
''',Water=layer(-.94,0),Fine=layer(-1.38,330))
        else:
            glow=custom(mat,-360,0,'''
float2 delta = 2*CardUV-1;
float density = saturate((Cloud.z*.61 + Detail.z*.39) * 1.57 - .37);
float fade = pow(saturate(1-dot(delta,delta)), 2.1);
return float3(.32,.43,.57) * density * fade;
''',Cloud=layer(.14,0),Detail=layer(.27,330),CardUV=uv)
    else:
        glow=node(mat,'Constant3Vector',-340,0,constant=u.LinearColor(.06,.33,.84,1))
    output(glow,'EMISSIVE_COLOR')
    output(node(mat,'Constant',-340,310,r=1.),'OPACITY')
    lib.recompile_material(mat)
    instance(name,save(mat))


def texture(name):
    tex=art.source('T_'+name)
    tex.set_editor_property('srgb',False)
    tex.set_editor_property('compression_settings',u.TextureCompressionSettings.TC_NORMALMAP
                            if name.endswith('_N') else u.TextureCompressionSettings.TC_MASKS)
    return save(tex)


def cloud_layer():
    parent = u.load_asset('/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst')
    instance('AlpineCloud',parent,Layout_CloudGlobalScale=92.,Cloud_GlobalCoverage=-.052,
             Cloud_GlobalDensity=.0095)


def materials():
    cast=art.surface(True,texture('Pavers'),texture('Pavers_N'))
    coat=art.surface(False,texture('Armour'),texture('Armour_N'))
    cliff=art.surface(True,texture('Schist'),texture('Schist_N'),'M_Schist')
    for name,(rgb,metallic,rough,light) in plan.SURFACES.items():
        base=cast if name in ('Pavement','Service') else coat
        if name in ('Basalt','Shale','Snow','Lichen'):
            base=cliff
        instance(name,base,Pigment=rgb,Metalness=metallic,Roughness=rough,
                 Radiance=tuple(v*light for v in rgb))
    water=texture('Spindrift')
    fx('Flow',water)
    fx('Spray',water)
    fx('Halo',None)
    cloud_layer()


art.SOURCE = Path(__file__).resolve().parents[2] / 'Saved/Skyreach'
args=u.SystemLibrary.get_command_line()
art.ROOT=plan.ROOT
if '-MeshesOnly' not in args and '-Rebind' not in args:
    materials()
if '-MaterialsOnly' not in args:
    # Reimport with the same FBX unit conversion as the first import.
    world=u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    u.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX 0')
    for key in plan.SCENERY:
        name='SM_'+key
        if '-Rebind' in args and '-Update'+key not in args:
            mesh=u.load_asset(plan.ROOT+'/'+name)
        else:
            mesh=art.source(name,True)
        # Finish the asynchronous static mesh build before assigning the slots.
        if mesh.get_num_triangles(0)<1 or mesh.get_bounds().box_extent.x<500:
            raise RuntimeError(f'{name}: {mesh.get_bounds()}')
        for i,slot in enumerate(mesh.static_materials):
            mat=u.load_asset(plan.ROOT+'/MI_'+str(slot.material_slot_name))
            if not mat:
                raise RuntimeError(str(slot.material_slot_name))
            if mesh.get_material(i)!=mat:
                mesh.set_material(i,mat)
        save(mesh)
u.log_warning('SKYREACH import complete')
