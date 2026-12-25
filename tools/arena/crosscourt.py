"""UE 5.6 Python commandlet. Defaults to read-only verification. See README.md."""
from pathlib import Path
import sys
import unreal as u

sys.path.insert(0, str(Path(__file__).resolve().parent))
import layout as field

MAP = "/Game/Game/Maps/Training/Crosscourt_5v5"
MATERIALS = "/Game/Game/Maps/Training/Crosscourt"
V = u.Vector
actors = u.get_editor_subsystem(u.EditorActorSubsystem)
levels = u.EditorLoadingAndSavingUtils
nav = u.NavigationSystemV1
INDUSTRIAL = MATERIALS + "/Industrial"
SCENERY = ("Deck", "Barricades", "Perimeter")
EFFECTS = ("Claim", "DeployRed", "DeployBlue")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def ownership_material():
    # ADECapturePoint writes TeamColor on its own PointMesh at runtime.
    path = MATERIALS + "/M_Owner"
    if u.EditorAssetLibrary.does_asset_exist(path):
        return u.load_asset(path)
    mat = u.AssetToolsHelpers.get_asset_tools().create_asset(
        "M_Owner", MATERIALS, u.Material, u.MaterialFactoryNew())
    lib = u.MaterialEditingLibrary
    param = lib.create_material_expression(mat, u.MaterialExpressionVectorParameter, -300, 0)
    param.set_editor_property("parameter_name", "TeamColor")
    param.set_editor_property("default_value", u.LinearColor(.5, .5, .5, 1))
    require(lib.connect_material_property(param, "", u.MaterialProperty.MP_BASE_COLOR), path)
    lib.recompile_material(mat)
    require(u.EditorAssetLibrary.save_loaded_asset(mat), path)
    return mat


def spawn(cls, pos, label, folder, rotation=u.Rotator()):
    actor = actors.spawn_actor_from_class(cls, pos, rotation)
    require(actor, label)
    actor.set_actor_label(label)
    actor.set_folder_path(folder)
    return actor


