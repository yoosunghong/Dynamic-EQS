"""Drive Blue on every court so the spectator screens have live matches to show.

Even courts get the hand-set vectors, odd courts the learned policy. Courts 2k and
2k+1 share the same effective seed, roles and opponent, which is what the comparison
screen pairs up. A new set of matches starts when all eight are over.

For watching only: nothing is written, and these matches are not evaluation data.
Start it through play.ps1.
"""
import argparse
import contextlib
import itertools
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/project1_fixed_vs_dynamic"))
import run_eval as ev  # noqa: E402
import spec  # noqa: E402

ARMS = ("manual", "dynamic")


def make_rows(game, seed_base, tier):
    rows = []
    for env in range(spec.ENVS_PER_BATCH):
        pair, arm = env // 2, ARMS[env % 2]
        seed_ue = seed_base + game * 100 + pair + spec.SEED_ENV_STRIDE * spec.ENVS_PER_BATCH
        rows.append(spec.Row("demo", 1, 1, 1, arm, f"Demo|{arm}|{game}-{pair}", env, (game + pair) % 3,
                             seed_ue - spec.SEED_ENV_STRIDE * env, seed_ue, tier, spec.BLUE_TEAM))
    return rows


def play(env, rows, policy, manual):
    obs, info = ev.reset_batch(env, rows)
    arm = {r.ue_env_id: r.arm for r in rows}
    role = {}
    for row in rows:
        for aid, agent in ev.read_initial_state(env, row, obs, info)["blue_agents"].items():
            role[aid] = agent["role"]
    while len(env._completed_envs) < len(rows):
        actions = {}
        for aid, name in role.items():
            court = env.agent_map[aid][0]
            if court in env._completed_envs:
                continue
            seen = np.asarray(obs[aid][:spec.AGENT_OBS_DIM], dtype=np.float32)
            actions[aid] = (manual[name] if arm[court] == "manual"
                            else np.clip(policy(name, seen), -1.0, 1.0)).astype(np.float32)
        obs, _, _, _, info = env.step(actions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=50051)
    parser.add_argument("--seed", type=int, default=7_100_000)
    parser.add_argument("--tier", type=int, default=3, help="Red difficulty, 0 to 3")
    parser.add_argument("--games", type=int, default=0, help="stop after this many sets (0 = keep going)")
    args = parser.parse_args()
    # The training wrapper reports every reset and hundred steps; only errors matter here.
    say = sys.stdout.write
    with open(os.devnull, "w", encoding="utf-8") as sink, contextlib.redirect_stdout(sink):
        run(args, say)


def run(args, say):
    design = spec.load_design()
    policy = ev.load_policy_fn(str(ROOT / design["checkpoint"]))
    from env_wrapper import DEEntityCentricEnv

    env = DEEntityCentricEnv(host="localhost", port=args.port, num_envs=spec.ENVS_PER_BATCH,
                             agents_per_env=5, strict_eval=True, rpc_timeout=120, post_reset_delay=1.0)
    try:
        for game in range(args.games) if args.games else itertools.count():
            say(f"match set {game + 1}\n")
            play(env, make_rows(game, args.seed, args.tier), policy, design["manual_vectors"])
    finally:
        env.close()


if __name__ == "__main__":
    main()
