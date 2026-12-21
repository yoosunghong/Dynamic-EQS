"""
Experiment spec for the fixed-vs-dynamic EQS weight comparison.

Loads and validates the three inputs the evaluator runs from:

  docs/improvement/design.json    arms, weight order, manual (H) vectors
  docs/improvement/schedule.csv   one row per match: batch, arm, pair, env, seed
  <run>/mean.json                 per-role mean vectors (M), made by make_mean.py

Nothing here talks to Unreal, so all of it is unit-testable offline.
"""

from __future__ import annotations

import csv
import hashlib
import itertools
import json
import os
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DEFAULT_DESIGN = os.path.join(REPO_ROOT, "docs", "improvement", "design.json")
DEFAULT_SCHEDULE = os.path.join(REPO_ROOT, "docs", "improvement", "schedule.csv")

ROLES = ("strike", "vanguard", "support")        # index == obs one-hot index
WEIGHT_ORDER = (
    "EnemyObjectiveProximity",
    "AllyObjectiveProximity",
    "CoverDensity",
    "EnemyVisibility",
    "AllyProximity",
    "CombatRange",
    "AssignedBaseProximity",
)
ACTION_DIM = len(WEIGHT_ORDER)
AGENT_OBS_DIM = 226
ROLE_ONEHOT_START = 223

ARMS = ("manual", "manual_repeat", "mean", "dynamic")
TEST_ARMS = ("manual", "mean", "dynamic")
STAGES = ("calibration", "pilot", "test")
ENVS_PER_BATCH = 8
AGENTS_PER_TEAM = 5
SEED_ENV_STRIDE = 1337      # ADEScholaEnvironment::SeedEnvironment: seed + 1337 * EnvironmentId
BLUE_TEAM = 1
RED_TEAM = 0


class SpecError(ValueError):
    """The design, schedule or mean file is not usable as written."""


# ── hashing ──────────────────────────────────────────────────────────────────

def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_tree(root: str) -> Dict[str, str]:
    """Hash every file under root, keyed by posix-style relative path."""
    out = {}
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            full = os.path.join(dirpath, name)
            out[os.path.relpath(full, root).replace(os.sep, "/")] = sha256_file(full)
    return dict(sorted(out.items()))


# ── roles ────────────────────────────────────────────────────────────────────

def expected_roles(role_phase: int) -> List[str]:
    """Slot i plays ROLES[(i + phase) % 3] on both teams (UDESquadManager, eval mode)."""
    return [ROLES[(i + role_phase) % 3] for i in range(AGENTS_PER_TEAM)]


# ── design.json ──────────────────────────────────────────────────────────────

def _check_role_vectors(table, what: str) -> Dict[str, np.ndarray]:
    if not isinstance(table, dict) or set(table) != set(ROLES):
        raise SpecError(f"{what}: expected exactly the roles {ROLES}, got {sorted(table) if isinstance(table, dict) else table!r}")
    out = {}
    for role in ROLES:
        vec = np.asarray(table[role], dtype=np.float64)
        if vec.shape != (ACTION_DIM,):
            raise SpecError(f"{what}[{role}]: expected {ACTION_DIM} values, got shape {vec.shape}")
        if not np.all(np.isfinite(vec)):
            raise SpecError(f"{what}[{role}]: non-finite value")
        if np.any(np.abs(vec) > 1.0):
            raise SpecError(f"{what}[{role}]: value outside [-1, 1]")
        out[role] = vec.astype(np.float32)
    return out


def load_design(path: str = DEFAULT_DESIGN) -> dict:
    with open(path, encoding="utf-8") as f:
        design = json.load(f)
    if tuple(design.get("order", ())) != WEIGHT_ORDER:
        raise SpecError(f"design.order does not match the actuator order {WEIGHT_ORDER}")
    design["manual_vectors"] = _check_role_vectors(design.get("manual"), "design.manual")
    design["_path"] = os.path.abspath(path)
    design["_sha256"] = sha256_file(path)
    return design


# ── schedule.csv ─────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Row:
    stage: str
    batch: int
    block: int
    period: int
    arm: str
    pair_id: str
    ue_env_id: int
    role_phase: int
    seed_sent: int
    seed_ue: int
    opponent_tier: int
    blue_team: int


SCHEDULE_COLUMNS = (
    "stage", "batch", "block", "period", "arm", "pair_id", "ue_env_id",
    "role_phase", "seed_sent", "seed_ue", "opponent_tier", "blue_team",
)


def load_schedule(path: str = DEFAULT_SCHEDULE, validate=None) -> List[Row]:
    """validate: structural check to apply (default: validate_schedule, the r1 design)."""
    # utf-8-sig: the file carries a BOM, which would otherwise corrupt the first header.
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != SCHEDULE_COLUMNS:
            raise SpecError(f"schedule columns are {reader.fieldnames}, expected {list(SCHEDULE_COLUMNS)}")
        rows = []
        for line_no, rec in enumerate(reader, start=2):
            try:
                rows.append(Row(
                    stage=rec["stage"], batch=int(rec["batch"]), block=int(rec["block"]),
                    period=int(rec["period"]), arm=rec["arm"], pair_id=rec["pair_id"],
                    ue_env_id=int(rec["ue_env_id"]), role_phase=int(rec["role_phase"]),
                    seed_sent=int(rec["seed_sent"]), seed_ue=int(rec["seed_ue"]),
                    opponent_tier=int(rec["opponent_tier"]), blue_team=int(rec["blue_team"]),
                ))
            except (TypeError, ValueError) as e:
                raise SpecError(f"schedule line {line_no}: {e}") from e
    (validate or validate_schedule)(rows)
    return rows


