"""
Block-difference figure for a fixed-vs-dynamic run.

Reads analysis.json written by analyze.py and draws the block means of each
contrast (the resampling unit of the bootstrap) as a static SVG. It computes
nothing that analyze.py did not: per-composition and overall rows are the
equal-weight means of the block means, and the interval is the stored one.

    python plot_blocks.py --run runs/r1        # writes runs/r1/block_differences.svg
"""
import argparse
import json
import os
import sys

INK, INK2, GRID, SURFACE, SERIES = "#191919", "#666666", "#e4e4e4", "#ffffff", "#257de0"
FONT = "font-family=\"Segoe UI, Helvetica, Arial, sans-serif\""

ROW, GROUP_GAP, TOP, LEFT, PANEL_W, PANEL_GAP = 22, 30, 96, 150, 330, 96


def nice_ticks(lo, hi, step):
    first = int(lo // step) * step
    return [t for t in range(first, int(hi) + step, step) if lo <= t <= hi]


def text(x, y, s, size=12, fill=INK, anchor="start", weight="400"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}" {FONT}>{s}</text>')


def build(result: dict, run_name: str) -> str:
    contrasts = result["contrasts"]
    panels = [
        ("D-M (primary)", "D − M  (dynamic minus mean vector)", (-150, 300), 50),
        ("D-H (secondary)", "D − H  (dynamic minus manual vector)", (0, 800), 100),
    ]
    blocks0 = contrasts[panels[0][0]]["blocks"]
    comps = sorted({b["role_phase"] for b in blocks0})

    # Row layout shared by both panels: one row per block, then a composition mean row.
    rows, y = [], TOP
    for c in comps:
        rows.append(("header", c, y)); y += ROW
        for b in sorted((b for b in blocks0 if b["role_phase"] == c), key=lambda b: b["block"]):
            rows.append(("block", b["block"], y)); y += ROW
        rows.append(("comp_mean", c, y)); y += ROW + GROUP_GAP - ROW + 8
    overall_y = y + 6
    axis_y = overall_y + ROW + 4
    height = axis_y + 64
    width = LEFT + 2 * PANEL_W + PANEL_GAP + 104

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" '
           f'aria-label="Block means of the D-M and D-H Blue score margin differences">',
           f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>',
           text(20, 30, "Blue score margin difference by block", 17, weight="600"),
           text(20, 50, f"Test stage of {run_name}: 18 blocks, each the mean of 8 paired matches. "
                        "Positive = the dynamic arm scored the larger margin.", 12, INK2)]

    # Row labels
    for kind, key, ry in rows:
        if kind == "header":
            out.append(text(20, ry + 4, f"Role composition {key}", 12, INK, weight="600"))
        elif kind == "block":
            out.append(text(LEFT - 14, ry + 4, f"Block {key}", 12, INK2, "end"))
        else:
            out.append(text(LEFT - 14, ry + 4, "composition mean", 12, INK, "end"))
    out.append(text(LEFT - 14, overall_y + 4, "Overall, 95% interval", 12, INK, "end", "600"))

    for p, (name, title, (lo, hi), step) in enumerate(panels):
        x0 = LEFT + p * (PANEL_W + PANEL_GAP)
        sx = lambda v: x0 + (v - lo) / (hi - lo) * PANEL_W
        c = contrasts[name]
        by_block = {b["block"]: b for b in c["blocks"]}
        out.append(text(x0, TOP - 22, title, 13, INK, weight="600"))
        for t in nice_ticks(lo, hi, step):
            out.append(f'<line x1="{sx(t):.1f}" y1="{TOP - 10}" x2="{sx(t):.1f}" y2="{axis_y}" stroke="{GRID}" stroke-width="1"/>')
            out.append(text(sx(t), axis_y + 16, f"{t:+d}" if t else "0", 11, INK2, "middle"))
        out.append(f'<line x1="{sx(0):.1f}" y1="{TOP - 10}" x2="{sx(0):.1f}" y2="{axis_y}" stroke="{INK2}" stroke-width="1"/>')
        out.append(text(x0 + PANEL_W / 2, axis_y + 36, "points of Blue score margin", 11, INK2, "middle"))

        def value_label(v, ry, weight="400"):
            out.append(text(x0 + PANEL_W + 8, ry + 4, f"{v:+.1f}", 11, INK, "start", weight))

        for kind, key, ry in rows:
            if kind == "block":
                v = by_block[key]["mean"]
                out.append(f'<line x1="{sx(0):.1f}" y1="{ry}" x2="{sx(v):.1f}" y2="{ry}" stroke="{SERIES}" stroke-width="2"/>')
                out.append(f'<circle cx="{sx(v):.1f}" cy="{ry}" r="5" fill="{SERIES}" stroke="{SURFACE}" stroke-width="2"/>')
                value_label(v, ry)
            elif kind == "comp_mean":
                vals = [b["mean"] for b in c["blocks"] if b["role_phase"] == key]
                v = sum(vals) / len(vals)
                d = 6
                out.append(f'<path d="M{sx(v):.1f},{ry - d} L{sx(v) + d:.1f},{ry} L{sx(v):.1f},{ry + d} L{sx(v) - d:.1f},{ry} Z" '
                           f'fill="{SURFACE}" stroke="{INK}" stroke-width="2"/>')
                value_label(v, ry, "600")
        b = c["bootstrap"]
        est, (ci_lo, ci_hi) = b["estimate"], b["ci95"]
        out.append(f'<line x1="{sx(ci_lo):.1f}" y1="{overall_y}" x2="{sx(ci_hi):.1f}" y2="{overall_y}" stroke="{INK}" stroke-width="2"/>')
        for v in (ci_lo, ci_hi):
            out.append(f'<line x1="{sx(v):.1f}" y1="{overall_y - 5}" x2="{sx(v):.1f}" y2="{overall_y + 5}" stroke="{INK}" stroke-width="2"/>')
        d = 6
        out.append(f'<path d="M{sx(est):.1f},{overall_y - d} L{sx(est) + d:.1f},{overall_y} L{sx(est):.1f},{overall_y + d} L{sx(est) - d:.1f},{overall_y} Z" '
                   f'fill="{INK}" stroke="{SURFACE}" stroke-width="1"/>')
        out.append(text(x0 + PANEL_W + 8, overall_y - 2, f"{est:+.1f}", 11, INK, "start", "600"))
        out.append(text(x0 + PANEL_W + 8, overall_y + 11, f"[{ci_lo:+.1f}, {ci_hi:+.1f}]", 10, INK2))

    out.append(text(20, height - 10,
                    "Circle: block mean. Open diamond: mean of the 6 blocks of a composition. Filled diamond and bar: estimate and "
                    f"block-bootstrap 95% interval ({contrasts[panels[0][0]]['bootstrap']['n_boot']:,} replicates). "
                    "The two panels use different scales.", 10.5, INK2))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", required=True)
    args = ap.parse_args(argv)
    with open(os.path.join(args.run, "analysis.json"), encoding="utf-8") as f:
        result = json.load(f)["test"]
    path = os.path.join(args.run, "block_differences.svg")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(build(result, os.path.basename(os.path.normpath(args.run))))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