def arena(index, origin, art, classes, field=field, scenery=SCENERY, style="Foundry"):
    folder = f"Court_{index:02d}"

    def at(x, y, z):
        return V(origin[0] + x, origin[1] + y, z)

    def solid(name, x, y, z, dx, dy, dz):
        actor = spawn(u.StaticMeshActor, at(x, y, z), name, folder + "/Collision")
        c = actor.static_mesh_component
        c.set_static_mesh(u.load_asset("/Engine/BasicShapes/Cube"))
        c.set_collision_profile_name("BlockAll")
        c.set_visibility(False)
        c.set_cast_shadow(False)
        actor.set_actor_scale3d(V(dx / 100, dy / 100, dz / 100))
        return actor

    def dress(key, x=0, y=0, suffix=""):
        actor = spawn(u.StaticMeshActor, at(x, y, 0), key + suffix, folder + "/" + style)
        c = actor.static_mesh_component
        c.set_static_mesh(art[key])
        c.set_collision_profile_name("NoCollision")
        if key in EFFECTS:
            c.set_cast_shadow(False)
        actor.tags = [style, f"Court_{index}"]
        return actor

    length, width = field.LENGTH, field.WIDTH
    solid("Floor", 0, 0, -60, length + 300, width + 300, 120)
    for i, (x, y, dx, dy, h) in enumerate(field.walls()):
        solid(f"Wall_{i}", x, y, h / 2, dx, dy, h)
    for i, (x, y, dx, dy, h) in enumerate(field.cover()):
        block = solid(f"Cover_{i:02d}", x, y, h / 2, dx, dy, h)
        block.tags = ["Cover", "ScopedCover", f"CoverEnv_{index}"]
    for key in scenery:
        mesh_actor = dress(key)
        if key in getattr(field, "UNSHADOWED", ()):
            mesh_actor.static_mesh_component.set_cast_shadow(False)

    # The flat court excludes obstacle tops. Raised walkways need more headroom.
    volume = spawn(u.NavMeshBoundsVolume, at(0, 0, -60), "Navigation", folder)
    volume.set_actor_scale3d(V(length / 200, width / 200, getattr(field, "NAV_SCALE_Z", 2)))
    nav.get_navigation_system(volume).on_navigation_bounds_updated(volume)

    points = []
    for letter, (x, y) in field.POINTS.items():
        cp = spawn(u.DECapturePoint, at(x, y, 100), "Point_" + letter, folder)
        cp.point_id = getattr(u.CapturePointID, "POINT_" + letter)
        cp.env_id = index
        cp.initial_owner = -1
        cp.set_editor_property("show_debug_info", False)
        cp.capture_zone.set_sphere_radius(500)
        if "Claim" in art:
            dress("Claim", x, y, "_" + letter)
        cp.point_mesh.set_static_mesh(u.load_asset("/Engine/BasicShapes/Cylinder"))
        cp.point_mesh.set_material(0, art["Owner"])
        cp.point_mesh.set_collision_profile_name("NoCollision")
        cp.point_mesh.set_relative_location(V(0, 0, -95), False, False)
        cp.point_mesh.set_relative_scale3d(V(3.36, 3.36, .02))
        points.append(cp)

    teams = []
    for team, color in enumerate(("Red", "Blue")):
        sign = 2 * team - 1
        x = sign * field.SPAWN_X
        area = spawn(u.DESpawnArea, at(x, 0, 105), color + "_Spawn", folder)
        area.env_id = index
        area.team_id = team
        area.spawn_volume.set_box_extent(V(*field.SPAWN_EXTENT, 100))
        area.spawn_volume.set_hidden_in_game(True)
        config = u.DETeamConfiguration()
        config.team_id = team
        config.de_spawn_area = area
        config.team_data = u.load_asset(f"/Game/Game/Data/DA_{color}Team")
        teams.append(config)
        if "Deploy" + color in art:
            dress("Deploy" + color, x, 0)

    manager = spawn(classes["MatchManager"], at(0, 0, 850), "Match", folder)
    manager.team_configs = teams
    manager.env_capture_points = points
    manager.reward_data = u.load_asset("/Game/Game/Data/DA_Reward")
    manager.agents_per_team = 5
    manager.set_editor_property("spawn_radius", field.SCATTER)
    manager.max_match_duration = 300
    manager.win_score_threshold = 600
    manager.rl_training_mode = True
    manager.use_scripted_opponent = True
    manager.scripted_opponent_team_id = 0
    env = spawn(classes["ScholaEnv"], at(0, 0, 100), "Environment", folder)
    env.environment_id = index
    env.owned_match_manager = manager
    env.trainer_class = u.EditorAssetLibrary.load_blueprint_class("/Game/Game/Blueprints/AI/AIC/BP_Trainer")
    return env


def create():
    world = levels.new_blank_map(False)
    require(world.get_path_name().startswith("/Temp/"), "Expected a blank world")
    art = {key: u.load_asset(INDUSTRIAL + "/SM_" + key) for key in SCENERY + EFFECTS}
    require(all(art.values()), "Run import_foundry.py before generating Crosscourt")
    art["Owner"] = ownership_material()
    classes = {n: u.EditorAssetLibrary.load_blueprint_class("/Game/Game/Blueprints/Actor/BP_" + n)
               for n in ("GymconnectorManager", "MatchManager", "ScholaEnv")}
    sun = spawn(u.DirectionalLight, V(0, 0, 3000), "Key", "Shared", u.Rotator(pitch=-36, yaw=32))
    sun.light_component.set_mobility(u.ComponentMobility.MOVABLE)
    sun.light_component.set_intensity(6)
    sky = spawn(u.SkyLight, V(0, 0, 3200), "Sky", "Shared")
    sky.light_component.set_mobility(u.ComponentMobility.MOVABLE)
    sky.light_component.set_intensity(1.25)
    spawn(u.SkyAtmosphere, V(), "Atmosphere", "Shared")
    spawn(u.PlayerStart, V(0, 0, 8800), "Overview", "Shared", u.Rotator(pitch=-89, yaw=90))
    envs = [arena(i, origin, art, classes) for i, origin in enumerate(field.ORIGINS)]
    gym = spawn(classes["GymconnectorManager"], V(0, 0, 2000), "Schola", "Shared")
    require(gym.connector, "RPC connector missing")
    for env in envs:
        env.gym_connector_manager = gym
    require(levels.save_map(world, MAP), "Could not save Crosscourt")
    u.log("CROSSCOURT geometry saved")


