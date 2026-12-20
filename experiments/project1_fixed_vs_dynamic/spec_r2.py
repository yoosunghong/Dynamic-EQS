"""
Spec for the second experiment (r2): dynamic weights against the best of five
fixed candidates (section 6 of docs/improvement/README.md, "좋은 고정값과의 비교").

  docs/improvement/design_r2.json    H, M, candidate mix weights, selection rule
  docs/improvement/schedule_r2.csv   dev stage (5 candidates) and test stage (D vs tuned)
  <run>/selected.json                the candidate fixed after the dev stage (select_fixed.py)

A candidate is (1 - t) * H + t * M per role, t = weight on M. The dev stage
picks one candidate; the test stage, on seeds no earlier match used, compares
the dynamic policy with it. r1's design, schedule and analysis are untouched.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import defaultdict
from typing import Dict, List, Optional

import numpy as np

import spec
from spec import ENVS_PER_BATCH, ROLES, Row, SpecError, WEIGHT_ORDER

DEFAULT_DESIGN = os.path.join(spec.REPO_ROOT, "docs", "improvement", "design_r2.json")
DEFAULT_SCHEDULE = os.path.join(spec.REPO_ROOT, "docs", "improvement", "schedule_r2.csv")

STAGES = ("dev", "test")
CANDIDATES = ("f000", "f025", "f050", "f075", "f100")     # t = 0, .25, .5, .75, 1
TEST_ARMS = ("dynamic", "tuned")
DEV_BLOCKS_PER_PHASE = 2
TEST_BLOCKS_PER_PHASE = 6


# ── design ───────────────────────────────────────────────────────────────────

def candidate_vectors(design: dict) -> Dict[str, Dict[str, np.ndarray]]:
    """arm -> role -> float32 (7,). Computed in float64, then cast once."""
    out = {}
    for name in CANDIDATES:
        t = float(design["candidates"][name])
        out[name] = {
            role: ((1.0 - t) * np.asarray(design["manual"][role], dtype=np.float64)
                   + t * np.asarray(design["mean"][role], dtype=np.float64)).astype(np.float32)
            for role in ROLES
        }
    return out


def load_design(path: str = DEFAULT_DESIGN) -> dict:
    with open(path, encoding="utf-8") as f:
        design = json.load(f)
    if tuple(design.get("order", ())) != WEIGHT_ORDER:
        raise SpecError(f"design.order does not match the actuator order {WEIGHT_ORDER}")
    spec._check_role_vectors(design.get("manual"), "design.manual")
    spec._check_role_vectors(design.get("mean"), "design.mean")
    cands = design.get("candidates")
    if not isinstance(cands, dict) or tuple(cands) != CANDIDATES:
        raise SpecError(f"design.candidates must be exactly {CANDIDATES} in that order")
    ts = [float(cands[c]) for c in CANDIDATES]
    if ts[0] != 0.0 or ts[-1] != 1.0 or any(b <= a for a, b in zip(ts, ts[1:])):
        raise SpecError(f"design.candidates: mix weights must rise from 0 to 1, got {ts}")
    design["candidate_vectors"] = candidate_vectors(design)
    for name, table in design["candidate_vectors"].items():
        for role, vec in table.items():
            spec.validate_vector(vec, f"candidate {name}[{role}]")
    design["_path"] = os.path.abspath(path)
    design["_sha256"] = spec.sha256_file(path)
    return design


def check_mean_source(design: dict, checkpoint_sha: Optional[Dict[str, str]] = None) -> None:
    """design.mean must be the M file it names, made from the checkpoint being run."""
    src = design["mean_source"]
    path = os.path.join(spec.REPO_ROOT, src["path"])
    if spec.sha256_file(path) != src["sha256"]:
        raise SpecError(f"{src['path']} no longer has the hash recorded in design_r2.json")
    mean = spec.load_mean(path, checkpoint_sha=checkpoint_sha)
    if mean["mean"] != design["mean"]:
        raise SpecError("design_r2.mean differs from the M file it names")


# ── schedule ─────────────────────────────────────────────────────────────────

def validate_schedule(rows: List[Row]) -> None:
    if not rows:
        raise SpecError("schedule is empty")
    for r in rows:
        if r.stage not in STAGES:
            raise SpecError(f"batch {r.batch}: unknown stage {r.stage!r}")
        want = CANDIDATES if r.stage == "dev" else TEST_ARMS
        if r.arm not in want:
            raise SpecError(f"batch {r.batch}: arm {r.arm!r} is not a {r.stage} arm")
        if r.role_phase not in (0, 1, 2):
            raise SpecError(f"batch {r.batch}: role_phase {r.role_phase} not in 0..2")
        if r.opponent_tier != 3:
            raise SpecError(f"batch {r.batch}: opponent_tier must be 3")
        if r.blue_team != spec.BLUE_TEAM:
            raise SpecError(f"batch {r.batch}: blue_team must be {spec.BLUE_TEAM}")
        if r.seed_ue != r.seed_sent + spec.SEED_ENV_STRIDE * r.ue_env_id:
            raise SpecError(f"{r.pair_id} batch {r.batch}: seed_ue does not follow from seed_sent")

    batches = spec.by_batch(rows)
    for b, brows in batches.items():
        if [r.ue_env_id for r in brows] != list(range(ENVS_PER_BATCH)):
            raise SpecError(f"batch {b}: env ids are {[r.ue_env_id for r in brows]}")
        for field in ("stage", "arm", "block", "period", "role_phase"):
            if len({getattr(r, field) for r in brows}) != 1:
                raise SpecError(f"batch {b}: mixed {field} within one reset")
    if list(batches) != list(range(1, len(batches) + 1)):
        raise SpecError("batch numbers are not contiguous from 1")

    pairs = defaultdict(list)
    for r in rows:
        pairs[r.pair_id].append(r)
    seen = {}
    for pid, prows in pairs.items():
        if len({(r.ue_env_id, r.seed_sent, r.seed_ue, r.role_phase, r.block, r.stage) for r in prows}) != 1:
            raise SpecError(f"pair {pid}: rows disagree on env/seed/phase/block/stage")
        want = set(CANDIDATES if prows[0].stage == "dev" else TEST_ARMS)
        arms = [r.arm for r in prows]
        if len(arms) != len(set(arms)) or set(arms) != want:
            raise SpecError(f"pair {pid}: arms {sorted(arms)} != {sorted(want)}")
        seed = prows[0].seed_ue
        if seed in seen:
            raise SpecError(f"effective seed {seed} shared by pairs {seen[seed]} and {pid}")
        seen[seed] = pid

    blocks = defaultdict(list)
    for _b, brows in batches.items():
        blocks[brows[0].block].append(brows[0])
    per_stage_phase = defaultdict(list)
    for blk, heads in blocks.items():
        if len({h.stage for h in heads}) != 1 or len({h.role_phase for h in heads}) != 1:
            raise SpecError(f"block {blk}: spans more than one stage or role phase")
        if sorted(h.period for h in heads) != list(range(1, len(heads) + 1)):
            raise SpecError(f"block {blk}: periods are not 1..{len(heads)}")
        order = tuple(h.arm for h in sorted(heads, key=lambda h: h.period))
        per_stage_phase[(heads[0].stage, heads[0].role_phase)].append(order)

    for phase in (0, 1, 2):
        dev = per_stage_phase.get(("dev", phase), [])
        if len(dev) != DEV_BLOCKS_PER_PHASE:
            raise SpecError(f"dev, role_phase {phase}: {len(dev)} blocks, expected {DEV_BLOCKS_PER_PHASE}")
        # Position balance: over a phase's blocks every candidate has the same mean period.
        pos = {c: sum(o.index(c) for o in dev) for c in CANDIDATES}
        if len(set(pos.values())) != 1:
            raise SpecError(f"dev, role_phase {phase}: candidates are not position-balanced: {pos}")
        test = per_stage_phase.get(("test", phase), [])
        if sorted(test) != sorted([TEST_ARMS, TEST_ARMS[::-1]] * (TEST_BLOCKS_PER_PHASE // 2)):
            raise SpecError(f"test, role_phase {phase}: the two arm orders are not used "
                            f"{TEST_BLOCKS_PER_PHASE // 2} times each")


def load_schedule(path: str = DEFAULT_SCHEDULE) -> List[Row]:
    return spec.load_schedule(path, validate=validate_schedule)


def check_no_seed_overlap(rows: List[Row], earlier: List[Row]) -> None:
    used = {r.seed_ue for r in earlier}
    clash = sorted({r.seed_ue for r in rows} & used)
    if clash:
        raise SpecError(f"{len(clash)} effective seeds were already used by an earlier schedule, e.g. {clash[:3]}")


# ── selection ────────────────────────────────────────────────────────────────

def dev_episodes_sha(episodes: Dict[tuple, dict]) -> str:
    key = sorted((pid, arm, rec["blue_margin"], rec["winner"]) for (pid, arm), rec in episodes.items())
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()


def select(design: dict, rows: List[Row], episodes: Dict[tuple, dict]) -> dict:
    """
    The rule fixed before any r2 match: highest mean Blue margin over the
    candidate's dev matches; every scheduled dev match must be present and
    valid; ties go to the larger mix weight t. `episodes`: (pair_id, arm) -> row.
    """
    margins, winners, phases = defaultdict(list), defaultdict(list), defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r.stage != "dev":
            continue
        rec = episodes.get((r.pair_id, r.arm))
        if rec is None:
            raise SpecError(f"dev match {r.pair_id} / {r.arm} has not been played")
        if rec["valid"] != "1":
            raise SpecError(f"dev match {r.pair_id} / {r.arm} is invalid ({rec['invalid_reason']}); "
                            f"re-run every batch of block {r.block}")
        m = float(rec["blue_margin"])
        margins[r.arm].append(m)
        winners[r.arm].append(rec["winner"])
        phases[r.arm][r.role_phase].append(m)
    table = {}
    for c in CANDIDATES:
        v = np.asarray(margins[c], dtype=np.float64)
        if len(v) == 0:
            raise SpecError(f"no dev matches for candidate {c}")
        table[c] = {
            "t": float(design["candidates"][c]), "matches": int(len(v)),
            "blue_margin_mean": float(v.mean()), "blue_margin_sd": float(v.std(ddof=1)),
            "win": winners[c].count("1"), "loss": winners[c].count("0"), "draw": winners[c].count("-1"),
            "mean_by_role_phase": {str(p): float(np.mean(x)) for p, x in sorted(phases[c].items())},
        }
    best = max(CANDIDATES, key=lambda c: (table[c]["blue_margin_mean"], table[c]["t"]))
    dev_only = {k: v for k, v in episodes.items() if k[1] in CANDIDATES}
    return {
        "selected": best, "t": table[best]["t"],
        "vectors": {role: [float(x) for x in design["candidate_vectors"][best][role]] for role in ROLES},
        "rule": design["selection"]["rule"],
        "candidates": table,
        "design_sha256": design["_sha256"],
        "dev_episodes_sha256": dev_episodes_sha(dev_only),
    }


def load_selected(path: str, design: dict) -> dict:
    with open(path, encoding="utf-8") as f:
        sel = json.load(f)
    if sel.get("design_sha256") != design["_sha256"]:
        raise SpecError("selected.json was made with a different design_r2.json")
    if sel.get("selected") not in CANDIDATES:
        raise SpecError(f"selected.json names an unknown candidate {sel.get('selected')!r}")
    want = design["candidate_vectors"][sel["selected"]]
    sel["tuned_vectors"] = {}
    for role in ROLES:
        vec = np.asarray(sel["vectors"][role], dtype=np.float32)
        if not np.array_equal(vec, want[role]):
            raise SpecError(f"selected.json vectors for {role} are not candidate {sel['selected']}")
        sel["tuned_vectors"][role] = spec.validate_vector(vec, f"tuned[{role}]")
    sel["_sha256"] = spec.sha256_file(path)
    return sel


if __name__ == "__main__":
    d = load_design()
    rows = load_schedule()
    per = defaultdict(int)
    for r in rows:
        per[r.stage] += 1
    print(json.dumps({"design_sha256": d["_sha256"], "matches": dict(per),
                      "batches": len(spec.by_batch(rows))}, indent=2))