def by_batch(rows: List[Row]) -> Dict[int, List[Row]]:
    out = defaultdict(list)
    for r in rows:
        out[r.batch].append(r)
    return {b: sorted(v, key=lambda r: r.ue_env_id) for b, v in sorted(out.items())}


def validate_schedule(rows: List[Row]) -> None:
    """Every structural property the design relies on. Raises SpecError on the first failure."""
    if not rows:
        raise SpecError("schedule is empty")

    for r in rows:
        if r.stage not in STAGES:
            raise SpecError(f"batch {r.batch}: unknown stage {r.stage!r}")
        if r.arm not in ARMS:
            raise SpecError(f"batch {r.batch}: unknown arm {r.arm!r}")
        if r.role_phase not in (0, 1, 2):
            raise SpecError(f"batch {r.batch}: role_phase {r.role_phase} not in 0..2")
        if not 0 <= r.opponent_tier <= 3:
            raise SpecError(f"batch {r.batch}: opponent_tier {r.opponent_tier} not in 0..3")
        if r.blue_team != BLUE_TEAM:
            raise SpecError(f"batch {r.batch}: blue_team must be {BLUE_TEAM}")
        if r.seed_ue != r.seed_sent + SEED_ENV_STRIDE * r.ue_env_id:
            raise SpecError(
                f"{r.pair_id} batch {r.batch}: seed_ue {r.seed_ue} != seed_sent {r.seed_sent} "
                f"+ {SEED_ENV_STRIDE} * env {r.ue_env_id}")

    # Each batch is one full reset: 8 distinct envs, one arm, one stage/block/period/phase.
    batches = by_batch(rows)
    for b, brows in batches.items():
        if [r.ue_env_id for r in brows] != list(range(ENVS_PER_BATCH)):
            raise SpecError(f"batch {b}: env ids are {[r.ue_env_id for r in brows]}, expected 0..{ENVS_PER_BATCH - 1}")
        for field in ("stage", "arm", "block", "period", "role_phase", "opponent_tier"):
            if len({getattr(r, field) for r in brows}) != 1:
                raise SpecError(f"batch {b}: mixed {field} within one reset")
    if list(batches) != list(range(1, len(batches) + 1)):
        raise SpecError("batch numbers are not contiguous from 1")

    # A pair_id names one initial condition: same env, seed, phase, tier, block everywhere.
    pairs = defaultdict(list)
    for r in rows:
        pairs[r.pair_id].append(r)
    for pid, prows in pairs.items():
        keys = {(r.ue_env_id, r.seed_sent, r.seed_ue, r.role_phase, r.opponent_tier, r.block, r.stage) for r in prows}
        if len(keys) != 1:
            raise SpecError(f"pair {pid}: rows disagree on env/seed/phase/tier/block/stage")
        arms = [r.arm for r in prows]
        if len(arms) != len(set(arms)):
            raise SpecError(f"pair {pid}: arm repeated")

    # Seeds must not be reused across different initial conditions, in particular
    # not between calibration (which defines M) and the stages that evaluate it.
    seen = {}
    for pid, prows in pairs.items():
        seed = prows[0].seed_ue
        if seed in seen and seen[seed] != pid:
            raise SpecError(f"effective seed {seed} shared by pairs {seen[seed]} and {pid}")
        seen[seed] = pid

    stage_arms = {
        "calibration": {"dynamic"},
        "pilot": {"manual", "manual_repeat", "mean", "dynamic"},
        "test": set(TEST_ARMS),
    }
    for pid, prows in pairs.items():
        stage = prows[0].stage
        if {r.arm for r in prows} != stage_arms[stage]:
            raise SpecError(f"pair {pid} ({stage}): arms {sorted(r.arm for r in prows)} != {sorted(stage_arms[stage])}")

    # Blocks: one stage and phase each; periods contiguous from 1.
    blocks = defaultdict(list)
    for b, brows in batches.items():
        blocks[brows[0].block].append(brows[0])
    for blk, heads in blocks.items():
        if len({h.stage for h in heads}) != 1 or len({h.role_phase for h in heads}) != 1:
            raise SpecError(f"block {blk}: spans more than one stage or role phase")
        if sorted(h.period for h in heads) != list(range(1, len(heads) + 1)):
            raise SpecError(f"block {blk}: periods are not 1..{len(heads)}")

    # Test stage: per role phase, the arm orders must be exactly the 6 permutations.
    orders = defaultdict(list)
    for blk, heads in blocks.items():
        if heads[0].stage != "test":
            continue
        order = tuple(h.arm for h in sorted(heads, key=lambda h: h.period))
        orders[heads[0].role_phase].append(order)
    if orders:
        want = sorted(itertools.permutations(TEST_ARMS))
        for phase in (0, 1, 2):
            if sorted(orders.get(phase, [])) != want:
                raise SpecError(f"test stage, role_phase {phase}: arm orders are not the 6 permutations exactly once")