def reload_map(path=MAP):
    require(u.get_editor_subsystem(u.LevelEditorSubsystem).load_level(path), path)
    world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
    require(world.get_path_name() == path + "." + path.rsplit("/", 1)[1], world.get_path_name())
    return world


def verify_art(index, meshes):
    ox, oy = field.ORIGINS[index]
    items = [a for a in meshes if a.actor_has_tag(f"Court_{index}") and a.actor_has_tag("Foundry")]
    expected = [(k, 0, 0) for k in SCENERY]
    expected.extend(("Claim", x, y) for x, y in field.POINTS.values())
    expected.extend([("DeployRed", -field.SPAWN_X, 0), ("DeployBlue", field.SPAWN_X, 0)])
    require(len(items) == len(expected), f"Court {index} art count")
    for a in items:
        comp = a.static_mesh_component
        mesh = comp.static_mesh
        key = mesh.get_name().removeprefix("SM_")
        pos = a.get_actor_location()
        expected.remove((key, pos.x-ox, pos.y-oy))
        require(pos.z == 0 and str(comp.get_collision_profile_name()) == "NoCollision", key)
        for j, slot in enumerate(mesh.static_materials):
            mat = comp.get_material(j)
            require(mat and mat.get_path_name().startswith(INDUSTRIAL + "/MI_"), f"{key} material {j}")
        if key in EFFECTS:
            require(mesh.get_num_triangles(0) == (576 if key == "Claim" else 768), key)
            require(comp.get_material(0).get_name() == "MI_" + key, key)
            require(u.get_default_object(u.StaticMeshEditorSubsystem).get_num_uv_channels(mesh, 0) == 2,
                    "Particle motion UV missing")


def verify_court(world, index, meshes, field=field):
    ox, oy = field.ORIGINS[index]

    def trace(x, y, z, x2, y2, z2):
        return u.SystemLibrary.line_trace_single(
            world, V(ox + x, oy + y, z), V(ox + x2, oy + y2, z2),
            u.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], u.DrawDebugTrace.NONE, True)

    covers = [a for a in meshes if a.actor_has_tag(f"CoverEnv_{index}")]
    require(len(covers) == len(list(field.cover())), "Missing cover")
    actual = set()
    for a in covers:
        require(a.actor_has_tag("Cover") and a.actor_has_tag("ScopedCover"), "Unscoped cover")
        center, ext = a.get_actor_bounds(True)
        actual.add(tuple(round(k) for k in (center.x - ox, center.y - oy, ext.x*2, ext.y*2, ext.z*2)))
    require(actual == set(field.cover()), f"Cover geometry {index}")
    for x, y, dx, dy, height in field.walls():
        require(trace(x, y, height + 50, x, y, 50), f"Missing wall {x} {y}")
    for x, y in field.POINTS.values():
        require(trace(x, y, 100, x, y, -50), f"No floor under point {x} {y}")
    ex, ey = (v + field.SCATTER for v in field.SPAWN_EXTENT)
    for side in (-1, 1):
        sx = side * field.SPAWN_X
        for dx, dy in [(0, 0), (-ex, ey), (ex, ey), (-ex, -ey), (ex, -ey)]:
            x, y = sx + dx, dy
            require(trace(x, y, 100, x, y, -50), f"No floor at spawn {x} {y}")
            require(trace(x, y, 160, -x, y, 160), "Exposed spawn")
    for j, (tx, ty) in enumerate(field.ORIGINS):
        if j > index:
            path = nav.find_path_to_location_synchronously(world, V(ox, oy, 100), V(tx, ty, 100))
            require(not path or not path.is_valid() or path.is_partial(), f"Connected courts {index}, {j}")


