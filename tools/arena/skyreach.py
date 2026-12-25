"""Generate or verify Skyreach with UE 5.6 Python. Never save the evaluation map."""
from math import atan2, degrees, hypot
from pathlib import Path
import sys
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skyreach_layout as plan
import crosscourt as court
from crosscourt import V, spawn, require, levels, nav

C = u.LinearColor
MOVABLE = u.ComponentMobility.MOVABLE


def lighting():
    sun = spawn(u.DirectionalLight,V(0,0,4900),'Afternoon','Sky',
                u.Rotator(pitch=-34.5,yaw=-99)).light_component
    sun.set_mobility(MOVABLE)
    sun.set_atmosphere_sun_light(True)
    sun.set_light_source_angle(1.75)
    sun.set_light_color(C(1,.812,.698,1))
    sun.set_intensity(14.7)
    for key,value in dict(dynamic_shadow_distance_movable_light=10500.,
                          dynamic_shadow_cascades=5,cascade_distribution_exponent=2.7,
                          shadow_bias=.28,shadow_slope_bias=.54,contact_shadow_length=.035).items():
        sun.set_editor_property(key,value)
    fill=spawn(u.DirectionalLight,V(0,0,4400),'Bounce','Sky',
               u.Rotator(pitch=-30,yaw=21)).light_component
    fill.set_mobility(MOVABLE)
    fill.set_atmosphere_sun_light(False)
    fill.set_cast_shadows(False)
    fill.set_light_color(C(1,.84,.76,1))
    fill.set_intensity(.72)
    atmosphere=spawn(u.SkyAtmosphere,V(),'Alpine sky','Sky')
    atmosphere.get_component_by_class(u.SkyAtmosphereComponent).set_sky_luminance_factor(C(2.65,2.27,3.15,1))
    clouds = spawn(u.VolumetricCloud,V(),'Cumulus','Sky')
    layer=clouds.get_component_by_class(u.VolumetricCloudComponent)
    layer.set_material(u.load_asset(plan.ROOT+'/MI_AlpineCloud'))
    layer.set_layer_bottom_altitude(2.1)
    layer.set_layer_height(4.)
    layer.set_editor_property('view_sample_count_scale',3.)
    sky = spawn(u.SkyLight,V(0,0,3700),'Skylight','Sky').light_component
    sky.set_mobility(MOVABLE)
    sky.set_real_time_capture(True)
    sky.set_light_color(C(1,.938,.86,1))
    sky.set_intensity(1.02)
    sky.set_lower_hemisphere_color(C(.095,.091,.103,1))
    fog = spawn(u.ExponentialHeightFog,V(0,0,1400),'Valley mist','Sky')
    mist = fog.get_component_by_class(u.ExponentialHeightFogComponent)
    mist.set_fog_density(.031)
    mist.set_fog_cutoff_distance(145000)
    mist.set_fog_height_falloff(.17)
    mist.set_start_distance(760)
    mist.set_fog_inscattering_color(C(.9,1.04,1.66,1))
    volume=spawn(u.PostProcessVolume,V(),'Porcelain','Sky')
    volume.set_editor_property('unbound',True)
    pp=u.PostProcessSettings()
    for key,value in dict(auto_exposure_min_brightness=.23,auto_exposure_max_brightness=.23,
                          auto_exposure_bias=0.,bloom_intensity=.84,
                          ambient_occlusion_intensity=1.15,ambient_occlusion_radius=125.,
                          ambient_occlusion_quality=96.,ambient_occlusion_power=2.1,
                          vignette_intensity=.265,color_saturation=u.Vector4(1,1,1,.87)).items():
        pp.set_editor_property('override_'+key,True)
        pp.set_editor_property(key,value)
    volume.set_editor_property('settings',pp)


