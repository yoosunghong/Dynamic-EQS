"""
Offline tests for the fixed-vs-dynamic evaluation: spec/schedule validation,
the wrapper's seeded reset and strict mode, the evaluator loop, mean
calibration and the analysis. No Unreal needed (see fake_schola.py).

  python -m pytest experiments/project1_fixed_vs_dynamic/tests -q
"""

import csv
import dataclasses
import json
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
REPO = os.path.abspath(os.path.join(PKG, "..", ".."))
for p in (HERE, PKG, os.path.join(REPO, "DE_Training", "training")):
    if p not in sys.path:
        sys.path.insert(0, p)

import analyze  # noqa: E402
import env_wrapper  # noqa: E402
import make_mean  # noqa: E402
import run_eval  # noqa: E402
import spec  # noqa: E402
from fake_schola import FakeProtocol, FakeSimulator  # noqa: E402

SHUFFLED = [3, 0, 7, 1, 6, 2, 5, 4]      # slot → UE EnvironmentId, deliberately not identity


@pytest.fixture(scope="module")
def rows():
    return spec.load_schedule()


@pytest.fixture(scope="module")
def design():
    return spec.load_design()


def make_env(monkeypatch, slot_to_ue=SHUFFLED, strict=True, **fake_kwargs):
    proto = FakeProtocol(slot_to_ue, **fake_kwargs)
    monkeypatch.setattr(env_wrapper, "SCHOLA_AVAILABLE", True)
    monkeypatch.setattr(env_wrapper, "gRPCProtocol", lambda url, port: proto, raising=False)
    monkeypatch.setattr(env_wrapper, "UnrealEditor", FakeSimulator, raising=False)
    monkeypatch.setattr(env_wrapper, "AutoresetMode", type("A", (), {"DISABLED": 0}), raising=False)
    env = env_wrapper.DEEntityCentricEnv(num_envs=8, agents_per_env=5, post_reset_delay=0.0,
                                         definition_retry_delay=0.0, strict_eval=strict)
    return env, proto


def policy_fn(role, obs226):
    """Deterministic, state-dependent stand-in for the trained policy."""
    base = {"strike": 0.3, "vanguard": -0.2, "support": 0.6}[role]
    return np.full(7, base, dtype=np.float32) + np.float32(0.1) * np.float32(obs226[143])


# ── schedule and design ──────────────────────────────────────────────────────

def test_schedule_matches_the_plan(rows):
    s = spec.schedule_summary(rows)
    assert s["matches"] == 552 and s["batches"] == 69
    assert s["matches_per_stage"] == {"calibration": 24, "pilot": 96, "test": 432}
    assert s["blocks_per_stage"]["test"] == 18
    test_pairs = {r.pair_id for r in rows if r.stage == "test"}
    assert len(test_pairs) == 144          # 144 complete triples
    for arm in spec.TEST_ARMS:
        assert sum(r.stage == "test" and r.arm == arm for r in rows) == 144


def test_role_phases_give_the_three_compositions():
    counts = [tuple(spec.expected_roles(p).count(r) for r in spec.ROLES) for p in (0, 1, 2)]
    assert counts == [(2, 2, 1), (1, 2, 2), (2, 1, 2)]


def test_manual_vectors_match_scripted_ai_source(design):
    """design.json's H must be the constants in UDEScriptedAIComponent::GetBaseWeights."""
    import re
    src = open(os.path.join(REPO, "Source", "DE", "Private", "Components", "DEScriptedAIComponent.cpp"),
               encoding="utf-8").read()
    body = src[src.index("::GetBaseWeights("):src.index("::ApplyTierModifiers(")]
    for role in spec.ROLES:
        case = body[body.index(f"case EDEClassType::{role.capitalize()}:"):]
        case = case[:case.index("break;")]
        got = [float(re.search(rf"W\.{name}\s*=\s*(-?[\d.]+)f", case).group(1)) for name in spec.WEIGHT_ORDER]
        assert got == pytest.approx(design["manual"][role])


def test_actuator_order_matches_design():
    src = open(os.path.join(REPO, "Source", "DE", "Public", "Types", "DEEQSTypes.h"), encoding="utf-8").read()
    positions = [src.index(name) for name in spec.WEIGHT_ORDER]
    assert positions == sorted(positions)


