"""
Writes docs/improvement/schedule_r2.csv. Deterministic: no random numbers.

  dev   6 blocks (2 per role phase) x 5 candidates x 8 envs = 240 matches
        block a of a phase uses the candidate order rotated by the phase,
        block b the reverse, so every candidate has the same mean position.
  test  18 blocks (6 per role phase) x 2 arms x 8 envs = 288 matches
        each phase runs dynamic-first three times and tuned-first three times.

Seeds start at 2,000,000 and are checked against the r1 schedule.

  python make_schedule_r2.py
"""

from __future__ import annotations

import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import spec  # noqa: E402
import spec_r2  # noqa: E402

SEED_BASE = 2_000_000


def build():
    rows, batch, block = [], 0, 0

    def add_block(stage, phase, order):
        nonlocal batch, block
        block += 1
        for period, arm in enumerate(order, start=1):
            batch += 1
            for env in range(spec.ENVS_PER_BATCH):
                seed = SEED_BASE + block * 10_000 + env
                rows.append(spec.Row(
                    stage=stage, batch=batch, block=block, period=period, arm=arm,
                    pair_id=f"R2B{block:02d}E{env}", ue_env_id=env, role_phase=phase,
                    seed_sent=seed, seed_ue=seed + spec.SEED_ENV_STRIDE * env,
                    opponent_tier=3, blue_team=spec.BLUE_TEAM))

    base = list(spec_r2.CANDIDATES)
    for rep in range(spec_r2.DEV_BLOCKS_PER_PHASE):
        for phase in (0, 1, 2):
            order = base[phase:] + base[:phase]
            add_block("dev", phase, order if rep == 0 else order[::-1])
    for rep in range(spec_r2.TEST_BLOCKS_PER_PHASE):
        for phase in (0, 1, 2):
            order = spec_r2.TEST_ARMS if (rep + phase) % 2 == 0 else spec_r2.TEST_ARMS[::-1]
            add_block("test", phase, order)
    return rows


def main():
    rows = build()
    spec_r2.validate_schedule(rows)
    spec_r2.check_no_seed_overlap(rows, spec.load_schedule())
    with open(spec_r2.DEFAULT_SCHEDULE, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(spec.SCHEDULE_COLUMNS)
        for r in rows:
            w.writerow([getattr(r, c) for c in spec.SCHEDULE_COLUMNS])
    print(f"{len(rows)} matches, {rows[-1].batch} batches, {rows[-1].block} blocks -> {spec_r2.DEFAULT_SCHEDULE}")


if __name__ == "__main__":
    main()
