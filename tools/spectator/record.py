"""Record the spectator screens frame by frame. Runs inside Unreal; start it with record.ps1.

Each take is a generator that advances once per frame at a fixed 30 fps game clock and
yields SCREEN (frame with the interface), CLEAN (without it) or SKIP (no frame).
Frames go to Saved/Spectator/takes/<take>/00000.bmp (record.ps1 packs them to PNG), with one JSON line per frame.
"""
import json
import math
import os
import traceback

import unreal

ROOT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
OUT = ROOT + "Saved/Spectator/takes/"
DT = 1 / 30
BLUE, RED = 1, 0
SCREEN, CLEAN, SKIP = "-showui", "", None
V = unreal.Vector


def every(kind):
    world = pc.get_world()
    return [x for x in unreal.ObjectIterator(kind) if x.get_world() == world]


def court(index):
    """Environment 2k is hand-set, 2k+1 is the policy (play.py)."""
    return next(m for m in every(unreal.DEMatchManager) if env_id(m) == index)


def env_id(match):
    agents = match.k2_get_team_agents(BLUE)
    return agents[0].get_editor_property("env_id") if agents else -1


def alive(agent):
    return agent.get_health_percentage() > 0


def team(match, side):
    return [a for a in match.k2_get_team_agents(side) if a and alive(a)]


def points(match):
    env = env_id(match)
    return [p for p in every(unreal.DECapturePoint) if p.get_editor_property("env_id") == env]


def centre(match):
    spots = [p.get_actor_location() for p in points(match)]
    return V(*(sum(getattr(p, k) for p in spots) / len(spots) for k in "xyz"))


def dist(a, b):
    return math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2)


def lerp(a, b, t):
    return V(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t)