@pytest.mark.parametrize("mutate, message", [
    (lambda r: dataclasses.replace(r, seed_ue=r.seed_ue + 1), "seed_ue"),
    (lambda r: dataclasses.replace(r, arm="dynamic" if r.arm != "dynamic" else "manual"), "mixed arm"),
    (lambda r: dataclasses.replace(r, role_phase=(r.role_phase + 1) % 3), "mixed role_phase"),
    (lambda r: dataclasses.replace(r, ue_env_id=1, seed_ue=r.seed_sent + 1337), "env ids"),
])
def test_schedule_validation_rejects_corruption(rows, mutate, message):
    bad = list(rows)
    bad[200] = mutate(bad[200])
    with pytest.raises(spec.SpecError, match=message):
        spec.validate_schedule(bad)


def test_schedule_validation_rejects_seed_reuse_across_stages(rows):
    cal = next(r for r in rows if r.stage == "calibration" and r.ue_env_id == 0)
    bad = [dataclasses.replace(r, seed_sent=cal.seed_sent, seed_ue=cal.seed_ue)
           if (r.stage == "test" and r.pair_id == "B07E0") else r for r in rows]
    with pytest.raises(spec.SpecError, match="shared by pairs"):
        spec.validate_schedule(bad)


# ── action contract ──────────────────────────────────────────────────────────

def test_choose_only_substitutes_in_fixed_arms(design):
    manual = design["manual_vectors"]
    mean = {r: np.full(7, 0.05 * (i + 1), dtype=np.float32) for i, r in enumerate(spec.ROLES)}
    proposed = np.linspace(-1, 1, 7).astype(np.float32)
    assert spec.choose("dynamic", "strike", proposed, manual, mean) is proposed
    assert np.array_equal(spec.choose("manual", "support", proposed, manual, mean), manual["support"])
    assert np.array_equal(spec.choose("manual_repeat", "support", proposed, manual, mean), manual["support"])
    assert np.array_equal(spec.choose("mean", "vanguard", proposed, manual, mean), mean["vanguard"])
    with pytest.raises(spec.SpecError):
        spec.choose("mean", "strike", proposed, manual, None)


@pytest.mark.parametrize("vec", [
    np.zeros(7, dtype=np.float64), np.zeros(6, dtype=np.float32), [0.0] * 7,
    np.array([0, 0, 0, np.nan, 0, 0, 0], dtype=np.float32),
    np.array([0, 0, 0, 1.01, 0, 0, 0], dtype=np.float32),
])
def test_validate_vector_rejects(vec):
    with pytest.raises(spec.SpecError):
        spec.validate_vector(vec)


@pytest.mark.parametrize("onehot", [[0, 0, 0], [1, 1, 0], [0.5, 0.5, 0], [0, 0, 2]])
def test_role_onehot_never_defaults(onehot):
    with pytest.raises(spec.SpecError):
        spec.role_from_onehot(onehot)


# ── wrapper: seeded reset through a shuffled slot order ──────────────────────

def test_reset_sends_seeds_and_options_in_slot_order(monkeypatch, rows):
    env, proto = make_env(monkeypatch)
    brows = spec.by_batch(rows)[1]
    run_eval.reset_batch(env, brows)
    seeds, options = proto.reset_calls[-1]
    for slot, ue in enumerate(SHUFFLED):
        row = next(r for r in brows if r.ue_env_id == ue)
        assert seeds[slot] == row.seed_sent
        assert options[slot]["PairId"] == row.pair_id
        assert options[slot] == {"EvalMode": "1", "PairId": row.pair_id,
                                 "RolePhase": str(row.role_phase), "OpponentTier": "3"}


def test_plain_reset_is_unchanged_for_training(monkeypatch):
    env, proto = make_env(monkeypatch, strict=False)
    env.reset()
    assert proto.reset_calls[-1] == (None, None)       # send_reset_msg() with no arguments


def test_reset_data_is_reindexed_to_ue_env_ids(monkeypatch, rows):
    env, _ = make_env(monkeypatch)
    brows = spec.by_batch(rows)[1]
    obs, info = run_eval.reset_batch(env, brows)
    for r in brows:
        rec = run_eval.read_initial_state(env, r, obs, info)
        assert rec["seed_ue"] == r.seed_sent + 1337 * r.ue_env_id
        assert [m["role"] for m in rec["roster"] if m["team"] == 1] == spec.expected_roles(r.role_phase)


