"""Run with -ExecutePythonScript and the Skyreach map, never in PIE."""
from pathlib import Path
import sys
import unreal as u

sys.path.insert(0,str(Path(__file__).resolve().parent))
import skyreach_layout as plan

out = Path(__file__).resolve().parents[2]/'Saved/Skyreach'
out.mkdir(exist_ok=True,parents=True)
editor=u.get_editor_subsystem(u.UnrealEditorSubsystem)
actors=u.get_editor_subsystem(u.EditorActorSubsystem)
world=editor.get_editor_world()
assert world.get_name()=='Skyreach_5v5'
cam=next(a for a in actors.get_all_level_actors() if a.get_actor_label()=='Skyreach Plaza')
assert cam.get_actor_location()==u.Vector(*plan.CAMERA)
editor.set_level_viewport_camera_info(cam.get_actor_location(),cam.get_actor_rotation())
# Apply only in this offscreen editor, without changing project or user scalability.
for command in ('r.ShadowQuality 5','r.Shadow.CSM.MaxCascades 5','r.Shadow.DistanceScale 1',
                'r.Shadow.MaxCSMResolution 3072','r.Shadow.MaxResolution 3072',
                'r.Shadow.RadiusThreshold .005','r.ContactShadows 1',
                'r.AmbientOcclusionLevels 3','r.AmbientOcclusionMaxQuality 100',
                'r.BloomQuality 5','r.VolumetricCloud.ViewRaySampleMaxCount 512',
                'r.VolumetricRenderTarget 0',
                'r.HighResScreenshotDelay 18','r.ScreenPercentage 100',
                'r.Tonemapper.Quality 5','r.Tonemapper.Sharpen .2'):
    u.SystemLibrary.execute_console_command(world,command)
views = [('Plaza',None,None,plan.FOV),
         ('Overview',(-7700,-6300,7900),(-40,39),90),
         ('Outcrop',(-360,835,159),(11,46),76),
         ('Waterfall',(3510,1950,1060),(9,26),58)]
frame=index=0
task=None
busy=False


def tick(delta):
    global frame,task,busy,index
    if busy:
        return
    busy=True
    frame+=1
    try:
        name,pos,angles,fov=views[index]
        if frame==2 and pos:
            cam.set_actor_location_and_rotation(u.Vector(*pos),
                u.Rotator(pitch=angles[0],yaw=angles[1]),False,True)
            cam.camera_component.set_field_of_view(fov)
        if frame==44:
            scale=2 if name=='Plaza' and '-SkyreachPrint' in u.SystemLibrary.get_command_line() else 1
            suffix='2x' if scale==2 else ''
            task=u.AutomationLibrary.take_high_res_screenshot(1672*scale,940*scale,
                str(out/(name+suffix+'.png')),cam,delay=.1)
        if frame<120 or (task and not task.is_task_done() and frame<750):
            return
        if not task or not task.is_task_done():
            raise RuntimeError('Screenshot timeout: '+name)
        index+=1
        if index<len(views):
            frame=0
            return
    except Exception as error:
        u.log_error(str(error))
    finally:
        busy=False
    u.unregister_slate_post_tick_callback(handle)
    u.EditorPythonScripting.set_keep_python_script_alive(False)


handle=u.register_slate_post_tick_callback(tick)
u.EditorPythonScripting.set_keep_python_script_alive(True)
