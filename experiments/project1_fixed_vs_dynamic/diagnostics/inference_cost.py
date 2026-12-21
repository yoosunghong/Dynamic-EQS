"""
Inference cost of the dynamic arm, measured offline (no Unreal).

A fixed arm sends a constant per role, so its per-decision cost is zero. The
dynamic arm runs one forward pass per agent per step. This script times that
pass the way run_eval.py runs it: one observation per call, one torch thread,
CPU. Inputs are random 226-vectors (the evaluator does not log observations),
so the numbers are the cost of the network, not of any particular match.

    python diagnostics/inference_cost.py            # prints a table, writes inference_cost.json
"""
import json
import os
import statistics
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import run_eval  # noqa: E402
import spec  # noqa: E402

N_WARMUP, N_CALLS, REPEATS = 200, 2000, 5


def main():
    with open(os.path.join(spec.REPO_ROOT, "docs", "improvement", "design_r2.json"), encoding="utf-8") as f:
        design = json.load(f)
    ckpt = os.path.join(spec.REPO_ROOT, design["checkpoint"])
    policy_fn = run_eval.load_policy_fn(ckpt)
    rng = np.random.default_rng(0)
    obs = rng.uniform(-1, 1, size=(N_CALLS, 226)).astype(np.float32)
    out = {"checkpoint": design["checkpoint"], "torch_threads": 1, "calls_per_repeat": N_CALLS,
           "repeats": REPEATS, "input": "uniform(-1, 1) 226-vectors, seed 0", "roles": {}}
    for role in run_eval.ROLES:
        for i in range(N_WARMUP):
            policy_fn(role, obs[i])
        per_call = []
        for _ in range(REPEATS):
            t0 = time.perf_counter()
            for i in range(N_CALLS):
                policy_fn(role, obs[i])
            per_call.append((time.perf_counter() - t0) / N_CALLS * 1e3)
        out["roles"][role] = {"ms_per_call_median": statistics.median(per_call),
                              "ms_per_call_min": min(per_call), "ms_per_call_max": max(per_call)}
        print(f"{role:9s} {statistics.median(per_call):.3f} ms/call (min {min(per_call):.3f}, max {max(per_call):.3f})")
    med = statistics.mean(r["ms_per_call_median"] for r in out["roles"].values())
    out["ms_per_team_step_5_agents"] = 5 * med
    out["ms_per_batch_step_40_agents"] = 40 * med
    print(f"5 agents (one team step): {5 * med:.2f} ms; 40 agents (8 envs): {40 * med:.2f} ms")
    path = os.path.join(HERE, "inference_cost.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=2)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
