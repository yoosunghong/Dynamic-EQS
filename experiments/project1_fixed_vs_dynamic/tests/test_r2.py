"""
Offline tests for the r2 experiment (dynamic vs the best of five fixed
candidates): design, schedule, selection rule, evaluator loop, analysis.

  python -m pytest experiments/project1_fixed_vs_dynamic/tests -q
"""

import dataclasses
import json
import os

import numpy as np
import pytest

from test_fixed_vs_dynamic import make_env, policy_fn, read_csv  # also sets sys.path

import analyze_r2  # noqa: E402
import make_schedule_r2  # noqa: E402
import run_eval  # noqa: E402
import select_fixed  # noqa: E402
import spec  # noqa: E402
import spec_r2  # noqa: E402


@pytest.fixture(scope="module")
def rows():
    return spec_r2.load_schedule()


@pytest.fixture(scope="module")
def design():
    return spec_r2.load_design()


def test_schedule_file_is_what_the_generator_writes(rows):
    assert rows == make_schedule_r2.build()


def test_schedule_matches_the_plan(rows):
    assert sum(r.stage == "dev" for r in rows) == 240
    assert sum(r.stage == "test" for r in rows) == 288
    assert len(spec.by_batch(rows)) == 66
    for c in spec_r2.CANDIDATES:
        assert sum(r.arm == c for r in rows) == 48
    for arm in spec_r2.TEST_ARMS:
        assert sum(r.arm == arm for r in rows) == 144
    assert len({r.block for r in rows if r.stage == "test"}) == 18
    # dev and test never share an initial condition
    assert not {r.pair_id for r in rows if r.stage == "dev"} & {r.pair_id for r in rows if r.stage == "test"}


def test_no_seed_or_pair_id_is_shared_with_r1(rows):
    r1 = spec.load_schedule()
    spec_r2.check_no_seed_overlap(rows, r1)
    assert not {r.pair_id for r in rows} & {r.pair_id for r in r1}
    with pytest.raises(spec.SpecError, match="already used"):
        spec_r2.check_no_seed_overlap(rows, rows[:1])


@pytest.mark.parametrize("mutate, message", [
    (lambda r: dataclasses.replace(r, arm="mean"), "not a dev arm"),
    (lambda r: dataclasses.replace(r, opponent_tier=1), "opponent_tier"),
    (lambda r: dataclasses.replace(r, seed_ue=r.seed_ue + 1), "seed_ue"),
])
def test_schedule_validation_rejects_corruption(rows, mutate, message):
    bad = [mutate(rows[0])] + rows[1:]
    with pytest.raises(spec.SpecError, match=message):
        spec_r2.validate_schedule(bad)


def test_schedule_validation_rejects_unbalanced_orders(rows):
    # swap the arms of the two periods of one test block: 4 dynamic-first, 2 tuned-first
    blk = next(r.block for r in rows if r.stage == "test")
    swap = {"dynamic": "tuned", "tuned": "dynamic"}
    bad = [dataclasses.replace(r, arm=swap[r.arm]) if r.block == blk else r for r in rows]
    with pytest.raises(spec.SpecError, match="arm orders"):
        spec_r2.validate_schedule(bad)


def test_candidates_run_from_h_to_m(design):
    r1 = spec.load_design()
    cv = design["candidate_vectors"]
    spec_r2.check_mean_source(design)
    for role in spec.ROLES:
        assert np.array_equal(cv["f000"][role], r1["manual_vectors"][role])
        assert np.array_equal(cv["f100"][role], np.asarray(design["mean"][role], dtype=np.float32))
        mid = 0.5 * (np.asarray(design["manual"][role]) + np.asarray(design["mean"][role]))
        assert cv["f050"][role] == pytest.approx(mid, abs=1e-6)


def test_choose_sends_the_fixed_arm_and_leaves_r1_arms_alone(design):
    proposed = np.full(7, 0.123, dtype=np.float32)
    fixed = design["candidate_vectors"]
    assert np.array_equal(spec.choose("f025", "support", proposed, None, None, fixed), fixed["f025"]["support"])
    assert spec.choose("dynamic", "support", proposed, None, None, fixed) is proposed
    with pytest.raises(spec.SpecError, match="unknown arm"):
        spec.choose("f025", "support", proposed, None, None)


