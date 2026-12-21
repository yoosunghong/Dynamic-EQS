"""Render the top-down plan from the same geometry as the level."""
from pathlib import Path
from layout import LENGTH, WIDTH, POINTS, SPAWN_X, SPAWN_EXTENT, SCATTER, cover

out = [
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 860" width="1120" height="860">',
    '<title>Crosscourt • 5v5 arena layout</title>',
    '<defs><pattern id="grid" width="80" height="80" patternUnits="userSpaceOnUse">'
    '<path d="M0 80V0H80" fill="none" stroke="#405360" stroke-width="1.5"/></pattern></defs>',
    '<rect width="1120" height="860" fill="#101b24"/>',
    '<g font-family="Segoe UI,Arial,sans-serif" fill="#eef5fa">',
    '<text x="80" y="60" font-size="34" font-weight="700">Crosscourt</text>',
    '<text x="1040" y="58" text-anchor="end" fill="#a9becd" font-size="18">'
    '5 vs 5   /   120 × 80 m</text>',
    '<g transform="translate(560 418)" text-anchor="middle" font-size="20" font-weight="700">',
]


def rect(x, y, w, h, color, stroke="none"):
    out.append(f'<rect x="{(x-w/2)*.08:g}" y="{(y-h/2)*.08:g}" width="{w*.08:g}" '
               f'height="{h*.08:g}" fill="{color}" stroke="{stroke}" stroke-width="2"/>')


rect(0, 0, LENGTH, WIDTH, "#223544", "#718999")
rect(0, 0, LENGTH, WIDTH, "url(#grid)")
for s, color, team in [(-1, "#ff7868", "RED"), (1, "#54b7ff", "BLUE")]:
    x = s * SPAWN_X
    rect(x, 0, *[2 * (d + SCATTER) for d in SPAWN_EXTENT], "#132431", color)
    out.append(f'<text x="{x*.08:g}" y="7" fill="{color}">{team}</text>')
    rect(s * (LENGTH / 2 - 30), 0, 60, WIDTH, color)
for x, y, dx, dy, _ in cover():
    rect(x, y + 45, dx, dy, "#13222c")
    rect(x, y, dx, dy, "#a5beca", "#d5e5ed")
for letter, (x, y) in POINTS.items():
    out.append(f'<circle cx="{x*.08:g}" cy="{y*.08:g}" r="40" fill="#433b2b" '
               'stroke="#ffcb63" stroke-width="3"/>')
    out.append(f'<text x="{x*.08:g}" y="{y*.08+8:g}" font-size="25" fill="#ffdc88">{letter}</text>')
out += [
    '</g><g font-size="17" fill="#c1d3df">',
    '<circle cx="91" cy="797" r="10" fill="#433b2b" stroke="#ffcb63" stroke-width="2"/>',
    '<text x="116" y="803">Capture zone · 5 m radius</text>',
    '<rect x="366" y="787" width="22" height="20" fill="#a5beca"/>',
    '<text x="402" y="803">Cover</text>',
    '<rect x="521" y="787" width="22" height="20" fill="none" stroke="#54b7ff" stroke-width="2"/>',
    '<text x="558" y="803">Spawn / respawn area</text>',
    '<path d="M900 790v12h80v-12" stroke="#c1d3df" stroke-width="2" fill="none"/>',
    '<text x="992" y="803">10 m</text></g></g></svg>',
]
Path(__file__).with_name("crosscourt.svg").write_text("\n".join(out) + "\n", encoding="utf-8")
