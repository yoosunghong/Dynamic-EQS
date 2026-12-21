"""
Fixed-vs-dynamic EQS weight evaluation (arms H / M / D of docs/improvement/README.md).

Runs the batches of docs/improvement/schedule.csv against a live headless UE5
(Schola gRPC). One batch = one full reset of all 8 environments with per-env
seeds and evaluation options, played until all 8 matches end.

In every arm the policy is evaluated on every step; only the vector that is
sent differs (dynamic: policy output, manual: design.json, mean: mean.json).

Usage (UE5 must already be running headless with 8 environments):

  python run_eval.py --selftest                    # reset twice, compare, play one batch
  python run_eval.py --stage calibration --out runs/r1
  python make_mean.py --run runs/r1                # writes runs/r1/mean.json
  python run_eval.py --stage pilot --out runs/r1
  python run_eval.py --stage test  --out runs/r1
  python analyze.py --run runs/r1

Outputs in --out (appended, so a run can be resumed batch by batch):
  manifest.json  initial.jsonl  episodes.csv  decisions.csv  ownership.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import spec  # noqa: E402
from spec import (  # noqa: E402
    ACTION_DIM, AGENT_OBS_DIM, AGENTS_PER_TEAM, BLUE_TEAM, RED_TEAM, ROLES,
    ROLE_ONEHOT_START, Row, SpecError,
)

POS_TOL_CM = 1.0
YAW_TOL_DEG = 0.1


class ProtocolError(RuntimeError):
    """The engine did not do what the schedule asked. The batch (and its block) is void."""


# ── info parsing ─────────────────────────────────────────────────────────────

def _truthy(v) -> bool:
    return str(v).strip().lower() in ("true", "1")


def _int(info: dict, key: str, what: str) -> int:
    if key not in info:
        raise ProtocolError(f"{what}: info key {key!r} missing — is the UE build the eval-enabled one?")
    try:
        return int(info[key])
    except (TypeError, ValueError) as e:
        raise ProtocolError(f"{what}: info[{key!r}]={info[key]!r} is not an int") from e


def _floats(text: str, sep: str = ",") -> List[float]:
    return [float(x) for x in str(text).split(sep) if x != ""]


def parse_roster(text: str) -> List[dict]:
    """team:slot:class:x,y,z:yaw:hp:assignedBase:scripted:tier:tickInterval, '|'-separated.
    Slot is the position within the team's list (the index DistributeRoles uses)."""
    roster, per_team = [], {}
    for entry in str(text).split("|"):
        if not entry:
            continue
        f = entry.split(":")
        if len(f) != 10:
            raise ProtocolError(f"roster entry has {len(f)} fields, expected 10: {entry!r}")
        team = int(f[0])
        slot = per_team.get(team, 0)
        per_team[team] = slot + 1
        roster.append({
            "team": team, "slot": slot, "role": ROLES[int(f[2])],
            "pos": _floats(f[3]), "yaw": float(f[4]), "hp": float(f[5]),
            "assigned_base": int(f[6]), "scripted": f[7] == "1",
            "tier": int(f[8]), "tick_interval": float(f[9]),
        })
    return roster


def agent_slot(agent_id: str) -> int:
    m = re.search(r"agent(\d+)", agent_id)
    return int(m.group(1)) if m else -1


# ── initial state ────────────────────────────────────────────────────────────