def test_same_configuration_twice_gives_same_initial_state(monkeypatch, rows):
    env, _ = make_env(monkeypatch)
    brows = spec.by_batch(rows)[4]
    states = []
    for _ in range(2):
        obs, info = run_eval.reset_batch(env, brows)
        states.append({r.pair_id: run_eval.read_initial_state(env, r, obs, info) for r in brows})
    for pid in states[0]:
        assert run_eval.compare_initial(states[0][pid], states[1][pid]) == []
    # ...and a different seed is detected as a different start.
    other = spec.by_batch(rows)[8]
    obs, info = run_eval.reset_batch(env, other)
    rec = run_eval.read_initial_state(env, other[0], obs, info)
    assert run_eval.compare_initial(states[0][brows[0].pair_id], rec)


def test_seeds_applied_to_the_wrong_env_are_detected(monkeypatch, rows):
    env, _ = make_env(monkeypatch, seed_by_ue_id_bug=True)
    brows = spec.by_batch(rows)[1]
    obs, info = run_eval.reset_batch(env, brows)
    with pytest.raises(run_eval.ProtocolError):
        for r in brows:
            run_eval.read_initial_state(env, r, obs, info)


def test_engine_without_eval_support_is_detected(monkeypatch, rows):
    env, _ = make_env(monkeypatch, ignore_options=True)
    brows = spec.by_batch(rows)[1]
    obs, info = run_eval.reset_batch(env, brows)
    with pytest.raises(run_eval.ProtocolError, match="EvalMode"):
        run_eval.read_initial_state(env, brows[0], obs, info)


def test_unknown_env_id_in_reset_is_rejected(monkeypatch):
    env, _ = make_env(monkeypatch)
    with pytest.raises(ValueError, match="unknown UE5 env id"):
        env.reset(options={"env_seeds": {99: 1}})


# ── wrapper: strict mode ─────────────────────────────────────────────────────

def _actions(env, value=0.0, dtype=np.float32):
    return {aid: np.full(7, value, dtype=dtype) for aid in env._agent_ids}


def test_strict_mode_rejects_bad_actions(monkeypatch, rows):
    env, _ = make_env(monkeypatch)
    run_eval.reset_batch(env, spec.by_batch(rows)[1])
    for bad in (_actions(env, 0.0, np.float64), _actions(env, 1.5), _actions(env, np.nan)):
        with pytest.raises(ValueError, match="strict_eval"):
            env.step(bad)


def test_non_strict_mode_keeps_training_behaviour(monkeypatch):
    env, _ = make_env(monkeypatch, strict=False)
    env.reset()
    obs, *_ = env.step(_actions(env, 1.5))             # clipped, not rejected
    assert len(obs) == 40


def test_strict_mode_rejects_short_observation(monkeypatch, rows):
    env, _ = make_env(monkeypatch, short_obs_agent="env2_agent1")
    with pytest.raises(RuntimeError, match="length 200"):
        run_eval.reset_batch(env, spec.by_batch(rows)[1])


def test_schola_term_without_match_end_is_not_an_episode_end(monkeypatch, rows):
    """WinnerTeamID is present every step; in strict mode it must not confirm an end."""
    env, _ = make_env(monkeypatch, spurious_term_env=5)
    run_eval.reset_batch(env, spec.by_batch(rows)[1])
    env.step(_actions(env))
    env.step(_actions(env))                              # fake fires term for env 5 here
    assert 5 not in env._completed_envs
    assert env.spurious_terms == {5: 1}

    loose, _ = make_env(monkeypatch, strict=False, spurious_term_env=5)
    loose.reset()
    loose.step(_actions(loose))
    loose.step(_actions(loose))
    assert 5 in loose._completed_envs                    # the pre-existing (training) behaviour


# ── evaluator loop, mean calibration, analysis ───────────────────────────────

