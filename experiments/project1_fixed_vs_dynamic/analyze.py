"""
Analysis of a fixed-vs-dynamic run (section 5 of docs/improvement/README.md).

Primary:   D - M   blue score margin, paired by pair_id
Secondary: D - H

Per pair the difference is computed first, then the 8 differences of a block
are averaged. Blocks are the resampling unit: within each role composition the
6 blocks are resampled with replacement, the three composition means get equal
weight, and the 2.5/97.5 percentiles of 10,000 replicates form the interval.
Team steps and frames are never used as a sample size.

  python analyze.py --run runs/r1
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

CONTRASTS = (("dynamic", "mean", "D-M (primary)"), ("dynamic", "manual", "D-H (secondary)"))


def load_episodes(path: str, stage: str) -> dict:
    """(pair_id, arm) → last recorded episode of that stage. A later re-run replaces an earlier one."""
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for rec in csv.DictReader(f):
            if rec["stage"] == stage:
                out[(rec["pair_id"], rec["arm"])] = rec
    return out


def block_differences(episodes: dict, rows, stage: str, arm_a: str, arm_b: str):
    """
    Returns (blocks, problems). blocks: list of {block, role_phase, diffs: [per-pair a-b]}.
    A block is used only if all of its pairs have a valid match in both arms.
    """
    pairs = defaultdict(set)
    meta = {}
    for r in rows:
        if r.stage == stage:
            pairs[r.block].add(r.pair_id)
            meta[r.block] = r.role_phase
    blocks, problems = [], []
    for blk in sorted(pairs):
        diffs, bad = [], []
        for pid in sorted(pairs[blk]):
            a, b = episodes.get((pid, arm_a)), episodes.get((pid, arm_b))
            if a is None or b is None:
                bad.append(f"{pid}: missing")
            elif a["valid"] != "1" or b["valid"] != "1":
                bad.append(f"{pid}: invalid ({a['invalid_reason'] or b['invalid_reason']})")
            else:
                diffs.append(float(a["blue_margin"]) - float(b["blue_margin"]))
        if bad:
            problems.append({"block": blk, "issues": bad})
        else:
            blocks.append({"block": blk, "role_phase": meta[blk], "diffs": diffs,
                           "mean": float(np.mean(diffs))})
    return blocks, problems


def stratified_bootstrap(blocks, n_boot: int = 10000, seed: int = 20261219):
    """Point estimate and 95% percentile interval, resampling blocks within role composition."""
    strata = defaultdict(list)
    for b in blocks:
        strata[b["role_phase"]].append(b["mean"])
    if not strata:
        return None
    arrays = [np.asarray(v, dtype=np.float64) for _k, v in sorted(strata.items())]
    point = float(np.mean([a.mean() for a in arrays]))
    rng = np.random.default_rng(seed)
    reps = np.zeros(n_boot)
    for a in arrays:
        idx = rng.integers(0, len(a), size=(n_boot, len(a)))
        reps += a[idx].mean(axis=1)
    reps /= len(arrays)
    lo, hi = np.percentile(reps, [2.5, 97.5])
    return {"estimate": point, "ci95": [float(lo), float(hi)],
            "blocks_per_composition": {int(k): len(v) for k, v in sorted(strata.items())},
            "n_blocks": len(blocks), "n_boot": n_boot}


def arm_summary(episodes: dict):
    by_arm = defaultdict(list)
    for (_pid, arm), rec in episodes.items():
        if rec["valid"] == "1":
            by_arm[arm].append(rec)
    out = {}
    for arm, recs in sorted(by_arm.items()):
        margins = np.asarray([float(r["blue_margin"]) for r in recs])
        hold = np.asarray([float(r["hold1"]) - float(r["hold0"]) for r in recs])
        out[arm] = {
            "matches": len(recs),
            "blue_margin_mean": float(margins.mean()),
            "blue_margin_sd": float(margins.std(ddof=1)) if len(recs) > 1 else 0.0,
            "win": int(sum(r["winner"] == "1" for r in recs)),
            "loss": int(sum(r["winner"] == "0" for r in recs)),
            "draw": int(sum(r["winner"] == "-1" for r in recs)),
            # Hold points are 1 pt/s per owned point, so this is the ownership-time difference.
            "hold_score_diff_mean": float(hold.mean()),
        }
    return out


def repeatability(episodes: dict):
    """Pilot: the same H vectors run twice on the same initial conditions."""
    diffs, agree, n = [], 0, 0
    for (pid, arm), rec in episodes.items():
        if arm != "manual":
            continue
        rep = episodes.get((pid, "manual_repeat"))
        if rep is None or rec["valid"] != "1" or rep["valid"] != "1":
            continue
        n += 1
        diffs.append(abs(float(rec["blue_margin"]) - float(rep["blue_margin"])))
        agree += int(rec["winner"] == rep["winner"])
    if not n:
        return None
    return {"pairs": n, "mean_abs_margin_diff": float(np.mean(diffs)),
            "max_abs_margin_diff": float(np.max(diffs)), "winner_agreement": agree / n}


def analyze(run_dir: str, schedule_path: str = spec.DEFAULT_SCHEDULE, n_boot: int = 10000) -> dict:
    rows = spec.load_schedule(schedule_path)
    path = os.path.join(run_dir, "episodes.csv")
    result = {"run": os.path.abspath(run_dir)}

    pilot = load_episodes(path, "pilot")
    if pilot:
        result["pilot"] = {"arms": arm_summary(pilot), "h_repeat": repeatability(pilot)}

    test = load_episodes(path, "test")
    result["test"] = {"arms": arm_summary(test), "contrasts": {}}
    for a, b, label in CONTRASTS:
        blocks, problems = block_differences(test, rows, "test", a, b)
        result["test"]["contrasts"][label] = {
            "bootstrap": stratified_bootstrap(blocks, n_boot),
            "blocks": [{k: v for k, v in blk.items() if k != "diffs"} for blk in blocks],
            "excluded_blocks": problems,
        }
    return result


def to_markdown(result: dict) -> str:
    lines = ["# Fixed vs dynamic EQS weights — results", ""]
    rep = (result.get("pilot") or {}).get("h_repeat")
    if rep:
        lines += [f"H repeated on identical initial conditions ({rep['pairs']} pairs): mean |margin difference| "
                  f"{rep['mean_abs_margin_diff']:.1f}, winner agreement {rep['winner_agreement']:.0%}.", ""]
    lines += ["| Arm | Matches | Blue margin (mean ± sd) | W / L / D | Hold-score diff |", "|---|---:|---:|---:|---:|"]
    for arm, s in result["test"]["arms"].items():
        lines.append(f"| {arm} | {s['matches']} | {s['blue_margin_mean']:+.1f} ± {s['blue_margin_sd']:.1f} | "
                     f"{s['win']} / {s['loss']} / {s['draw']} | {s['hold_score_diff_mean']:+.1f} |")
    lines += ["", "| Contrast | Estimate | 95% interval | Blocks used | Blocks excluded |", "|---|---:|---:|---:|---:|"]
    for label, c in result["test"]["contrasts"].items():
        b = c["bootstrap"]
        if b is None:
            lines.append(f"| {label} | — | — | 0 | {len(c['excluded_blocks'])} |")
        else:
            lines.append(f"| {label} | {b['estimate']:+.1f} | [{b['ci95'][0]:+.1f}, {b['ci95'][1]:+.1f}] | "
                         f"{b['n_blocks']} | {len(c['excluded_blocks'])} |")
    lines += ["", "Block means (the resampling unit):", ""]
    for label, c in result["test"]["contrasts"].items():
        lines.append(f"- {label}: " + ", ".join(
            f"B{blk['block']}(p{blk['role_phase']}) {blk['mean']:+.1f}" for blk in c["blocks"]))
    return "\n".join(lines) + "\n"


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):      # redirected output is cp949 on Korean Windows
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    ap.add_argument("--schedule", default=spec.DEFAULT_SCHEDULE)
    ap.add_argument("--n-boot", type=int, default=10000)
    args = ap.parse_args(argv)

    result = analyze(args.run, args.schedule, args.n_boot)
    with open(os.path.join(args.run, "analysis.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    md = to_markdown(result)
    with open(os.path.join(args.run, "analysis.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