def read_initial_state(env, row: Row, obs: dict, info: dict) -> dict:
    """Verify one environment's post-reset state against its schedule row and return the record."""
    ei = row.ue_env_id
    what = f"{row.pair_id} (batch {row.batch}, env {ei})"
    agents = sorted(env._agents_for_env(ei), key=agent_slot)
    if not agents:
        raise ProtocolError(f"{what}: no agents registered for this environment")
    head = info.get(agents[0], {})

    if not _truthy(head.get("EvalMode", "")):
        raise ProtocolError(f"{what}: engine did not enter EvalMode (reset options not applied)")
    if _int(head, "EnvironmentId", what) != ei:
        raise ProtocolError(f"{what}: data for UE env {head.get('EnvironmentId')} arrived under env {ei} "
                            f"(slot/env id mapping is wrong)")
    if head.get("PairId") != row.pair_id:
        raise ProtocolError(f"{what}: engine reports PairId {head.get('PairId')!r}")
    if _int(head, "RolePhase", what) != row.role_phase:
        raise ProtocolError(f"{what}: engine RolePhase {head.get('RolePhase')} != {row.role_phase}")
    if _int(head, "OpponentTier", what) != row.opponent_tier:
        raise ProtocolError(f"{what}: engine OpponentTier {head.get('OpponentTier')} != {row.opponent_tier}")
    if _int(head, "SeedRaw", what) != row.seed_sent or _int(head, "SeedEffective", what) != row.seed_ue:
        raise ProtocolError(f"{what}: engine seed raw={head.get('SeedRaw')} effective={head.get('SeedEffective')}, "
                            f"schedule says {row.seed_sent}/{row.seed_ue}")
    if _truthy(head.get("MatchEnded", "false")):
        raise ProtocolError(f"{what}: match already ended right after reset")
    scores = [_int(head, "TeamScore0", what), _int(head, "TeamScore1", what)]
    if scores != [0, 0]:
        raise ProtocolError(f"{what}: scores after reset are {scores}")

    roster = parse_roster(head.get("Roster", ""))
    want = spec.expected_roles(row.role_phase)
    for team in (RED_TEAM, BLUE_TEAM):
        members = [m for m in roster if m["team"] == team]
        if [m["role"] for m in members] != want:
            raise ProtocolError(f"{what}: team {team} roles {[m['role'] for m in members]} != {want}")
        for m in members:
            if abs(m["hp"] - 1.0) > 1e-4:
                raise ProtocolError(f"{what}: team {team} slot {m['slot']} starts at hp {m['hp']}")
            if team == row.blue_team and m["scripted"]:
                raise ProtocolError(f"{what}: Blue slot {m['slot']} is scripted — Blue must be policy-driven in all arms")
            if team != row.blue_team and (not m["scripted"] or m["tier"] != row.opponent_tier):
                raise ProtocolError(f"{what}: Red slot {m['slot']} scripted={m['scripted']} tier={m['tier']}, "
                                    f"expected scripted tier {row.opponent_tier}")

    cp_owners = [int(x) for x in _floats(head.get("CPOwners", ""))]
    counted = [cp_owners.count(0), cp_owners.count(1)]
    cached = [_int(head, "CPCount0", what), _int(head, "CPCount1", what)]
    if counted != cached:
        raise ProtocolError(f"{what}: cached capture-point counts {cached} != actual owners {counted}")

    # Per Blue agent: obs one-hot, info Class and assigned base must all agree.
    blue = {}
    if len(agents) != AGENTS_PER_TEAM:
        raise ProtocolError(f"{what}: {len(agents)} policy-driven agents, expected {AGENTS_PER_TEAM}")
    for aid in agents:
        o = obs[aid]
        role = spec.role_from_onehot(o[ROLE_ONEHOT_START:ROLE_ONEHOT_START + 3], f"{what} {aid}")
        cls = spec.role_from_class_string(info[aid].get("Class", ""))
        if cls != role:
            raise ProtocolError(f"{what} {aid}: obs role {role} but UE Class {info[aid].get('Class')!r}")
        if _int(info[aid], "TeamID", what) != row.blue_team:
            raise ProtocolError(f"{what} {aid}: on team {info[aid].get('TeamID')}, expected Blue")
        blue[aid] = {"role": role, "assigned_base": _int(info[aid], "AssignedBaseIndex", what)}
    if sorted(b["role"] for b in blue.values()) != sorted(want):
        raise ProtocolError(f"{what}: Blue agent roles {sorted(b['role'] for b in blue.values())} != {sorted(want)}")

    return {
        "pair_id": row.pair_id, "stage": row.stage, "batch": row.batch, "block": row.block,
        "arm": row.arm, "ue_env_id": ei, "slot": env._ue5_to_slot.get(ei, ei),
        "seed_sent": row.seed_sent, "seed_ue": row.seed_ue, "role_phase": row.role_phase,
        "opponent_tier": row.opponent_tier, "scores": scores,
        "cp_owners": cp_owners, "cp_positions": head.get("CPPositions", ""),
        "score_rules": head.get("ScoreRules", ""),
        "roster": roster, "blue_agents": blue,
    }


