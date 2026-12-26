"""Render the six role portraits (3 roles x 2 team colours) in UE. Saves no asset or level.

UnrealEditor-Cmd DE.uproject /Engine/Maps/Entry -ExecutePythonScript=<this> -RenderOffscreen
"""
from pathlib import Path

import unreal as u

OUT = Path(u.Paths.project_saved_dir()).resolve() / "Spectator"
BASE = "/Game/Game/Characters/Roles/"
ROLES = {"Strike": ("Lancer", 158, 74), "Vanguard": ("Vanguard", 161, 94), "Support": ("Healer", 157, 76)}
TEAMS = {"Red": u.LinearColor(1, 0.02, 0.02, 1), "Blue": u.LinearColor(0.06, 0, 1, 1)}
SIZE = 512
V, R = u.Vector, u.Rotator

actors = u.get_editor_subsystem(u.EditorActorSubsystem)
world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()


def spawn(cls, where=V(), rot=R()):
    return actors.spawn_actor_from_class(cls, where, rot, transient=True)


def light(where, power, colour):
    lamp = spawn(u.PointLight, where).light_component
    lamp.set_mobility(u.ComponentMobility.MOVABLE)
    lamp.set_intensity_units(u.LightUnits.CANDELAS)
    lamp.set_intensity(power)
    lamp.set_light_color(colour)
    lamp.set_attenuation_radius(1500)
    lamp.set_cast_shadows(False)


light(V(-230, -150, 230), 150, u.LinearColor(1, 0.96, 0.9, 1))
light(V(-220, 190, 170), 70, u.LinearColor(0.55, 0.7, 1, 1))
light(V(170, 120, 270), 48, u.LinearColor(0.5, 0.62, 1, 1))
light(V(150, -170, 230), 30, u.LinearColor(0.75, 0.6, 1, 1))

cam = spawn(u.SceneCapture2D)
cap = cam.capture_component2d
target = u.RenderingLibrary.create_render_target2d(world, SIZE, SIZE, u.TextureRenderTargetFormat.RTF_RGBA8)
cap.texture_target = target
cap.capture_every_frame = False
cap.capture_on_movement = False
cap.fov_angle = 26
cap.primitive_render_mode = u.SceneCapturePrimitiveRenderMode.PRM_USE_SHOW_ONLY_LIST
pp = cap.post_process_settings
pp.override_auto_exposure_method = True
pp.auto_exposure_method = u.AutoExposureMethod.AEM_MANUAL
pp.override_auto_exposure_apply_physical_camera_exposure = True
pp.auto_exposure_apply_physical_camera_exposure = False
pp.override_auto_exposure_bias = True
pp.auto_exposure_bias = 0.0
cap.post_process_settings = pp
cap.post_process_blend_weight = 1.0

shots = [(role, team) for role in ROLES for team in TEAMS]
state = {"i": 0, "frame": 0, "live": []}


def stage(role, team):
    for a in state["live"]:
        actors.destroy_actor(a)
    kit = ROLES[role][0]
    body = spawn(u.SkeletalMeshActor, V(), R(yaw=100))
    mesh = body.skeletal_mesh_component
    mesh.set_skeletal_mesh_asset(u.load_asset(f"{BASE}{kit}/SK_{kit}"))
    mesh.set_animation_mode(u.AnimationMode.ANIMATION_SINGLE_NODE)
    idle = u.load_asset(f"{BASE}{kit}/A_{kit}_Idle")
    mesh.set_editor_property("animation_data", u.SingleAnimationPlayData(anim_to_play=idle, saved_playing=False, saved_position=0.2))
    mesh.create_dynamic_material_instance(0).set_vector_parameter_value("TeamColor", TEAMS[team])
    state["live"] = [body]
    cap.clear_show_only_components()
    cap.show_only_actor_components(body)
    height, width = ROLES[role][1:]
    distance = width / 2 / 0.2309  # tan(13 deg)
    cam.set_actor_location_and_rotation(V(-distance, 0, height), R(), False, True)


def export(name):
    u.RenderingLibrary.export_render_target(world, target, str(OUT), name)


def tick(_):
    state["frame"] += 1
    f, (role, team) = state["frame"], shots[state["i"]]
    if f == 1:
        stage(role, team)
    elif f in (40, 41, 42):
        cap.capture_source = u.SceneCaptureSource.SCS_FINAL_COLOR_LDR
        cap.capture_scene()
    elif f == 46:
        export(f"raw_{role}_{team}_colour.png")
    elif f == 48:
        cap.capture_source = u.SceneCaptureSource.SCS_SCENE_COLOR_HDR
        cap.capture_scene()
    elif f == 52:
        export(f"raw_{role}_{team}_alpha.png")
        state["i"] += 1
        state["frame"] = 0
        if state["i"] == len(shots):
            u.unregister_slate_post_tick_callback(handle)
            u.log_warning("PORTRAITS DONE")
            u.EditorPythonScripting.set_keep_python_script_alive(False)
            u.SystemLibrary.quit_editor()


OUT.mkdir(parents=True, exist_ok=True)
handle = u.register_slate_post_tick_callback(tick)
u.EditorPythonScripting.set_keep_python_script_alive(True)