def _fake_episodes(rows, margin_of):
    return {(r.pair_id, r.arm): {"valid": "1", "invalid_reason": "", "blue_margin": str(margin_of(r)),
                                 "winner": "1" if margin_of(r) > 0 else "0"}
            for r in rows if r.stage == "dev"}


def test_selection_rule(design, rows):
    score = {"f000": -300, "f025": -50, "f050": 40, "f075": 90, "f100": 80}
    sel = spec_r2.select(design, rows, _fake_episodes(rows, lambda r: score[r.arm] + r.ue_env_id))
    assert sel["selected"] == "f075" and sel["t"] == 0.75
    assert sel["candidates"]["f075"]["matches"] == 48
    assert sel["candidates"]["f075"]["blue_margin_mean"] == pytest.approx(93.5)

    tie = spec_r2.select(design, rows, _fake_episodes(rows, lambda r: 10))
    assert tie["selected"] == "f100"                       # ties go to the larger t

    eps = _fake_episodes(rows, lambda r: 10)
    key = next(iter(eps))
    with pytest.raises(spec.SpecError, match="not been played"):
        spec_r2.select(design, rows, {k: v for k, v in eps.items() if k != key})
    eps[key] = dict(eps[key], valid="0", invalid_reason="python_timeout")
    with pytest.raises(spec.SpecError, match="invalid"):       # a bad match is re-run, never dropped
        spec_r2.select(design, rows, eps)


def _play(env, rows, stage, out, fixed):
    writer = run_eval.RunWriter(out)
    reference = run_eval.load_initials(out)
    try:
        for _b, brows in spec.by_batch(rows).items():
            if brows[0].stage == stage:
                run_eval.run_batch(env, brows, policy_fn, None, None, writer, reference, fixed=fixed)
    finally:
        writer.close()


def test_full_r2_pipeline_offline(monkeypatch, rows, design, tmp_path):
    env, _ = make_env(monkeypatch)
    out = str(tmp_path / "r2")

    _play(env, rows, "dev", out, design["candidate_vectors"])
    assert select_fixed.main(["--run", out]) == 0
    sel = spec_r2.load_selected(os.path.join(out, "selected.json"), design)
    table = sel["candidates"]
    assert sel["selected"] == max(table, key=lambda c: (table[c]["blue_margin_mean"], table[c]["t"]))

    _play(env, rows, "test", out, {"tuned": sel["tuned_vectors"]})
    episodes = read_csv(os.path.join(out, "episodes.csv"))
    assert len(episodes) == 528 and all(e["valid"] == "1" for e in episodes)

    # every arm sent what it should, and the engine received it
    for d in read_csv(os.path.join(out, "decisions.csv"))[::41]:
        sent = [float(d[f"sent{i}"]) for i in range(7)]
        assert [float(d[f"recv{i}"]) for i in range(7)] == pytest.approx(sent, abs=1e-5)
        if d["arm"] == "dynamic":
            assert sent == [float(d[f"proposed{i}"]) for i in range(7)]
        elif d["arm"] == "tuned":
            assert sent == pytest.approx(sel["vectors"][d["role"]], abs=1e-5)
        else:
            assert sent == pytest.approx(design["candidate_vectors"][d["arm"]][d["role"]], abs=1e-5)

    result = analyze_r2.run(out, n_boot=2000)
    c = result["test"]["contrasts"][analyze_r2.LABEL]
    assert c["bootstrap"]["n_blocks"] == 18 and not c["excluded_blocks"]
    assert c["bootstrap"]["blocks_per_composition"] == {0: 6, 1: 6, 2: 6}
    assert set(result["test"]["arms"]) == {"dynamic", "tuned"}
    assert "selected" in analyze_r2.to_markdown(result)

    # once a test match exists the selection cannot be rewritten
    with pytest.raises(spec.SpecError, match="closed"):
        select_fixed.main(["--run", out])

    # a selected.json for another design is refused
    other = dict(design, _sha256="0" * 64)
    with pytest.raises(spec.SpecError, match="different design"):
        spec_r2.load_selected(os.path.join(out, "selected.json"), other)