def ease(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


def camera(eye, target):
    pc.get_controlled_pawn().set_actor_location(eye, False, True)
    pc.set_control_rotation(unreal.MathLibrary.find_look_at_rotation(eye, target))


def clear(a, b, skip):
    return not unreal.SystemLibrary.line_trace_single(
        pc, a, b, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, skip, unreal.DrawDebugTrace.NONE, True)


def fights(matches, reach):
    """Blue and Red who can see each other, nearest first."""
    found = []
    for m in matches:
        for b in team(m, BLUE):
            for r in team(m, RED):
                d = dist(b.get_actor_location(), r.get_actor_location())
                if 250 < d < reach and clear(b.get_actor_location(), r.get_actor_location(), [b, r]):
                    found.append((d, b, r))
    return [(b, r) for _, b, r in sorted(found, key=lambda x: x[0])]


def screen_of(agent, lift=20):
    p = agent.get_actor_location()
    q = pc.project_world_location_to_screen(V(p.x, p.y, p.z + lift), True)
    return [q.x, q.y] if q else None


# --- takes -----------------------------------------------------------------

def compare():
    """Both courts of pair 0 from the first second."""
    home = centre(court(0))
    camera(V(home.x + 900, home.y, 900), home)
    yield SKIP
    pc.toggle_compare()
    for _ in range(12):
        yield SKIP
    for _ in range(int(40 / DT)):
        yield SCREEN
    pc.toggle_compare()


def capture():
    """The first point Blue reaches, from neutral to taken."""
    m = court(1)
    while True:
        near = [(dist(a.get_actor_location(), p.get_actor_location()), p.get_name(), p)
                for p in points(m) for a in team(m, BLUE)]
        if near and min(near)[0] < 1500:
            break
        yield SKIP
    point = min(near)[2]
    c = point.get_actor_location()
    after = 0
    for i in range(int(40 / DT)):
        a = math.radians(-32 + i * DT * 2)
        camera(V(c.x + 1080 * math.cos(a), c.y + 1080 * math.sin(a), c.z + 900), V(c.x, c.y, c.z + 90))
        info["point"] = [point.get_capture_progress(), point.get_ownership(), point.get_capturing_team()]
        yield SCREEN
        after += point.get_ownership() == BLUE
        if after > 60:
            break


def select():
    """Free camera, one click on an agent with open ground behind it, hologram and panel."""
    m = court(1)
    beams = [p.get_actor_location() for p in points(m)]
    pick = None
    while pick is None:
        if m.get_match_timer() > 12:
            for agent in team(m, BLUE):
                f = agent.get_actor_location()
                near = min(dist(f, q) for q in beams)
                for k in range(16) if 450 < near < 1500 else ():
                    x, y = math.cos(k * math.tau / 16), math.sin(k * math.tau / 16)
                    eye = V(f.x + x * 640, f.y + y * 640, f.z + 200)
                    far = [V(f.x - x * 3200 + y * w, f.y - y * 3200 - x * w, f.z + 60) for w in (-900, 0, 900)]
                    if clear(f, eye, [agent]) and all(clear(V(f.x, f.y, f.z + 60), q, [agent]) for q in far):
                        pick = agent, V(x * 560, y * 560, 175)
                        break
                if pick:
                    break
        if pick is None:
            yield SKIP
    agent, off = pick
    focus = agent.get_actor_location()
    pull = 1.0
    for i in range(int(8 / DT)):
        focus = lerp(focus, agent.get_actor_location(), .12)
        want = next((k for k in (1, .85, .7, .55, .4) if clear(
            focus, V(focus.x + off.x * k * 1.1, focus.y + off.y * k * 1.1, focus.z + off.z), [agent])), .4)
        pull += (want - pull) * .1
        camera(V(focus.x + off.x * pull, focus.y + off.y * pull, focus.z + off.z), V(focus.x, focus.y, focus.z + 60))
        info["agent"] = screen_of(agent)
        if i == 45:
            pc.select_agent(agent)
            info["click"] = 1
        if not alive(agent):
            break
        yield SCREEN
    pc.go_back()


def third():
    """Third person of three agents in a fight, one after the other."""
    m = court(1)
    seen = []
    for part in range(3):
        for _ in range(900):
            pairs = [p for p in fights([m], 2000) if p[0].get_commanded_class() not in seen]
            if pairs:
                break
            yield SKIP
        agent, enemy = pairs[0] if pairs else (team(m, BLUE)[0], None)
        seen.append(agent.get_commanded_class())
        if part == 0:
            # Start the first move from just behind the agent instead of across the map.
            p, f = agent.get_actor_location(), agent.get_actor_rotation().get_forward_vector()
            camera(V(p.x - f.x * 700, p.y - f.y * 700, p.z + 330), p)
            yield SKIP
        pc.view_agent(agent)
        info["view"] = agent.get_name()
        for i in range(int(8 / DT)):
            if not alive(agent) and i > 60:
                break
            yield SCREEN
    pc.go_back()
    pc.go_back()


def combat():
    """Close shots of live fights on every court, without the interface."""
    shots, last = 0, None
    courts = [court(i) for i in range(8)]
    beams = [p.get_actor_location() for p in every(unreal.DECapturePoint)]
    while shots < 7:
        pairs = [p for p in fights(courts, 1700) if p[0] != last
                 and min(dist(p[0].get_actor_location(), q) for q in beams) > 420]
        if not pairs:
            yield SKIP
            continue
        b, r = pairs[0]
        last = b
        side = 1 if shots % 2 else -1
        d = r.get_actor_location() - b.get_actor_location()
        yaw = math.atan2(d.y, d.x)
        eye = None
        for i in range(int(4 / DT)):
            if not alive(b) or (not alive(r) and i > 45):
                break
            bl, rl = b.get_actor_location(), r.get_actor_location()
            want = math.atan2(rl.y - bl.y, rl.x - bl.x)
            yaw += (math.remainder(want - yaw, math.tau)) * .06
            fx, fy = math.cos(yaw), math.sin(yaw)
            goal = V(bl.x - fx * 300 - fy * 170 * side, bl.y - fy * 300 + fx * 170 * side, bl.z + 95)
            if not clear(V(bl.x, bl.y, bl.z + 40), goal, [b, r]):
                goal = V(bl.x - fx * 130 - fy * 60 * side, bl.y - fy * 130 + fx * 60 * side, bl.z + 210)
            eye = goal if eye is None else lerp(eye, goal, .15)
            camera(eye, lerp(V(bl.x, bl.y, bl.z + 25), rl, .36))
            info["shot"] = shots
            yield SKIP if i < 3 else CLEAN
        shots += 1


def aerial():
    """Slow descent over the whole court."""
    m = court(1)
    c = centre(m)
    for i in range(int(11 / DT)):
        t = i * DT / 11
        a = math.radians(150 + 45 * t)
        r = 5200 - 1500 * ease(t)
        camera(V(c.x + r * math.cos(a), c.y + r * math.sin(a), c.z + 3300 - 1100 * ease(t)), V(c.x, c.y, c.z))
        yield CLEAN


# --- driver ----------------------------------------------------------------

pc = None
info = {}
queue = []
started = False
take = None
frame = 0


def ready():
    global pc
    if pc is None:
        pc = next((p for p in unreal.ObjectIterator(unreal.DESpectatorController) if p.get_controlled_pawn()), None)
    if pc is None:
        return False
    matches = every(unreal.DEMatchManager)
    return len(matches) == 8 and all(0 < m.get_match_timer() < 30 and len(team(m, BLUE)) == 5 for m in matches)


def step(_):
    global take, frame, started
    try:
        if take is None:
            if not queue or not (started or ready()):
                return
            started = True
            name = queue.pop(0)
            unreal.log(f"RECORD start {name}")
            os.makedirs(OUT + name, exist_ok=True)
            take, frame = (name, globals()[name]()), 0
        name, run = take
        info.clear()
        try:
            mode = next(run)
        except StopIteration:
            unreal.log(f"RECORD done {name} {frame}")
            take = None
            if not queue:
                unreal.SystemLibrary.quit_game(pc, None, unreal.QuitPreference.QUIT, False)
            return
        if mode is SKIP:
            return
        info["time"] = court(1).get_match_timer()
        with open(f"{OUT}{name}/frames.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"frame": frame, **info}) + "\n")
        unreal.SystemLibrary.execute_console_command(pc, f'shot {mode} -nosuffix filename="{OUT}{name}/{frame:05d}.bmp"')
        frame += 1
    except Exception:
        unreal.log_error("RECORD " + traceback.format_exc())
        take = None


queue[:] = os.environ["DE_TAKES"].split(",")
unreal.register_slate_post_tick_callback(step)
