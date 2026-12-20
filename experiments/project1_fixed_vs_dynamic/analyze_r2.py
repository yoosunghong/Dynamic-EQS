"""
Analysis of an r2 run. Primary: D - tuned, Blue score margin, paired by pair_id.

Uses r1's procedure unchanged (analyze.block_differences and
analyze.stratified_bootstrap): pair difference, block mean of 8, blocks
resampled within role composition, 10,000 replicates, seed 20261219.
The dev-stage table is what the selection saw; it is not a result.

  python analyze_r2.py --run runs/r2
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import analyze  # noqa: E402
import spec_r2  # noqa: E402

LABEL = "D-tuned (primary)"


def run(run_dir: str, design_path=spec_r2.DEFAULT_DESIGN, schedule_path=spec_r2.DEFAULT_SCHEDULE,
        n_boot: int = 10000) -> dict:
    design = spec_r2.load_design(design_path)
    rows = spec_r2.load_schedule(schedule_path)
    sel = spec_r2.load_selected(os.path.join(run_dir, "selected.json"), design)
    test = analyze.load_episodes(os.path.join(run_dir, "episodes.csv"), "test")
    blocks, problems = analyze.block_differences(test, rows, "test", "dynamic", "tuned")
    return {
        "run": os.path.abspath(run_dir),
        "dev": {"selected": sel["selected"], "t": sel["t"], "vectors": sel["vectors"],
                "rule": sel["rule"], "candidates": sel["candidates"]},
        "test": {"arms": analyze.arm_summary(test), "contrasts": {LABEL: {
            "bootstrap": analyze.stratified_bootstrap(blocks, n_boot),
            "blocks": [{k: v for k, v in b.items() if k != "diffs"} for b in blocks],
            "excluded_blocks": problems,
        }}},
    }


def to_markdown(result: dict) -> str:
    dev = result["dev"]
    lines = ["# Dynamic weights vs the best fixed candidate (r2) — results", "",
             f"Dev stage (selection only, not a result). Rule: {dev['rule']}.", "",
             "| Candidate | t (weight on M) | Matches | Blue margin (mean ± sd) | W / L / D |", "|---|---:|---:|---:|---:|"]
    for c, s in dev["candidates"].items():
        name = f"**{c}** (selected)" if c == dev["selected"] else c
        lines.append(f"| {name} | {s['t']:.2f} | {s['matches']} | {s['blue_margin_mean']:+.1f} ± "
                     f"{s['blue_margin_sd']:.1f} | {s['win']} / {s['loss']} / {s['draw']} |")
    lines += ["", "Test stage.", "",
              "| Arm | Matches | Blue margin (mean ± sd) | W / L / D | Hold-score diff |", "|---|---:|---:|---:|---:|"]
    for arm, s in result["test"]["arms"].items():
        lines.append(f"| {arm} | {s['matches']} | {s['blue_margin_mean']:+.1f} ± {s['blue_margin_sd']:.1f} | "
                     f"{s['win']} / {s['loss']} / {s['draw']} | {s['hold_score_diff_mean']:+.1f} |")
    c = result["test"]["contrasts"][LABEL]
    b = c["bootstrap"]
    lines += ["", "| Contrast | Estimate | 95% interval | Blocks used | Blocks excluded |", "|---|---:|---:|---:|---:|"]
    if b is None:
        lines.append(f"| {LABEL} | — | — | 0 | {len(c['excluded_blocks'])} |")
    else:
        lines.append(f"| {LABEL} | {b['estimate']:+.1f} | [{b['ci95'][0]:+.1f}, {b['ci95'][1]:+.1f}] | "
                     f"{b['n_blocks']} | {len(c['excluded_blocks'])} |")
    lines += ["", "Block means (the resampling unit): " + ", ".join(
        f"B{blk['block']}(p{blk['role_phase']}) {blk['mean']:+.1f}" for blk in c["blocks"])]
    return "\n".join(lines) + "\n"


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    ap.add_argument("--n-boot", type=int, default=10000)
    args = ap.parse_args(argv)
    result = run(args.run, n_boot=args.n_boot)
    with open(os.path.join(args.run, "analysis.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    md = to_markdown(result)
    with open(os.path.join(args.run, "analysis.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
