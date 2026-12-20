"""
Build mean.json (arm M) from the calibration stage of a run.

For each calibration match and role: average the vectors that were actually
used for an EQS request (after clamp, before the engine's scale factor).
Requests that ran but failed are included; steps where no query ran (dead
agent) are not. Then average the per-match means with equal weight.

  python make_mean.py --run runs/r1
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import spec  # noqa: E402
from spec import ACTION_DIM, ROLES, SpecError  # noqa: E402

SATURATION = 0.99


def build_mean(decisions_path: str, episodes_path: str, rows) -> dict:
    wanted = {r.pair_id for r in rows if r.stage == "calibration"}

    valid = set()
    with open(episodes_path, encoding="utf-8", newline="") as f:
        for rec in csv.DictReader(f):
            if rec["stage"] == "calibration" and rec["arm"] == "dynamic":
                if rec["valid"] == "1":
                    valid.add(rec["pair_id"])
                else:
                    valid.discard(rec["pair_id"])     # a later invalid re-run voids it
    missing = sorted(wanted - valid)
    if missing:
        raise SpecError(f"calibration is incomplete: no valid match for {missing}")

    # pair_id → role → list of vectors
    per_match = defaultdict(lambda: defaultdict(list))
    with open(decisions_path, encoding="utf-8", newline="") as f:
        for rec in csv.DictReader(f):
            if rec["stage"] != "calibration" or rec["pair_id"] not in valid:
                continue
            if rec["query_ran"] != "1":
                continue
            per_match[rec["pair_id"]][rec["role"]].append(
                [float(rec[f"sent{i}"]) for i in range(ACTION_DIM)])

    out = {"mean": {}, "std_between_matches": {}, "std_within_pooled": {},
           "saturation_fraction": {}, "n_requests": {}, "n_episodes": {}, "episodes_without_requests": {}}
    for role in ROLES:
        match_means, pooled, empty = [], [], []
        for pid in sorted(wanted):
            vecs = per_match[pid].get(role)
            if not vecs:
                empty.append(pid)
                continue
            arr = np.asarray(vecs, dtype=np.float64)
            match_means.append(arr.mean(axis=0))
            pooled.append(arr)
        if not match_means:
            raise SpecError(f"role {role}: no EQS requests in any calibration match")
        mm = np.stack(match_means)
        allv = np.concatenate(pooled)
        out["mean"][role] = [round(float(x), 6) for x in mm.mean(axis=0)]
        out["std_between_matches"][role] = [round(float(x), 6) for x in mm.std(axis=0)]
        out["std_within_pooled"][role] = [round(float(x), 6) for x in allv.std(axis=0)]
        out["saturation_fraction"][role] = [round(float(x), 6) for x in (np.abs(allv) > SATURATION).mean(axis=0)]
        out["n_requests"][role] = int(len(allv))
        out["n_episodes"][role] = int(len(match_means))
        out["episodes_without_requests"][role] = empty
    return out


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):      # redirected output is cp949 on Korean Windows
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    ap.add_argument("--schedule", default=spec.DEFAULT_SCHEDULE)
    args = ap.parse_args(argv)

    rows = spec.load_schedule(args.schedule)
    with open(os.path.join(args.run, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)

    result = build_mean(os.path.join(args.run, "decisions.csv"),
                        os.path.join(args.run, "episodes.csv"), rows)
    result = {
        "order": list(spec.WEIGHT_ORDER),
        "roles": list(ROLES),
        "coordinate": "after clamp to [-1, 1], before WeightScaleFactor",
        "checkpoint_sha256": manifest["checkpoint_sha256"],
        "calibration_seeds_sha256": spec.calibration_seeds_sha(rows),
        **result,
    }
    out_path = os.path.join(args.run, "mean.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    spec.load_mean(out_path)        # same checks the evaluator will apply
    for role in ROLES:
        print(f"{role:9s} n_ep={result['n_episodes'][role]:2d} n_req={result['n_requests'][role]:6d} "
              f"mean={result['mean'][role]}")
        if result["episodes_without_requests"][role]:
            print(f"  WARNING: no {role} requests in {result['episodes_without_requests'][role]} — investigate")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