def structure(index, origin):
    folder=f'Court_{index:02d}/Collision'

    def solid(label,x,y,z,w,d,h,angle=0):
        block = spawn(u.StaticMeshActor,V(origin[0]+x,origin[1]+y,z),label,folder,
                      u.Rotator(pitch=angle))
        c=block.static_mesh_component
        c.set_static_mesh(u.load_asset('/Engine/BasicShapes/Cube'))
        c.set_collision_profile_name('BlockAll')
        c.set_visibility(False)
        c.set_cast_shadow(False)
        block.set_actor_scale3d(V(w/100,d/100,h/100))

    for s,y in plan.RAMPS:
        length=hypot(700,200)
        solid('Ascent',s*(1350+10*200/length),y,100-10*700/length,
              length,700,20,s*degrees(atan2(200,700)))
    for y in plan.PASSAGES:
        solid('Soffit',0,y,620,plan.TUNNEL_HALF*2,420,444)
        light=spawn(u.PointLight,V(origin[0],origin[1]+y,319),'Portal light',
                    f'Court_{index:02d}/Lights').light_component
        light.set_mobility(MOVABLE)
        light.set_cast_shadows(False)
        light.set_light_color(C(1,.48,.225,1))
        light.set_intensity(32)
        light.set_attenuation_radius(675)


def create():
    world=levels.new_blank_map(False)
    require(world.get_path_name().startswith('/Temp/'),'Expected a blank world')
    art={key:u.load_asset(plan.ROOT+'/SM_'+key) for key in plan.SCENERY}
    art['Owner']=u.load_asset(court.MATERIALS+'/M_Owner')
    require(all(art.values()),'Missing artwork')
    classes={name:u.EditorAssetLibrary.load_blueprint_class('/Game/Game/Blueprints/Actor/BP_'+name)
             for name in ('GymconnectorManager','MatchManager','ScholaEnv')}
    lighting()
    pos,rot=V(*plan.CAMERA),u.Rotator(pitch=1.2)
    cam=spawn(u.CameraActor,pos,'Skyreach Plaza','Views',rot)
    cam.camera_component.set_field_of_view(plan.FOV)
    spawn(u.PlayerStart,pos,'Arrival','Views',rot)
    gym=spawn(classes['GymconnectorManager'],V(0,0,2000),'Schola','Shared')
    for i,origin in enumerate(plan.ORIGINS):
        env=court.arena(i,origin,art,classes,plan,plan.SCENERY,'Skyreach')
        env.gym_connector_manager=gym
        structure(i,origin)
    require(levels.save_map(world,plan.MAP),'Failed to save Skyreach')


def verify_art(index,meshes):
    items=[a for a in meshes if a.actor_has_tag(f'Court_{index}') and a.actor_has_tag('Skyreach')]
    names=set()
    for a in items:
        c=a.static_mesh_component
        mesh=c.static_mesh
        names.add(mesh.get_name())
        require(mesh.get_bounds().box_extent.x>500,'Unexpected FBX scale '+mesh.get_name())
        require(a.get_actor_location()==V(*plan.ORIGINS[index],0),'Offset scenery')
        require(str(c.get_collision_profile_name())=='NoCollision','Decorative collision')
        for j,slot in enumerate(mesh.static_materials):
            mat=c.get_material(j)
            require(mat and mat.get_path_name().startswith(plan.ROOT+'/MI_'),'Missing material')
    require(names=={'SM_'+k for k in plan.SCENERY} and len(items)==len(names),'Scenery')
    ox,oy=plan.ORIGINS[index]
    for s,y in plan.RAMPS:
        path=nav.find_path_to_location_synchronously(world,V(ox+s*940,oy+y,80),V(ox+s*1850,oy+y,280))
        require(path and path.is_valid() and not path.is_partial() and
                path.path_points[-1].z>180,f'Ramp path {index} {s} {y}')
    for y in plan.PASSAGES:
        path=nav.find_path_to_location_synchronously(world,V(ox-640,oy+y,80),V(ox+640,oy+y,80))
        require(path and path.is_valid() and not path.is_partial() and
                path.get_path_length()<1450,f'Tunnel path {index} {y}')


generate='-GenerateSkyreach' in u.SystemLibrary.get_command_line()
if generate:
    if '-ImportSkyreach' in u.SystemLibrary.get_command_line():
        import skyreach_import
    create()
world=court.reload_map(plan.MAP)
if generate:
    u.SystemLibrary.execute_console_command(world,'RebuildNavigation')
court.verify(world,plan,verify_art,'SKYREACH')
if generate:
    require(levels.save_map(world,plan.MAP),'Navigation save')
u.log_warning('SKYREACH PASS 80 spawn paths, 32 ascents, 16 tunnels')
