# Fixed vs dynamic EQS weights

Runs the paired experiment specified in [docs/improvement](../../docs/improvement/README.md):
does letting the policy change the 7 EQS weights per state beat sending one
fixed vector per role?

| Arm | Vector sent every step |
|---|---|
| H · `manual` | Per-role constants from `UDEScriptedAIComponent::GetBaseWeights` (`design.json`) |
| M · `mean` | Per-role mean of the dynamic policy's own outputs (`mean.json`, from calibration) |
| D · `dynamic` | Deterministic output of the Self+Cross checkpoint |

Primary result: **D − M** in end-of-match Blue score margin, paired by `pair_id`.
Secondary: D − H.

**Status: run once, complete (2026-12-20, `runs/r1`).** 552 matches
(calibration 24, pilot 96, test 432), all valid. Test stage, 18 blocks:

| Contrast | Estimate | 95% interval |
|---|---:|---:|
| D − M (primary) | +65.9 | [+19.5, +115.0] |
| D − H (secondary) | +438.9 | [+399.2, +481.2] |

[analysis.md](runs/r1/analysis.md) · [analysis.json](runs/r1/analysis.json) ·
[block_differences.svg](runs/r1/block_differences.svg) ·
[episodes.csv](runs/r1/episodes.csv) · [mean.json](runs/r1/mean.json) ·
[manifest.json](runs/r1/manifest.json). Interpretation and scope are in
[docs/improvement](../../docs/improvement/README.md) (step 7). `runs/r1` is
closed: do not add matches to it or change the analysis. The step logs
(`decisions.csv`, `initial.jsonl`, `ownership.csv`) are not in git.

## Second experiment (r2): dynamic vs the best fixed candidate

**Status (2026-12-21): done, 528/528 matches valid (code at `31cb3cd5`).** Dev stage, mean Blue margin per candidate (48 matches each): f000 −303.6, f025 −278.0, f050 −170.1, f075 −53.5, f100 +136.8; the rule selected **f100 (= M)**. Test stage (288 matches): dynamic +110.1, selected fixed +86.9. **Primary contrast D − fixed = +23.3, 95% interval [−11.3, +55.7], 18 blocks.** The interval contains zero, so by the pre-registered reading this experiment does not separate the dynamic policy from the selected fixed vector. Because the selected vector is M, this is the r1 D − M contrast (+65.9 [+19.5, +115.0]) on new seeds, and it did not reproduce r1's lower bound. No pooled estimate is reported (not pre-registered). Results: [runs/r2/analysis.md](runs/r2/analysis.md).

r1 compared D with H and with M, the policy's own mean. r2 asks whether D also
beats a fixed vector that was picked for performance. Spec:
[design_r2.json](../../docs/improvement/design_r2.json),
[schedule_r2.csv](../../docs/improvement/schedule_r2.csv) (written by
`make_schedule_r2.py`).

| Stage | Arms | Matches |
|---|---|---:|
| dev | `f000` `f025` `f050` `f075` `f100`: per role `(1 − t)·H + t·M`, t = 0 … 1 | 240 |
| test | `dynamic`, `tuned` (the candidate fixed after dev) | 288 |

The candidate with the highest mean Blue margin over its 48 dev matches is
fixed (`select_fixed.py` → `selected.json`; ties go to the larger t; all 240
dev matches must be valid). The test stage uses seeds no other match used.
Primary result: **D − tuned**, analysed exactly as r1 (block means, bootstrap
stratified by role composition, 10,000 replicates). The engine code is the
same as r1. The five candidates lie on the line from H to M, so the result
does not cover every possible fixed vector.

```
python run_eval.py --selftest
python run_r2.py --stage dev  --out runs/r2     # 240 matches
python select_fixed.py --run runs/r2            # fixes the candidate
python run_r2.py --stage test --out runs/r2     # 288 matches
python analyze_r2.py --run runs/r2
python plot_r2.py --run runs/r2                 # block_differences.svg, example_weights.svg, examples.json
```

`plot_r2.py` adds no analysis. The example match is the test pair whose D − fixed
difference is closest to the median of the 144 pairs (rule and picks in
`examples.json`); the weight figure needs `decisions.csv`, which is not in git.

Inference cost (`python diagnostics/inference_cost.py`, offline): one forward pass
is 1.5–1.8 ms on one CPU thread, about 8.2 ms for a team of five per step. A fixed
arm needs none. Numbers are in `diagnostics/inference_cost.json`.

## Requirements

- A UE build of this repository **that includes the eval changes** (reset options,
  terminal snapshot, per-step eval info). An older build is detected and refused:
  the first reset fails with "engine did not enter EvalMode".
- The map from `design.json`, running headless with **8 environments**, Red as the
  scripted opponent (`bUseScriptedOpponent=true`, team 0), Blue policy-driven.
- The map is `Crosscourt_5v5` (see [tools/arena](../../tools/arena/README.md)); all of
  its meshes are in the repository. The project's startup map is still
  `Training_Basic2`, which has no floor on a checkout without the git-ignored
  `Content/ModularSciFi` pack, so pass the map path explicitly when launching.
  The evaluator stops with "no floor collision" if a Blue agent drops 500 uu
  below its start height.