def verify(world, field=field, verify_art=verify_art, style="CROSSCOURT"):
    all_actors = actors.get_all_level_actors()
    envs = [a for a in all_actors if isinstance(a, u.DEScholaEnvironment)]
    meshes = [a for a in all_actors if isinstance(a, u.StaticMeshActor)]
    require(all(a.static_mesh_component.static_mesh for a in meshes), "Missing mesh")
    require(sorted(e.environment_id for e in envs) == list(range(8)), "Invalid environments")
    u.log(f"{style} {len(meshes)} meshes, {sum(isinstance(a, u.RecastNavMesh) for a in all_actors)} Recast")
    if style == "CROSSCOURT":
        shader = u.load_asset(INDUSTRIAL + "/M_RisingSparks")
        for prop in (u.MaterialProperty.MP_WORLD_POSITION_OFFSET, u.MaterialProperty.MP_EMISSIVE_COLOR):
            require(u.MaterialEditingLibrary.get_material_property_input_node(shader, prop), "Particle shader")
    count = 0
    for env in envs:
        i = env.environment_id
        verify_court(world, i, meshes, field)
        verify_art(i, meshes)
        manager = env.owned_match_manager
        require(env.trainer_class and env.gym_connector_manager.connector and manager.reward_data, "Setup")
        require(manager.agents_per_team == 5 and manager.use_scripted_opponent, "Teams")
        require(manager.win_score_threshold == 600 and manager.max_match_duration == 300, "Rules")
        require([p.point_id.name for p in manager.env_capture_points] ==
                ["POINT_" + label for label in field.POINTS], "CP order")
        require(sorted(t.team_id for t in manager.team_configs) == [0, 1], "Team IDs")
        ox, oy = field.ORIGINS[i]
        require(env.get_actor_location() == V(ox, oy, 100), "Observer origin")
        for cp, (x, y) in zip(manager.env_capture_points, field.POINTS.values()):
            require(cp.point_mesh.static_mesh and cp.point_mesh.get_material(0).get_name() == "M_Owner",
                    "Missing ownership marker")
            require(cp.get_actor_location() == V(ox + x, oy + y, 100) and cp.initial_owner == -1
                    and cp.capture_zone.get_scaled_sphere_radius() == 500, "CP placement")
        for team in manager.team_configs:
            area = team.de_spawn_area
            require(area.env_id == i and team.team_id == area.team_id and team.team_data, "Spawn")
            sx = (2 * team.team_id - 1) * field.SPAWN_X
            require(area.get_actor_location() == V(ox + sx, oy, 105), "Spawn placement")
            require(area.spawn_volume.get_scaled_box_extent() == V(*field.SPAWN_EXTENT, 100), "Spawn bounds")
            for p in manager.env_capture_points:
                require(p.env_id == i, "Wrong capture point")
                path = nav.find_path_to_location_synchronously(
                    world, area.get_actor_location(), p.get_actor_location())
                require(path and path.is_valid() and not path.is_partial(), f"No path {i} {team.team_id} {p.point_id}")
                count += 1
    u.log(f"{style} PASS paths={count}")


if __name__ == "__main__":
    if "-GenerateCrosscourt" in u.SystemLibrary.get_command_line():
        create()
        current = reload_map()
        u.SystemLibrary.execute_console_command(current, "RebuildNavigation")
        verify(current)
        require(levels.save_map(current, MAP), "Failed to save navigation")
    else:
        verify(reload_map())