def compare_initial(a: dict, b: dict) -> List[str]:
    """Differences between two initial states of the same pair_id (empty list = equivalent)."""
    diffs = []
    for key in ("ue_env_id", "seed_ue", "role_phase", "opponent_tier", "scores", "cp_owners",
                "cp_positions", "score_rules"):
        if a[key] != b[key]:
            diffs.append(f"{key}: {a[key]!r} vs {b[key]!r}")
    if len(a["roster"]) != len(b["roster"]):
        return diffs + [f"roster size {len(a['roster'])} vs {len(b['roster'])}"]
    for ma, mb in zip(a["roster"], b["roster"]):
        tag = f"team {ma['team']} slot {ma['slot']}"
        for key in ("team", "slot", "role", "hp", "assigned_base", "scripted", "tier", "tick_interval"):
            if ma[key] != mb[key]:
                diffs.append(f"{tag} {key}: {ma[key]!r} vs {mb[key]!r}")
        dist = float(np.linalg.norm(np.asarray(ma["pos"]) - np.asarray(mb["pos"])))
        if dist > POS_TOL_CM:
            diffs.append(f"{tag} position differs by {dist:.2f} cm")
        dyaw = abs((ma["yaw"] - mb["yaw"] + 180.0) % 360.0 - 180.0)
        if dyaw > YAW_TOL_DEG:
            diffs.append(f"{tag} yaw differs by {dyaw:.3f} deg")
    return diffs


# ── output files ─────────────────────────────────────────────────────────────

EPISODE_FIELDS = [
    "stage", "batch", "block", "period", "arm", "pair_id", "ue_env_id", "role_phase",
    "seed_ue", "valid", "invalid_reason", "end_reason", "winner", "score0", "score1",
    "blue_margin", "kill0", "kill1", "capture0", "capture1", "hold0", "hold1",
    "match_time", "steps", "spurious_terms",
]
DECISION_FIELDS = (
    ["stage", "batch", "arm", "pair_id", "ue_env_id", "step", "agent_id", "slot", "role",
     "alive", "query_ran", "eqs_success", "fallback", "move_result",
     "assigned_base", "nearest_base", "reassigned"]
    + [f"proposed{i}" for i in range(ACTION_DIM)]
    + [f"sent{i}" for i in range(ACTION_DIM)]
    + [f"recv{i}" for i in range(ACTION_DIM)]
    + ["target_x", "target_y", "target_z"]
)
OWNERSHIP_FIELDS = [
    "stage", "batch", "arm", "pair_id", "ue_env_id", "step", "match_time", "event",
    "cp_owners", "cp_count0", "cp_count1", "hold0", "hold1", "score0", "score1",
]


class RunWriter:
    """Append-only writers; headers are written once so a run can be resumed."""

    def __init__(self, out_dir: str):
        self.out_dir = out_dir
        os.makedirs(out_dir, exist_ok=True)
        self._files = {}
        self._writers = {}
        for name, fields in (("episodes", EPISODE_FIELDS), ("decisions", DECISION_FIELDS),
                             ("ownership", OWNERSHIP_FIELDS)):
            path = os.path.join(out_dir, f"{name}.csv")
            fresh = not os.path.exists(path) or os.path.getsize(path) == 0
            f = open(path, "a", newline="", encoding="utf-8")
            w = csv.DictWriter(f, fieldnames=fields)
            if fresh:
                w.writeheader()
            self._files[name], self._writers[name] = f, w
        self._initial = open(os.path.join(out_dir, "initial.jsonl"), "a", encoding="utf-8")

    def row(self, name: str, rec: dict):
        self._writers[name].writerow(rec)

    def initial(self, rec: dict):
        self._initial.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def flush(self):
        for f in self._files.values():
            f.flush()
        self._initial.flush()

    def close(self):
        self.flush()
        for f in self._files.values():
            f.close()
        self._initial.close()


def load_initials(out_dir: str) -> Dict[str, dict]:
    """First recorded initial state per pair_id (the reference later arms are compared to)."""
    path = os.path.join(out_dir, "initial.jsonl")
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    out.setdefault(rec["pair_id"], rec)
    return out


def completed_batches(out_dir: str) -> set:
    """Batches with all 8 episodes recorded as valid."""
    path = os.path.join(out_dir, "episodes.csv")
    counts = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8", newline="") as f:
            for rec in csv.DictReader(f):
                if rec["valid"] == "1":
                    counts[int(rec["batch"])] = counts.get(int(rec["batch"]), 0) + 1
    return {b for b, n in counts.items() if n >= spec.ENVS_PER_BATCH}


