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

**Status: the experiment has not been run.** This folder contains the evaluator,
the analysis and their offline tests. There are no results here yet.

## Requirements

- A UE build of this repository **that includes the eval changes** (reset options,
  terminal snapshot, per-step eval info). An older build is detected and refused:
  the first reset fails with "engine did not enter EvalMode".
- The map from `design.json`, running headless with **8 environments**, Red as the
  scripted opponent (`bUseScriptedOpponent=true`, team 0), Blue policy-driven.
- The map's mesh pack, `Content/ModularSciFi`. It is git-ignored, so a fresh
  clone does not have it. Without it the map still loads, but there is no floor:
  agents fall, every EQS query fails and the matches mean nothing. The evaluator
  stops with "no floor collision" as soon as a Blue agent drops 500 uu below its
  start height. Do not save the map from a checkout that lacks the pack — the
  mesh references are stripped from the file.
- Python with `torch`, `numpy`, `gymnasium` and the Schola 2.0.1 Python package,
  in an environment that can load the checkpoint in `design.json`. If the pickle
  does not load in your Python version, extract plain state dicts first with
  `../project1_unreal_evaluation/extract_weights.py`.

## Running

[Crosscourt 5v5](../../tools/arena/README.md) is a separate arena. The frozen
`design.json` and the evaluator's manifest identify `Training_Basic2`. Do not
report Crosscourt games under that design.

```
python run_eval.py --selftest                      # 1. engine contract check, writes nothing
python run_eval.py --stage calibration --out runs/r1
python make_mean.py --run runs/r1                  # 2. M vectors → runs/r1/mean.json
python run_eval.py --stage pilot --out runs/r1     # 3. repeatability (H run twice)
python run_eval.py --stage test  --out runs/r1     # 4. 432 matches
python analyze.py --run runs/r1                    # 5. analysis.json / analysis.md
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
  measures how large that is.
- The cover context searches the whole world for `Cover` actors, including
  other arenas. It is the same for all arms.