def run_stage(env, rows, stage, out, manual, mean=None, only_batches=None):
    writer = run_eval.RunWriter(out)
    reference = run_eval.load_initials(out)
    episodes = []
    try:
        for b, brows in spec.by_batch(rows).items():
            if brows[0].stage != stage or (only_batches and b not in only_batches):
                continue
            episodes += run_eval.run_batch(env, brows, policy_fn, manual, mean, writer, reference)
    finally:
        writer.close()
    return episodes


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_full_pipeline_offline(monkeypatch, rows, design, tmp_path):
    env, _ = make_env(monkeypatch)
    out = str(tmp_path / "run")
    manual = design["manual_vectors"]

    # calibration → mean.json
    eps = run_stage(env, rows, "calibration", out, manual)
    assert len(eps) == 24 and all(e["valid"] for e in eps)
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump({"checkpoint_sha256": {"x": "y"}}, f)
    assert make_mean.main(["--run", out]) == 0
    mean = spec.load_mean(os.path.join(out, "mean.json"), checkpoint_sha={"x": "y"},
                          calibration_seeds_sha=spec.calibration_seeds_sha(rows))
    assert all(mean["n_episodes"][r] == 24 for r in spec.ROLES)
    with pytest.raises(spec.SpecError, match="different checkpoint"):
        spec.load_mean(os.path.join(out, "mean.json"), checkpoint_sha={"x": "other"})

    # the mean is the equal-weight average of per-match means of the sent vectors
    dec = read_csv(os.path.join(out, "decisions.csv"))
    per_match = {}
    for d in dec:
        if d["role"] == "strike" and d["query_ran"] == "1":
            per_match.setdefault(d["pair_id"], []).append(float(d["sent0"]))
    want = np.mean([np.mean(v) for v in per_match.values()])
    assert mean["mean"]["strike"][0] == pytest.approx(want, abs=1e-5)

    # pilot + test
    run_stage(env, rows, "pilot", out, manual, mean["mean_vectors"])
    run_stage(env, rows, "test", out, manual, mean["mean_vectors"])
    episodes = read_csv(os.path.join(out, "episodes.csv"))
    assert len(episodes) == 552 and all(e["valid"] == "1" for e in episodes)

    # terminal snapshot: score = kill + capture + hold, margin from Blue's side
    for e in episodes:
        assert int(e["score1"]) == int(e["kill1"]) + int(e["capture1"]) + int(e["hold1"])
        assert int(e["blue_margin"]) == int(e["score1"]) - int(e["score0"])
        assert e["end_reason"] == "Timeout"

    # what was sent: fixed arms send the constant, dynamic sends the proposal; engine received it
    dec = read_csv(os.path.join(out, "decisions.csv"))
    for d in dec[::37]:
        sent = [float(d[f"sent{i}"]) for i in range(7)]
        proposed = [float(d[f"proposed{i}"]) for i in range(7)]
        recv = [float(d[f"recv{i}"]) for i in range(7)]
        assert recv == pytest.approx(sent, abs=1e-5)
        if d["arm"] == "dynamic":
            assert sent == proposed
        elif d["arm"] in ("manual", "manual_repeat"):
            assert sent == pytest.approx(design["manual"][d["role"]], abs=1e-6)
        else:
            assert sent == pytest.approx(mean["mean"][d["role"]], abs=1e-5)

    # the terminal step is logged (the old evaluator dropped it)
    last = {}
    for d in dec:
        key = (d["batch"], d["ue_env_id"])
        last[key] = max(last.get(key, 0), int(d["step"]))
    for e in episodes:
        assert last[(e["batch"], e["ue_env_id"])] == int(e["steps"])

    own = read_csv(os.path.join(out, "ownership.csv"))
    assert {"reset", "owner_change", "tick", "end"} <= {o["event"] for o in own}

    # analysis
    result = analyze.analyze(out, n_boot=2000)
    for label in ("D-M (primary)", "D-H (secondary)"):
        c = result["test"]["contrasts"][label]
        assert c["bootstrap"]["n_blocks"] == 18 and not c["excluded_blocks"]
        assert c["bootstrap"]["blocks_per_composition"] == {0: 6, 1: 6, 2: 6}
        lo, hi = c["bootstrap"]["ci95"]
        assert lo <= c["bootstrap"]["estimate"] <= hi
    # identical H vectors on identical starts are identical in the deterministic fake
    assert result["pilot"]["h_repeat"]["mean_abs_margin_diff"] == 0.0
    assert result["pilot"]["h_repeat"]["pairs"] == 24
    assert "D-M (primary)" in analyze.to_markdown(result)

    # resume bookkeeping
    assert run_eval.completed_batches(out) == set(range(1, 70))