# ── one batch ────────────────────────────────────────────────────────────────

def reset_batch(env, brows: List[Row]):
    known = sorted(env._slot_to_ue5.values())
    if known != [r.ue_env_id for r in brows]:
        raise ProtocolError(f"UE exposes env ids {known}; the schedule needs {[r.ue_env_id for r in brows]}")
    options = {
        "env_seeds": {r.ue_env_id: r.seed_sent for r in brows},
        "env_options": {r.ue_env_id: {
            "EvalMode": "1", "PairId": r.pair_id,
            "RolePhase": str(r.role_phase), "OpponentTier": str(r.opponent_tier),
        } for r in brows},
    }
    return env.reset(options=options)


def _nearest_base(obs226: np.ndarray) -> int:
    best, best_d = -1, float("inf")
    for i in range(8):
        if obs226[215 + i] > 0.5:           # base mask: 1 = padding
            continue
        s = 143 + i * 7
        d = float(obs226[s]) ** 2 + float(obs226[s + 1]) ** 2
        if d < best_d:
            best, best_d = i, d
    return best


FALL_LIMIT_UU = 500.0   # the evaluation arena is flat; nothing legitimate drops this far


def _pos_z(agent_info) -> Optional[float]:
    pos = _floats(agent_info.get("Pos", ""))
    return pos[2] if len(pos) == 3 else None


