"""Summarise Saved/EQSAxisProbe.csv (UE run with -EQSAxisProbe). Usage: python axis_probe_summary.py eqs_axis_probe.csv"""
import csv, collections, sys
rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
times = sorted({float(r["time"]) for r in rows})
print("rows", len(rows), "agents", len({r["agent"] for r in rows}), "times", times)
for t in times:
    rs_t = [r for r in rows if float(r["time"]) == t]
    base = [r for r in rs_t if r["axis"] == "-1"]
    print(f"t={t}: agents probed {len(base)}, baseline ok {sum(r['ok']=='1' for r in base)}, items {min(int(r['items']) for r in base)}-{max(int(r['items']) for r in base)}")
print("%-24s %5s | per time: agents with changed scores / best item moved / max delta" % ("axis", "value"))
agg = collections.defaultdict(list)
for r in rows:
    if r["axis"] != "-1": agg[(int(r["axis"]), r["axis_name"], r["value"], float(r["time"]))].append(r)
keys = sorted({k[:3] for k in agg})
for a, n, v in keys:
    cells = []
    for t in times:
        rs = agg.get((a, n, v, t), [])
        cells.append("%d/%d %d/%d %.3f" % (sum(int(r["changed_items"]) > 0 for r in rs), len(rs),
                     sum(float(r["best_moved_uu"]) > 1 for r in rs), len(rs),
                     max([float(r["max_abs_delta"]) for r in rs] or [0])))
    print("%-24s %5s | %s" % (n, v, " | ".join(cells)))
if "nearest_enemy_uu" in rows[0]:
    print("\nby nearest enemy distance (all times): axis value | <1500uu | 1500-3000 | >3000  (agents with changed scores / n)")
    def band(r):
        d = float(r["nearest_enemy_uu"]); return 0 if 0 <= d < 1500 else 1 if d < 3000 else 2
    g = collections.defaultdict(list)
    for r in rows:
        if r["axis"] != "-1": g[(int(r["axis"]), r["axis_name"], r["value"], band(r))].append(r)
    for a, n, v in keys:
        print("%-24s %5s | %s" % (n, v, " | ".join("%d/%d" % (sum(int(r["changed_items"]) > 0 for r in g[(a, n, v, b)]), len(g[(a, n, v, b)])) for b in range(3))))
