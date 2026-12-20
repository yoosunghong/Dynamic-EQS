"""
Fixes the r2 "tuned" candidate from the dev stage and writes <run>/selected.json.

The rule is in design_r2.json and spec_r2.select: highest mean Blue margin over
the candidate's 48 dev matches, all 240 valid, ties to the larger t. Once a
test match has been recorded the selection cannot be rewritten.

  python select_fixed.py --run runs/r2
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


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    ap.add_argument("--design", default=spec_r2.DEFAULT_DESIGN)
    ap.add_argument("--schedule", default=spec_r2.DEFAULT_SCHEDULE)
    args = ap.parse_args(argv)

    design = spec_r2.load_design(args.design)
    rows = spec_r2.load_schedule(args.schedule)
    episodes_path = os.path.join(args.run, "episodes.csv")
    out_path = os.path.join(args.run, "selected.json")
    if analyze.load_episodes(episodes_path, "test"):
        raise spec_r2.SpecError("test matches are already recorded; the selection is closed")

    sel = spec_r2.select(design, rows, analyze.load_episodes(episodes_path, "dev"))
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(sel, f, indent=2)
    for c, s in sel["candidates"].items():
        mark = "  <- selected" if c == sel["selected"] else ""
        print(f"{c} (t={s['t']:.2f}): {s['blue_margin_mean']:+7.1f} ± {s['blue_margin_sd']:.1f}  "
              f"W/L/D {s['win']}/{s['loss']}/{s['draw']}{mark}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