def run_batch(env, brows: List[Row], policy_fn, manual, mean, writer: Optional[RunWriter],
              reference_initials: Dict[str, dict], max_steps: int = 20000,
              fixed: Optional[Dict[str, Dict[str, np.ndarray]]] = None) -> List[dict]:
    """
    Play one batch to completion. Returns the 8 episode records.
    policy_fn(role, obs226) -> float32 (7,) deterministic policy output.
    fixed: extra constant arms, arm name -> role -> vector (see spec.choose).
    """
    arm, stage, batch = brows[0].arm, brows[0].stage, brows[0].batch
    row_by_env = {r.ue_env_id: r for r in brows}

    obs, info = reset_batch(env, brows)

    # ── initial state: verify, record, compare with the pair's reference ──
    roles: Dict[str, str] = {}
    for r in brows:
        rec = read_initial_state(env, r, obs, info)
        ref = reference_initials.get(r.pair_id)
        if ref is not None:
            diffs = compare_initial(ref, rec)
            if diffs:
                raise ProtocolError(f"{r.pair_id}: initial state differs from the first arm of this pair "
                                    f"(batch {ref['batch']}): " + "; ".join(diffs[:6]))
        else:
            reference_initials[r.pair_id] = rec
        if writer:
            writer.initial(rec)
        for aid, b in rec["blue_agents"].items():
            roles[aid] = b["role"]

    prev_info = {aid: info[aid] for aid in roles}
    start_z = {aid: _pos_z(info[aid]) for aid in roles}
    last_assigned = {aid: int(info[aid]["AssignedBaseIndex"]) for aid in roles}
    last_owner_key: Dict[int, tuple] = {}
    episodes: Dict[int, dict] = {}
    cp_mismatch: set = set()
    step = 0

    def log_ownership(ei, head, event):
        if writer is None:
            return
        r = row_by_env[ei]
        writer.row("ownership", {
            "stage": stage, "batch": batch, "arm": arm, "pair_id": r.pair_id, "ue_env_id": ei,
            "step": step, "match_time": head.get("MatchTime", ""), "event": event,
            "cp_owners": head.get("CPOwners", ""), "cp_count0": head.get("CPCount0", ""),
            "cp_count1": head.get("CPCount1", ""), "hold0": head.get("ScoreHold0", ""),
            "hold1": head.get("ScoreHold1", ""), "score0": head.get("TeamScore0", ""),
            "score1": head.get("TeamScore1", ""),
        })

    for ei in row_by_env:
        head = info[sorted(env._agents_for_env(ei), key=agent_slot)[0]]
        last_owner_key[ei] = (head.get("CPOwners", ""), head.get("MatchTime", ""))
        log_ownership(ei, head, "reset")

    while len(episodes) < len(brows):
        if step >= max_steps:
            raise ProtocolError(f"batch {batch}: {len(brows) - len(episodes)} match(es) still running "
                                f"after {max_steps} steps")
        # ── choose and validate actions; nothing is sent unless every vector is valid ──
        actions, pending = {}, {}
        for aid, role in roles.items():
            ei = env.agent_map[aid][0]
            if ei in episodes:
                continue                     # finished env: wrapper pads its dummy actions
            o = obs[aid]
            o226 = np.asarray(o[:AGENT_OBS_DIM], dtype=np.float32)
            now_role = spec.role_from_onehot(o226[ROLE_ONEHOT_START:ROLE_ONEHOT_START + 3], aid)
            if now_role != role:
                raise ProtocolError(f"{aid}: role changed mid-match {role} → {now_role}")
            proposed = spec.validate_vector(
                np.clip(np.asarray(policy_fn(role, o226), dtype=np.float32), -1.0, 1.0), f"{aid} proposed")
            sent = spec.validate_vector(spec.choose(arm, role, proposed, manual, mean, fixed), f"{aid} sent")
            actions[aid] = sent
            pending[aid] = (ei, role, o226, proposed, sent)

        obs, _rew, _term, _trunc, info = env.step(actions)
        step += 1

        # ── terminal snapshots first, before anything is filtered ──
        for ei, r in row_by_env.items():
            if ei in episodes or ei not in env._completed_envs:
                continue
            agents = sorted(env._agents_for_env(ei), key=agent_slot)
            head = info.get(agents[0], {})
            ended = _truthy(head.get("MatchEnded", "false"))
            reason = ""
            if ei in env.python_truncated:
                reason = "python_timeout"
            elif not ended:
                reason = "ended_without_MatchEnded"
            elif head.get("MatchEndReason", "") not in ("ScoreThreshold", "Timeout"):
                reason = f"unknown_end_reason:{head.get('MatchEndReason', '')}"
            s0 = int(head.get("FinalScore0", head.get("TeamScore0", 0)) or 0)
            s1 = int(head.get("FinalScore1", head.get("TeamScore1", 0)) or 0)
            parts = [int(head.get(k, 0) or 0) for k in
                     ("ScoreKill0", "ScoreKill1", "ScoreCapture0", "ScoreCapture1", "ScoreHold0", "ScoreHold1")]
            if not reason and ei in cp_mismatch:
                reason = "cp_count_mismatch"
            if not reason and (parts[0] + parts[2] + parts[4] != s0 or parts[1] + parts[3] + parts[5] != s1):
                reason = "score_breakdown_mismatch"
            scores = (s0, s1)
            ep = {
                "stage": stage, "batch": batch, "block": r.block, "period": r.period, "arm": arm,
                "pair_id": r.pair_id, "ue_env_id": ei, "role_phase": r.role_phase, "seed_ue": r.seed_ue,
                "valid": 0 if reason else 1, "invalid_reason": reason,
                "end_reason": head.get("MatchEndReason", ""),
                "winner": head.get("FinalWinnerTeamID", ""),
                "score0": s0, "score1": s1,
                "blue_margin": scores[r.blue_team] - scores[1 - r.blue_team],
                "kill0": parts[0], "kill1": parts[1], "capture0": parts[2], "capture1": parts[3],
                "hold0": parts[4], "hold1": parts[5],
                "match_time": head.get("MatchTime", ""), "steps": step,
                "spurious_terms": env.spurious_terms.get(ei, 0),
            }
            episodes[ei] = ep
            log_ownership(ei, head, "end")
            if writer:
                writer.row("episodes", ep)

        # ── per-step records for every env that was active when the action was sent ──
        for aid, (ei, role, o226, proposed, sent) in pending.items():
            post = info.get(aid, {})
            pre = prev_info.get(aid, {})
            # An agent far below its start height has no floor under it: the map's
            # geometry did not load, every EQS query fails and no match can be valid.
            z0, z1 = start_z.get(aid), _pos_z(post)
            if z0 is not None and z1 is not None and z1 < z0 - FALL_LIMIT_UU:
                raise ProtocolError(
                    f"{aid}: fell {z0 - z1:.0f} uu below its start height at step {step} — the map has no "
                    f"floor collision (are the map's mesh assets, e.g. Content/ModularSciFi, installed?)")
            alive = _truthy(pre.get("IsAlive", "true"))
            queries = int(post.get("EQSQueries", 0) or 0) - int(pre.get("EQSQueries", 0) or 0)
            fallbacks = int(post.get("EQSFallbacks", 0) or 0) - int(pre.get("EQSFallbacks", 0) or 0)
            assigned = int(post.get("AssignedBaseIndex", -1) or -1)
            if writer:
                recv = _floats(post.get("RecvWeights", ""))
                target = _floats(post.get("EQSTarget", ""))
                r = row_by_env[ei]
                rec = {
                    "stage": stage, "batch": batch, "arm": arm, "pair_id": r.pair_id, "ue_env_id": ei,
                    "step": step, "agent_id": aid, "slot": agent_slot(aid), "role": role,
                    "alive": int(alive), "query_ran": int(queries > 0),
                    "eqs_success": int(_truthy(post.get("EQSSuccess", "false"))) if queries > 0 else "",
                    "fallback": int(fallbacks > 0), "move_result": post.get("MoveResult", ""),
                    "assigned_base": assigned, "nearest_base": _nearest_base(o226),
                    "reassigned": int(assigned != last_assigned.get(aid, assigned)),
                }
                for i in range(ACTION_DIM):
                    rec[f"proposed{i}"] = f"{float(proposed[i]):.6f}"
                    rec[f"sent{i}"] = f"{float(sent[i]):.6f}"
                    rec[f"recv{i}"] = f"{recv[i]:.6f}" if len(recv) == ACTION_DIM else ""
                for i, k in enumerate(("target_x", "target_y", "target_z")):
                    rec[k] = f"{target[i]:.1f}" if len(target) == 3 else ""
                writer.row("decisions", rec)
            last_assigned[aid] = assigned
            prev_info[aid] = post

        # ── ownership: on change of owners and once per match-second ──
        for ei in row_by_env:
            if ei in episodes:
                continue
            head = info.get(sorted(env._agents_for_env(ei), key=agent_slot)[0], {})
            key = (head.get("CPOwners", ""), head.get("MatchTime", ""))
            # Passive income is paid on the cached counts; they must track the real owners.
            owners = [int(x) for x in _floats(key[0])]
            cached = [int(head.get("CPCount0", 0) or 0), int(head.get("CPCount1", 0) or 0)]
            if cached != [owners.count(0), owners.count(1)]:
                cp_mismatch.add(ei)
            if key != last_owner_key[ei]:
                event = "owner_change" if key[0] != last_owner_key[ei][0] else "tick"
                last_owner_key[ei] = key
                log_ownership(ei, head, event)

    if writer:
        writer.flush()
    return [episodes[ei] for ei in sorted(episodes)]


