"""Compare what the demo inferred with the evaluator's PyTorch policy on the same observations.

The demo writes the file with -DemoDump=<file>: one record per inference, an int32 role,
the 226 observation floats and the 7 weights it sent to the match.

    .venv\\Scripts\\python.exe tools\\demo\\verify_policy.py <file> [records per role]
"""
import sys

import numpy as np

from export_onnx import ROOT, ev, spec

RECORD = np.dtype([("role", "<i4"), ("obs", "<f4", spec.AGENT_OBS_DIM), ("weights", "<f4", 7)])
LIMIT = 1e-4


def main():
    raw = np.fromfile(sys.argv[1], np.uint8)
    # A run that is stopped may leave a partial last record.
    data = raw[:raw.size // RECORD.itemsize * RECORD.itemsize].view(RECORD)
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
    policy = ev.load_policy_fn(str(ROOT / spec.load_design()["checkpoint"]))
    print(f"{data.size} inferences recorded")
    failed = False
    for index, role in enumerate(spec.ROLES):
        rows = data[data["role"] == index]
        if not rows.size:
            raise SystemExit(f"{role}: no inference recorded")
        rows = rows[np.linspace(0, rows.size - 1, min(count, rows.size)).astype(int)]
        one_hot = rows["obs"][:, 223:226].argmax(1)
        if (one_hot != index).any():
            raise SystemExit(f"{role}: ran on another role's observation")
        expected = np.stack([np.clip(policy(role, obs), -1.0, 1.0) for obs in rows["obs"]])
        diff = np.abs(expected - rows["weights"])
        print(f"{role}: {rows.size} compared, largest difference {diff.max():.2e}, mean {diff.mean():.2e}, "
              f"weight std {rows['weights'].std(0).mean():.3f}")
        failed |= bool(diff.max() > LIMIT)
    print("FAIL" if failed else f"PASS (limit {LIMIT:g})")
    return failed


if __name__ == "__main__":
    sys.exit(main())