- Every reset and step call has a deadline (`--rpc-timeout`, default 120 s). If the
  engine stops answering, the run stops with `EngineTimeout` instead of waiting forever.
- A machine that is not busy. Policy inference runs on one torch thread; if the
  evaluator stalls for about a minute Schola times out and stops stepping.
- Python with `torch`, `numpy`, `gymnasium` and the Schola 2.0.1 Python package,
  in an environment that can load the checkpoint in `design.json`. If the pickle
  does not load in your Python version, extract plain state dicts first with
  `../project1_unreal_evaluation/extract_weights.py`.

## Diagnostics

Launching the engine with `-EQSAxisProbe` writes `Saved/EQSAxisProbe.csv`: for the ten agents of
environment 0, at five match times, each weight axis is set to −1 and +1 alone and every candidate's
score is compared with the all-zero vector. It also logs which cover points each environment's
agents are given (`[CoverProbe]`). `diagnostics/eqs_axis_probe.csv` is one such run, taken during a
`--selftest` match; `diagnostics/axis_probe_summary.py` summarises it. Normal runs are unaffected.

## Running

`design.json` names `Crosscourt_5v5` (changed from `Training_Basic2` on 2026-12-20,
before any calibration, pilot or test match). The checkpoint was trained on
`Training_Basic2`, so results are a comparison on a map the policy did not train on.

```
python run_eval.py --selftest                      # 1. engine contract check, writes nothing
python run_eval.py --stage calibration --out runs/r1
python make_mean.py --run runs/r1                  # 2. M vectors → runs/r1/mean.json
python run_eval.py --stage pilot --out runs/r1     # 3. repeatability (H run twice)
python run_eval.py --stage test  --out runs/r1     # 4. 432 matches
python analyze.py --run runs/r1                    # 5. analysis.json / analysis.md
python plot_blocks.py --run runs/r1                # 6. block_differences.svg (draws analysis.json only)
```

Freeze the analysis before step 4. A run directory is tied to one checkpoint,
design and schedule (hashes in `manifest.json`); changing any of them needs a
new `--out`.

`--selftest` sends the same seeded configuration twice, compares the two
initial states of all 8 environments, then plays one batch and checks that
every match ends on the engine's own end condition. Do not start the stages
until it passes.

Runs can be resumed: batches already recorded as complete are skipped. If a
batch has an invalid match, the evaluator names the block; re-run every batch
of that block (`--batches a-b --rerun`). Low scores, EQS failures and real
draws are not reasons to exclude a match.

## What makes a match invalid

| Reason | Meaning |
|---|---|
| `python_timeout` | Python cut the match off; the engine never ended it |
| `ended_without_MatchEnded` | Episode closed without the engine's `MatchEnded` flag |
| `cp_count_mismatch` | Cached per-team point counts (what passive income is paid on) disagreed with the real owners |
| `score_breakdown_mismatch` | Final score ≠ kill + capture + hold points |

A reset that does not match the schedule (seed, role phase, opponent tier,
roles, scripted flags, or a start that differs from the pair's first arm by
more than 1 cm / 0.1°) aborts the run instead of producing a row.

## Outputs

| File | Content |
|---|---|
| `manifest.json` | git head, hashes of design / schedule / checkpoint / mean, session log |
| `initial.jsonl` | Verified post-reset state per match: seeds, roles, both teams' spawn state, point owners, score rules |
| `episodes.csv` | One row per match: validity, end reason, winner, scores, kill / capture / hold points, match time |
| `decisions.csv` | One row per agent step: proposed / sent / received weights, whether a query ran and succeeded, fallback, move result, assigned and nearest base |
| `ownership.csv` | Point owners, cached counts and hold points at each owner change and each match-second |

`runs/` is git-ignored; commit `manifest.json`, `mean.json`, `episodes.csv` and
the analysis, not the step logs.

## Analysis

Per pair the difference is taken first, the 8 differences of a block are
averaged, and the 18 blocks are the resampling unit: within each of the three
role compositions the 6 blocks are resampled with replacement, the composition
means are weighted equally, and the 2.5 / 97.5 percentiles of 10,000 replicates
form the interval. A block with any missing or invalid match is left out whole
and listed. Team steps are never used as a sample size.

## Tests

```
python -m pytest experiments/project1_fixed_vs_dynamic/tests -q
```

These run without Unreal. `tests/fake_schola.py` stands in for Schola and for
the engine's side of the contract, with a protocol slot order that differs from
the UE environment ids. They cover the Python side only; the engine side is
what `--selftest` is for.

## Not controlled yet

- Combat randomness (shot spread, damage roll, EQS fallback direction, scripted
  AI tick stagger) still uses the global random stream, so the same seed fixes
  the start but not the trajectory. The pilot's H-vs-H-repeat comparison
  measured it: mean |margin difference| 183.6 points, same winner in 21 of 24.
- `EnemyVisibility` barely changes EQS scores, and `CombatRange` only acts
  when an enemy is perceived (see Diagnostics). It is the same for all arms.