# ── policies ─────────────────────────────────────────────────────────────────

def load_policy_fn(checkpoint_dir: str):
    """Deterministic per-role forward pass. Stops if any role is not a cleanly loaded Self+Cross model."""
    import torch
    # One observation per forward pass: intra-op threads only add contention. On a shared machine the
    # default pool stalled the evaluator for seconds per step, long enough for Schola to time out.
    torch.set_num_threads(1)
    train_dir = os.path.join(spec.REPO_ROOT, "DE_Training", "training")
    probe_dir = os.path.join(spec.REPO_ROOT, "experiments", "project1_attention_probe")
    for d in (train_dir, probe_dir):
        if d not in sys.path:
            sys.path.insert(0, d)
    from ckpt_loader import load_role_policies
    from policy import EntityCentricPolicy, EntityCentricPolicy_NoSelfAttn

    loaded = load_role_policies(checkpoint_dir)
    models = {}
    for role in ROLES:
        if role not in loaded:
            raise SpecError(f"checkpoint has no policy for role {role}")
        model, sd = loaded[role]
        if isinstance(model, EntityCentricPolicy_NoSelfAttn) or not isinstance(model, EntityCentricPolicy):
            raise SpecError(f"{role}: checkpoint is not the Self+Cross architecture")
        missing, unexpected = model.load_state_dict(sd, strict=False)
        missing = [k for k in missing if not k.endswith("log_std")]
        unexpected = [k for k in unexpected if not k.endswith("log_std")]
        if missing or unexpected:
            raise SpecError(f"{role}: inference keys missing={missing} unexpected={unexpected}")
        model.eval()
        models[role] = model

    @torch.no_grad()
    def policy_fn(role: str, obs226: np.ndarray) -> np.ndarray:
        x = torch.from_numpy(obs226).float().unsqueeze(0)
        return models[role](x).squeeze(0).numpy().astype(np.float32)

    return policy_fn


