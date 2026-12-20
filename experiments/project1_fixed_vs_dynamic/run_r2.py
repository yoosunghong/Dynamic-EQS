"""
Runs the r2 experiment: dynamic weights against the best of five fixed candidates.

Same engine contract, reset checks, validity rules and output files as
run_eval.py (its run_batch plays every batch). Only the arms differ:

  dev   f000 f025 f050 f075 f100   constant per role, (1 - t) * H + t * M
  test  dynamic, tuned             tuned = the candidate in <out>/selected.json

  python run_eval.py --selftest                 # engine contract check, as for r1
  python run_r2.py --stage dev  --out runs/r2
  python select_fixed.py --run runs/r2          # fixes the candidate -> selected.json
  python run_r2.py --stage test --out runs/r2
  python analyze_r2.py --run runs/r2
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_eval  # noqa: E402
import spec  # noqa: E402
import spec_r2  # noqa: E402
from spec import SpecError  # noqa: E402

_PKG = "experiments/project1_fixed_vs_dynamic/"
CODE_PATHS = run_eval.CODE_PATHS + (_PKG + "run_r2.py", _PKG + "spec_r2.py")


def write_manifest(out_dir: str, args, design: dict, schedule_path: str, checkpoint_dir: str,
                   ckpt_sha: dict, selected) -> None:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "manifest.json")
    manifest = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            manifest = json.load(f)
    fixed = {
        "code": {p: run_eval._git("rev-parse", f"HEAD:{p}") for p in CODE_PATHS},
        "design_sha256": design["_sha256"],
        "schedule_sha256": spec.sha256_file(schedule_path),
        "checkpoint": os.path.relpath(checkpoint_dir, spec.REPO_ROOT).replace(os.sep, "/"),
        "checkpoint_sha256": ckpt_sha,
        "map": design.get("map"),
        "weight_order": list(spec.WEIGHT_ORDER),
        "candidates": {c: {r: [float(x) for x in v] for r, v in t.items()}
                       for c, t in design["candidate_vectors"].items()},
    }
    for key, value in fixed.items():
        if key in manifest and manifest[key] != value:
            raise SpecError(f"{out_dir} was started with a different {key}; use a new --out directory")
    manifest.update(fixed)
    head, dirty = run_eval._git("rev-parse", "HEAD"), bool(run_eval._git("status", "--short"))
    manifest.setdefault("git_head", head)
    manifest["git_dirty"] = bool(manifest.get("git_dirty")) or dirty
    if selected is not None:
        if manifest.get("selected_sha256", selected["_sha256"]) != selected["_sha256"]:
            raise SpecError(f"{out_dir}: selected.json changed after the test stage started")
        manifest["selected_sha256"] = selected["_sha256"]
        manifest["selected"] = selected["selected"]
    manifest.setdefault("sessions", []).append({
        "started": datetime.now().isoformat(timespec="seconds"),
        "stage": args.stage, "batches": args.batches, "host_port": f"{args.host}:{args.port}",
        "git_head": head, "git_dirty": dirty,
    })
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=spec_r2.STAGES, required=True)
    ap.add_argument("--batches", help="e.g. 4-7 or 16,17,18 (default: every batch of the stage)")
    ap.add_argument("--out", required=True, help="run directory")
    ap.add_argument("--design", default=spec_r2.DEFAULT_DESIGN)
    ap.add_argument("--schedule", default=spec_r2.DEFAULT_SCHEDULE)
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=50051)
    ap.add_argument("--rerun", action="store_true", help="re-run batches already recorded as complete")
    ap.add_argument("--rpc-timeout", type=float, default=120.0)
    args = ap.parse_args(argv)

    design = spec_r2.load_design(args.design)
    rows = spec_r2.load_schedule(args.schedule)
    spec_r2.check_no_seed_overlap(rows, spec.load_schedule())
    batches = spec.by_batch(rows)
    checkpoint_dir = os.path.abspath(os.path.join(spec.REPO_ROOT, design["checkpoint"]))
    ckpt_sha = spec.sha256_tree(os.path.join(checkpoint_dir, "policies"))
    spec_r2.check_mean_source(design, ckpt_sha)

    todo = [b for b, brows in batches.items() if brows[0].stage == args.stage]
    wanted = run_eval.parse_batches(args.batches)
    if wanted is not None:
        outside = wanted - set(todo)
        if outside:
            ap.error(f"batches {sorted(outside)} are not in stage {args.stage}")
        todo = [b for b in todo if b in wanted]

    fixed = dict(design["candidate_vectors"])
    selected = None
    sel_path = os.path.join(args.out, "selected.json")
    if args.stage == "test":
        if not os.path.exists(sel_path):
            ap.error(f"{sel_path} not found — finish the dev stage and run select_fixed.py first")
        selected = spec_r2.load_selected(sel_path, design)
        fixed = {"tuned": selected["tuned_vectors"]}
    elif os.path.exists(sel_path):
        ap.error(f"{sel_path} exists: the candidate is already fixed, the dev stage is closed")

    policy_fn = run_eval.load_policy_fn(checkpoint_dir)
    write_manifest(args.out, args, design, args.schedule, checkpoint_dir, ckpt_sha, selected)

    train_dir = os.path.join(spec.REPO_ROOT, "DE_Training", "training")
    if train_dir not in sys.path:
        sys.path.insert(0, train_dir)
    from env_wrapper import DEEntityCentricEnv

    done = set() if args.rerun else run_eval.completed_batches(args.out)
    reference = run_eval.load_initials(args.out)
    writer = run_eval.RunWriter(args.out)
    env = DEEntityCentricEnv(
        host=args.host, port=args.port, num_envs=spec.ENVS_PER_BATCH,
        agents_per_env=spec.AGENTS_PER_TEAM, strict_eval=True, rpc_timeout=args.rpc_timeout,
        post_reset_delay=float(os.environ.get("POST_RESET_DELAY", "4.0")),
    )
    void_blocks = set()
    t0 = time.time()
    try:
        if env.num_envs != spec.ENVS_PER_BATCH:
            raise run_eval.ProtocolError(f"UE exposes {env.num_envs} environments, the schedule needs "
                                         f"{spec.ENVS_PER_BATCH}")
        for b in todo:
            brows = batches[b]
            if b in done:
                print(f"[batch {b}] already complete — skipping")
                continue
            print(f"[batch {b}] stage={brows[0].stage} block={brows[0].block} arm={brows[0].arm} "
                  f"phase={brows[0].role_phase}")
            eps = run_eval.run_batch(env, brows, policy_fn, None, None, writer, reference, fixed=fixed)
            bad = [e for e in eps if not e["valid"]]
            print(f"[batch {b}] done in {time.time() - t0:.0f}s total — blue margin mean "
                  f"{np.mean([e['blue_margin'] for e in eps]):+.1f}, invalid {len(bad)}")
            if bad:
                void_blocks.add(brows[0].block)
                for e in bad:
                    print(f"    env{e['ue_env_id']} {e['pair_id']}: {e['invalid_reason']}")
    finally:
        writer.close()
        env.close()

    if void_blocks:
        print(f"\nBlocks with invalid matches (re-run every batch of the block): {sorted(void_blocks)}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
