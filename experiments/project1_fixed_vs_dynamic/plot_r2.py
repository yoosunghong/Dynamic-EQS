"""
Figures for the r2 run, drawn from files the run already wrote. Nothing here
is a new analysis: the block figure repeats analysis.json, and the example
match is picked by a rule that does not look at which arm it favours.

    python plot_r2.py --run runs/r2
        writes block_differences.svg      (needs analysis.json)
               example_weights.svg        (needs episodes.csv, decisions.csv, selected.json)
               examples.json              (which pairs were picked and why)

Example rule. For each of the 144 test pairs take d = Blue margin under
`dynamic` minus Blue margin under `tuned`. "median" is the pair whose d is
closest to the median of d; "worst" is the pair with the smallest d (the
dynamic arm's largest loss to the fixed vector). Ties go to the smaller
pair_id. The weight figure shows the median pair's dynamic match.
"""
import argparse
import csv
import json
import os
import statistics
import sys

import spec
from plot_blocks import FONT, GRID, INK, INK2, SERIES, SURFACE, nice_ticks, text

CONTRAST = "D-tuned (primary)"


def block_figure(result: dict, run_name: str, selected: str) -> str:
    c = result["contrasts"][CONTRAST]
    lo, hi, step = -200, 200, 50
    row, top, left, panel_w = 22, 96, 150, 420
    comps = sorted({b["role_phase"] for b in c["blocks"]})
    rows, y = [], top
    for comp in comps:
        rows.append(("header", comp, y)); y += row
        for b in sorted((b for b in c["blocks"] if b["role_phase"] == comp), key=lambda b: b["block"]):
            rows.append(("block", b, y)); y += row
        rows.append(("comp_mean", comp, y)); y += row + 16
    overall_y = y + 6
    axis_y = overall_y + row + 4
    height, width = axis_y + 64, left + panel_w + 130
    sx = lambda v: left + (v - lo) / (hi - lo) * panel_w
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" '
           f'aria-label="Block means of the dynamic minus selected fixed Blue score margin difference">',
           f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>',
           text(20, 30, "Blue score margin difference by block", 17, weight="600"),
           text(20, 50, f"Test stage of {run_name}: 18 blocks, each the mean of 8 paired matches.", 12, INK2),
           text(left, top - 22, f"D − fixed  (dynamic minus the selected fixed vector, {selected})", 13, INK, weight="600")]
    for t in nice_ticks(lo, hi, step):
        out.append(f'<line x1="{sx(t):.1f}" y1="{top - 10}" x2="{sx(t):.1f}" y2="{axis_y}" stroke="{GRID}" stroke-width="1"/>')
        out.append(text(sx(t), axis_y + 16, f"{t:+d}" if t else "0", 11, INK2, "middle"))
    out.append(f'<line x1="{sx(0):.1f}" y1="{top - 10}" x2="{sx(0):.1f}" y2="{axis_y}" stroke="{INK2}" stroke-width="1"/>')
    out.append(text(left + panel_w / 2, axis_y + 36, "points of Blue score margin (positive = dynamic ahead)", 11, INK2, "middle"))
    d = 6
    for kind, key, ry in rows:
        if kind == "header":
            out.append(text(20, ry + 4, f"Role composition {key}", 12, INK, weight="600"))
        elif kind == "block":
            v = key["mean"]
            out.append(text(left - 14, ry + 4, f"Block {key['block']}", 12, INK2, "end"))
            out.append(f'<line x1="{sx(0):.1f}" y1="{ry}" x2="{sx(v):.1f}" y2="{ry}" stroke="{SERIES}" stroke-width="2"/>')
            out.append(f'<circle cx="{sx(v):.1f}" cy="{ry}" r="5" fill="{SERIES}" stroke="{SURFACE}" stroke-width="2"/>')
            out.append(text(left + panel_w + 8, ry + 4, f"{v:+.1f}", 11, INK))
        else:
            vals = [b["mean"] for b in c["blocks"] if b["role_phase"] == key]
            v = sum(vals) / len(vals)
            out.append(text(left - 14, ry + 4, "composition mean", 12, INK, "end"))
            out.append(f'<path d="M{sx(v):.1f},{ry - d} L{sx(v) + d:.1f},{ry} L{sx(v):.1f},{ry + d} L{sx(v) - d:.1f},{ry} Z" '
                       f'fill="{SURFACE}" stroke="{INK}" stroke-width="2"/>')
            out.append(text(left + panel_w + 8, ry + 4, f"{v:+.1f}", 11, INK, "start", "600"))
    b = c["bootstrap"]
    est, (ci_lo, ci_hi) = b["estimate"], b["ci95"]
    out.append(text(left - 14, overall_y + 4, "Overall, 95% interval", 12, INK, "end", "600"))
    out.append(f'<line x1="{sx(ci_lo):.1f}" y1="{overall_y}" x2="{sx(ci_hi):.1f}" y2="{overall_y}" stroke="{INK}" stroke-width="2"/>')
    for v in (ci_lo, ci_hi):
        out.append(f'<line x1="{sx(v):.1f}" y1="{overall_y - 5}" x2="{sx(v):.1f}" y2="{overall_y + 5}" stroke="{INK}" stroke-width="2"/>')
    out.append(f'<path d="M{sx(est):.1f},{overall_y - d} L{sx(est) + d:.1f},{overall_y} L{sx(est):.1f},{overall_y + d} L{sx(est) - d:.1f},{overall_y} Z" '
               f'fill="{INK}" stroke="{SURFACE}" stroke-width="1"/>')
    out.append(text(left + panel_w + 8, overall_y - 2, f"{est:+.1f}", 11, INK, "start", "600"))
    out.append(text(left + panel_w + 8, overall_y + 11, f"[{ci_lo:+.1f}, {ci_hi:+.1f}]", 10, INK2))
    out.append(text(20, height - 10, "Circle: block mean. Open diamond: composition mean. Filled diamond and bar: "
                                     f"estimate and block-bootstrap 95% interval ({b['n_boot']:,} replicates).", 10.5, INK2))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def pick_examples(run: str) -> dict:
    by_pair = {}
    with open(os.path.join(run, "episodes.csv"), encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["stage"] == "test":
                by_pair.setdefault(r["pair_id"], {})[r["arm"]] = float(r["blue_margin"])
    diffs = {p: v["dynamic"] - v["tuned"] for p, v in by_pair.items()}
    med = statistics.median(diffs.values())
    median_pair = min(sorted(diffs), key=lambda p: abs(diffs[p] - med))
    worst_pair = min(sorted(diffs), key=lambda p: diffs[p])
    info = lambda p: {"pair_id": p, "difference": diffs[p], **{f"blue_margin_{a}": m for a, m in by_pair[p].items()}}
    return {"rule": "median: pair whose (dynamic - tuned) Blue margin difference is closest to the median over the "
                    "144 test pairs; worst: smallest difference; ties to the smaller pair_id",
            "n_pairs": len(diffs), "median_difference": med, "median": info(median_pair), "worst": info(worst_pair)}


def weight_figure(run: str, pair_id: str, fixed: dict, note: str) -> str:
    series = {}                                   # role -> (slot, [(step, [7 sent])])
    with open(os.path.join(run, "decisions.csv"), encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["pair_id"] != pair_id or r["arm"] != "dynamic" or r["stage"] != "test":
                continue
            slot = int(r["slot"])
            cur = series.get(r["role"])
            if cur is None or slot < cur[0]:
                cur = series[r["role"]] = (slot, [])
            if slot == cur[0] and r["alive"] == "1":
                cur[1].append((int(r["step"]), [float(r[f"sent{i}"]) for i in range(7)]))
    roles = [r for r in spec.ROLES if r in series]
    max_step = max(s for r in roles for s, _ in series[r][1])
    cw, ch, gx, gy, left, top = 150, 78, 14, 30, 96, 104
    width, height = left + 7 * (cw + gx) + 10, top + len(roles) * (ch + gy) + 40
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" '
           f'aria-label="EQS weights sent during one dynamic match, against the fixed vector">',
           f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>',
           text(20, 30, f"EQS weights during one dynamic match (pair {pair_id})", 17, weight="600"),
           text(20, 50, note, 12, INK2),
           text(20, 68, "Blue line: weight the dynamic arm sent at each step. Dark line: the fixed vector the other arm "
                        "sent all match. Each cell spans −1 to +1.", 12, INK2)]
    for j, name in enumerate(spec.WEIGHT_ORDER):
        out.append(text(left + j * (cw + gx) + cw / 2, top - 10, name, 10.5, INK, "middle", "600"))
    for i, role in enumerate(roles):
        slot, pts = series[role]
        y0 = top + i * (ch + gy)
        out.append(text(20, y0 + ch / 2 - 2, role, 12, INK, weight="600"))
        out.append(text(20, y0 + ch / 2 + 13, f"slot {slot}", 10.5, INK2))
        for j in range(7):
            x0 = left + j * (cw + gx)
            sx = lambda s: x0 + s / max_step * cw
            sy = lambda v: y0 + (1 - max(-1.0, min(1.0, v))) / 2 * ch
            out.append(f'<rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" fill="none" stroke="{GRID}"/>')
            out.append(f'<line x1="{x0}" y1="{sy(0):.1f}" x2="{x0 + cw}" y2="{sy(0):.1f}" stroke="{GRID}"/>')
            path = " ".join(f"{'M' if k == 0 else 'L'}{sx(s):.1f},{sy(w[j]):.1f}" for k, (s, w) in enumerate(pts))
            out.append(f'<path d="{path}" fill="none" stroke="{SERIES}" stroke-width="1.2"/>')
            fv = fixed[role][j]
            out.append(f'<line x1="{x0}" y1="{sy(fv):.1f}" x2="{x0 + cw}" y2="{sy(fv):.1f}" stroke="{INK}" stroke-width="1.5"/>')
            if j == 0:
                for v in (1, 0, -1):
                    out.append(text(x0 - 5, sy(v) + 4, f"{v:+d}" if v else "0", 10, INK2, "end"))
        out.append(text(left, y0 + ch + 13, f"steps 1–{pts[-1][0]} (agent alive)", 10, INK2))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    args = ap.parse_args(argv)
    name = os.path.basename(os.path.normpath(args.run))
    with open(os.path.join(args.run, "selected.json"), encoding="utf-8") as f:
        selected = json.load(f)
    with open(os.path.join(args.run, "analysis.json"), encoding="utf-8") as f:
        result = json.load(f)["test"]

    def write(fname, content):
        path = os.path.join(args.run, fname)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        print(f"wrote {path}")

    write("block_differences.svg", block_figure(result, name, selected["selected"]))
    ex = pick_examples(args.run)
    write("examples.json", json.dumps(ex, indent=2) + "\n")
    if os.path.exists(os.path.join(args.run, "decisions.csv")):
        m = ex["median"]
        note = (f"Median pair of the test stage: dynamic {m['blue_margin_dynamic']:+.0f}, fixed {m['blue_margin_tuned']:+.0f}, "
                f"difference {m['difference']:+.0f} (median over 144 pairs {ex['median_difference']:+.1f}).")
        write("example_weights.svg", weight_figure(args.run, m["pair_id"], selected["vectors"], note))
    else:
        print("decisions.csv not present (it is not in git): example_weights.svg skipped")


if __name__ == "__main__":
    main()