def schedule_summary(rows: List[Row]) -> dict:
    batches = by_batch(rows)
    per_stage = defaultdict(int)
    for r in rows:
        per_stage[r.stage] += 1
    return {
        "matches": len(rows),
        "batches": len(batches),
        "matches_per_stage": dict(per_stage),
        "blocks_per_stage": {
            s: len({r.block for r in rows if r.stage == s}) for s in STAGES
        },
    }


# ── mean.json ────────────────────────────────────────────────────────────────

def load_mean(path: str, *, checkpoint_sha: Optional[Dict[str, str]] = None,
              calibration_seeds_sha: Optional[str] = None) -> dict:
    """Load and verify the M vectors. Refuses a file made from another checkpoint or seed set."""
    with open(path, encoding="utf-8") as f:
        mean = json.load(f)
    if tuple(mean.get("order", ())) != WEIGHT_ORDER:
        raise SpecError("mean.order does not match the actuator order")
    if tuple(mean.get("roles", ())) != ROLES:
        raise SpecError("mean.roles does not match the role order")
    mean["mean_vectors"] = _check_role_vectors(mean.get("mean"), "mean.mean")
    for role in ROLES:
        if int(mean.get("n_episodes", {}).get(role, 0)) <= 0:
            raise SpecError(f"mean: role {role} has no valid calibration episodes")
    if checkpoint_sha is not None and mean.get("checkpoint_sha256") != checkpoint_sha:
        raise SpecError("mean.json was calibrated with a different checkpoint")
    if calibration_seeds_sha is not None and mean.get("calibration_seeds_sha256") != calibration_seeds_sha:
        raise SpecError("mean.json was calibrated with a different seed set")
    mean["_path"] = os.path.abspath(path)
    mean["_sha256"] = sha256_file(path)
    return mean


def calibration_seeds_sha(rows: List[Row]) -> str:
    seeds = sorted((r.pair_id, r.seed_ue) for r in rows if r.stage == "calibration")
    return hashlib.sha256(json.dumps(seeds).encode()).hexdigest()


# ── action selection ─────────────────────────────────────────────────────────

def validate_vector(vec, what: str = "action") -> np.ndarray:
    """The exact contract the strict wrapper enforces: float32 (7,), finite, in [-1, 1]."""
    if not isinstance(vec, np.ndarray) or vec.dtype != np.float32 or vec.shape != (ACTION_DIM,):
        raise SpecError(f"{what}: need float32 ndarray of shape ({ACTION_DIM},), got "
                        f"{type(vec).__name__} {getattr(vec, 'dtype', None)} {getattr(vec, 'shape', None)}")
    if not np.all(np.isfinite(vec)):
        raise SpecError(f"{what}: non-finite value {vec}")
    if np.any(np.abs(vec) > 1.0):
        raise SpecError(f"{what}: value outside [-1, 1]: {vec}")
    return vec


def choose(arm: str, role: str, proposed: np.ndarray,
           manual: Dict[str, np.ndarray], mean: Optional[Dict[str, np.ndarray]],
           fixed: Optional[Dict[str, Dict[str, np.ndarray]]] = None) -> np.ndarray:
    """
    The vector actually sent. The policy is evaluated in every arm (same Python
    cost, and `proposed` is logged next to `sent`); only this substitution differs.
    `fixed` maps extra arm names to per-role constants (the r2 candidates).
    """
    if arm == "dynamic":
        return proposed
    if fixed is not None and arm in fixed:
        return fixed[arm][role].copy()
    if arm in ("manual", "manual_repeat"):
        return manual[role].copy()
    if arm == "mean":
        if mean is None:
            raise SpecError("mean arm requested but no mean.json is loaded")
        return mean[role].copy()
    raise SpecError(f"unknown arm {arm!r}")


def role_from_onehot(onehot, what: str = "agent") -> str:
    """Decode obs[223:226]. Anything but a clean one-hot is an error — never default to Strike."""
    onehot = np.asarray(onehot, dtype=np.float32)
    if onehot.shape != (3,) or not np.all(np.isin(onehot, (0.0, 1.0))) or onehot.sum() != 1.0:
        raise SpecError(f"{what}: role one-hot is {onehot.tolist()}, expected exactly one 1")
    return ROLES[int(np.argmax(onehot))]


def role_from_class_string(text: str) -> Optional[str]:
    """'EDEClassType::Strike' (UEnum::GetValueAsString) → 'strike'."""
    if not text:
        return None
    name = str(text).split("::")[-1].strip().lower()
    return name if name in ROLES else None


if __name__ == "__main__":
    d = load_design()
    rows = load_schedule()
    print(json.dumps({"design_sha256": d["_sha256"], **schedule_summary(rows)}, indent=2))