# ── manifest ─────────────────────────────────────────────────────────────────

def _git(*args) -> str:
    try:
        return subprocess.check_output(["git", *args], cwd=spec.REPO_ROOT, text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:
        return ""


CODE_PATHS = (
    "Source", "Plugins/DynamicEQS/Source", "Content/Game", "Config", "DE_Training/training",
    "experiments/project1_fixed_vs_dynamic/run_eval.py", "experiments/project1_fixed_vs_dynamic/spec.py",
)


def write_manifest(out_dir: str, args, design: dict, schedule_path: str, checkpoint_dir: str,
                   mean: Optional[dict]):
    os.makedirs(out_dir, exist_ok=True)     # the manifest is written before the first RunWriter exists
    path = os.path.join(out_dir, "manifest.json")
    manifest = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            manifest = json.load(f)
    ckpt_sha = spec.sha256_tree(os.path.join(checkpoint_dir, "policies"))
    # What the matches depend on, as git object ids at HEAD. The commit id itself is not fixed:
    # committing results or documents between stages must not force a new run directory.
    code = {p: _git("rev-parse", f"HEAD:{p}") for p in CODE_PATHS}
    fixed = {
        "code": code,
        "design_sha256": design["_sha256"],
        "schedule_sha256": spec.sha256_file(schedule_path),
        "checkpoint": os.path.relpath(checkpoint_dir, spec.REPO_ROOT).replace(os.sep, "/"),
        "checkpoint_sha256": ckpt_sha,
        "map": design.get("map"),
        "weight_order": list(spec.WEIGHT_ORDER),
        "manual": design["manual"],
    }
    for key, value in fixed.items():
        if key in manifest and manifest[key] != value:
            raise SpecError(f"{out_dir} was started with a different {key}; use a new --out directory")
    manifest.update(fixed)
    head, dirty = _git("rev-parse", "HEAD"), bool(_git("status", "--short"))
    manifest.setdefault("git_head", head)          # commit the run started on
    manifest["git_dirty"] = bool(manifest.get("git_dirty")) or dirty
    if mean is not None:
        manifest["mean_sha256"] = mean["_sha256"]
        manifest["mean"] = mean["mean"]
    manifest.setdefault("sessions", []).append({
        "started": datetime.now().isoformat(timespec="seconds"),
        "stage": args.stage, "batches": args.batches, "host_port": f"{args.host}:{args.port}",
        "git_head": head, "git_dirty": dirty,
    })
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    return ckpt_sha


# ── self-test: the first implementation unit of the improvement plan ─────────

def selftest(env, brows: List[Row], policy_fn, manual) -> None:
    """Send the same reset configuration twice and compare; then play it once and check the ends."""
    print(f"[selftest] slot→UE env map: {env._slot_to_ue5}")
    first = {}
    for attempt in (1, 2):
        obs, info = reset_batch(env, brows)
        for r in brows:
            rec = read_initial_state(env, r, obs, info)
            if attempt == 1:
                first[r.pair_id] = rec
            else:
                diffs = compare_initial(first[r.pair_id], rec)
                if diffs:
                    raise ProtocolError(f"[selftest] {r.pair_id}: two identical resets differ: " + "; ".join(diffs[:6]))
        print(f"[selftest] reset {attempt}: all {len(brows)} initial states verified")
    eps = run_batch(env, brows, policy_fn, manual, None, None, dict(first))
    bad = [e for e in eps if not e["valid"]]
    for e in eps:
        print(f"[selftest] env{e['ue_env_id']} {e['end_reason'] or e['invalid_reason']:16s} "
              f"score {e['score0']}:{e['score1']} t={e['match_time']} spurious={e['spurious_terms']}")
    if bad:
        raise ProtocolError(f"[selftest] {len(bad)} match(es) did not end cleanly")
    print("[selftest] PASS")


# ── main ─────────────────────────────────────────────────────────────────────

def parse_batches(text: Optional[str]) -> Optional[set]:
    if not text:
        return None
    out = set()
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.update(range(int(a), int(b) + 1))
        else:
            out.add(int(part))
    return out


def main(argv=None):
    # Redirected output uses the ANSI code page on Windows; not every wrapper log line is encodable there.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=spec.STAGES)
    ap.add_argument("--batches", help="e.g. 4-7 or 16,17,18 (default: every batch of the stage)")
    ap.add_argument("--out", help="run directory (required unless --selftest)")
    ap.add_argument("--mean", help="mean.json (default: <out>/mean.json)")
    ap.add_argument("--design", default=spec.DEFAULT_DESIGN)
    ap.add_argument("--schedule", default=spec.DEFAULT_SCHEDULE)
    ap.add_argument("--checkpoint", help="default: design.json's checkpoint")
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=50051)
    ap.add_argument("--rerun", action="store_true", help="re-run batches already recorded as complete")
    ap.add_argument("--rpc-timeout", type=float, default=120.0,
                    help="seconds to wait for the engine on each reset/step before stopping (default 120)")
    ap.add_argument("--selftest", action="store_true", help="reset twice, compare, play one batch; writes nothing")
    args = ap.parse_args(argv)

    design = spec.load_design(args.design)
    rows = spec.load_schedule(args.schedule)
    batches = spec.by_batch(rows)
    checkpoint_dir = os.path.abspath(args.checkpoint or os.path.join(spec.REPO_ROOT, design["checkpoint"]))
    manual = design["manual_vectors"]

    if not args.selftest and not (args.stage and args.out):
        ap.error("--stage and --out are required (or use --selftest)")

    policy_fn = load_policy_fn(checkpoint_dir)

    train_dir = os.path.join(spec.REPO_ROOT, "DE_Training", "training")
    if train_dir not in sys.path:
        sys.path.insert(0, train_dir)
    from env_wrapper import DEEntityCentricEnv

    def connect():
        env = DEEntityCentricEnv(
            host=args.host, port=args.port, num_envs=spec.ENVS_PER_BATCH,
            agents_per_env=AGENTS_PER_TEAM, strict_eval=True, rpc_timeout=args.rpc_timeout,
            post_reset_delay=float(os.environ.get("POST_RESET_DELAY", "4.0")),
        )
        if env.num_envs != spec.ENVS_PER_BATCH:
            raise ProtocolError(f"UE exposes {env.num_envs} environments, the schedule needs {spec.ENVS_PER_BATCH}")
        return env

    if args.selftest:
        env = connect()
        try:
            selftest(env, batches[1], policy_fn, manual)
        finally:
            env.close()
        return 0

    todo = [b for b, brows in batches.items() if brows[0].stage == args.stage]
    wanted = parse_batches(args.batches)
    if wanted is not None:
        outside = wanted - set(todo)
        if outside:
            ap.error(f"batches {sorted(outside)} are not in stage {args.stage}")
        todo = [b for b in todo if b in wanted]

    mean_vectors, mean = None, None
    needs_mean = any(batches[b][0].arm == "mean" for b in todo)
    ckpt_sha = spec.sha256_tree(os.path.join(checkpoint_dir, "policies"))
    if needs_mean:
        mean_path = args.mean or os.path.join(args.out, "mean.json")
        if not os.path.exists(mean_path):
            ap.error(f"{mean_path} not found — run the calibration stage and make_mean.py first")
        mean = spec.load_mean(mean_path, checkpoint_sha=ckpt_sha,
                              calibration_seeds_sha=spec.calibration_seeds_sha(rows))
        mean_vectors = mean["mean_vectors"]

    write_manifest(args.out, args, design, args.schedule, checkpoint_dir, mean)
    done = set() if args.rerun else completed_batches(args.out)
    reference = load_initials(args.out)
    writer = RunWriter(args.out)
    env = connect()
    void_blocks = set()
    t0 = time.time()
    try:
        for b in todo:
            brows = batches[b]
            if b in done:
                print(f"[batch {b}] already complete — skipping")
                continue
            print(f"[batch {b}] stage={brows[0].stage} block={brows[0].block} arm={brows[0].arm} "
                  f"phase={brows[0].role_phase}")
            eps = run_batch(env, brows, policy_fn, manual, mean_vectors, writer, reference)
            bad = [e for e in eps if not e["valid"]]
            margins = [e["blue_margin"] for e in eps]
            print(f"[batch {b}] done in {time.time() - t0:.0f}s total — blue margin mean "
                  f"{np.mean(margins):+.1f}, invalid {len(bad)}")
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