def test_agents_falling_through_the_map_stop_the_batch(monkeypatch, rows, design, tmp_path):
    # Seen on a checkout without the map's mesh pack: no floor, every agent falls,
    # every EQS query fails, and the run would otherwise play out worthless matches.
    env, _ = make_env(monkeypatch, no_floor=True)
    manual = design["manual_vectors"]
    with pytest.raises(run_eval.ProtocolError, match="no floor collision"):
        run_stage(env, rows, "calibration", str(tmp_path / "run"), manual, only_batches={1})


class _Stub:
    """Stands in for Schola's GymServiceStub: fails like gRPC does when a deadline passes."""

    def __init__(self):
        self.timeouts = []

    def UpdateState(self, request, timeout=None):
        self.timeouts.append(timeout)
        if request == "hang":
            class Deadline(Exception):
                def code(self):
                    return type("C", (), {"name": "DEADLINE_EXCEEDED"})()
            raise Deadline()
        if request == "down":
            class Down(Exception):
                def code(self):
                    return type("C", (), {"name": "UNAVAILABLE"})()
            raise Down()
        return "state"


def test_engine_that_stops_answering_raises_instead_of_blocking():
    # Seen for real: Schola marked the connector as timed out, stopped stepping,
    # and the evaluator sat in UpdateState for seven hours.
    stub = _Stub()
    env_wrapper.bound_rpc(stub, 120.0)
    assert stub.UpdateState("step") == "state"
    assert stub.timeouts == [120.0]
    with pytest.raises(env_wrapper.EngineTimeout, match="did not answer within 120s"):
        stub.UpdateState("hang")
    with pytest.raises(Exception) as other:          # other gRPC failures pass through untouched
        stub.UpdateState("down")
    assert not isinstance(other.value, env_wrapper.EngineTimeout)


def test_deadline_is_opt_in(monkeypatch):
    # Training connects without rpc_timeout and must keep Schola's own call behaviour.
    proto = FakeProtocol(SHUFFLED)
    proto.gym_stub = _Stub()
    plain = proto.gym_stub.UpdateState
    monkeypatch.setattr(env_wrapper, "SCHOLA_AVAILABLE", True)
    monkeypatch.setattr(env_wrapper, "gRPCProtocol", lambda url, port: proto, raising=False)
    monkeypatch.setattr(env_wrapper, "UnrealEditor", FakeSimulator, raising=False)
    monkeypatch.setattr(env_wrapper, "AutoresetMode", type("A", (), {"DISABLED": 0}), raising=False)
    kw = dict(num_envs=8, agents_per_env=5, post_reset_delay=0.0, definition_retry_delay=0.0)
    env_wrapper.DEEntityCentricEnv(**kw)
    assert proto.gym_stub.UpdateState == plain
    env_wrapper.DEEntityCentricEnv(rpc_timeout=30.0, strict_eval=True, **kw)
    proto.gym_stub.UpdateState("step")
    assert proto.gym_stub.timeouts == [30.0]


def test_bootstrap_recovers_a_known_effect():
    rng = np.random.default_rng(0)
    blocks = [{"block": i, "role_phase": i % 3, "mean": 10.0 + rng.normal(0, 1)} for i in range(18)]
    b = analyze.stratified_bootstrap(blocks, n_boot=4000)
    assert b["ci95"][0] < 10.0 < b["ci95"][1]
    assert b["ci95"][1] - b["ci95"][0] < 2.0
    assert b["estimate"] == pytest.approx(np.mean([blk["mean"] for blk in blocks]))


def test_block_with_an_invalid_match_is_excluded_whole(rows):
    episodes = {}
    for r in rows:
        if r.stage == "test":
            episodes[(r.pair_id, r.arm)] = {"valid": "1", "invalid_reason": "", "blue_margin": "5",
                                            "winner": "1", "hold0": "0", "hold1": "0"}
    episodes[("B07E3", "mean")]["valid"] = "0"
    episodes[("B07E3", "mean")]["invalid_reason"] = "python_timeout"
    blocks, problems = analyze.block_differences(episodes, rows, "test", "dynamic", "mean")
    assert len(blocks) == 17 and [p["block"] for p in problems] == [7]
    blocks, problems = analyze.block_differences(episodes, rows, "test", "dynamic", "manual")
    assert len(blocks) == 18 and not problems
