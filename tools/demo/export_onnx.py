"""Export the evaluated checkpoint (design.json) to the ONNX files the demo ships.

Same models as the evaluator: run_eval's loader, its architecture checks, eval mode.
Fixed batch of one, as the evaluator calls them. Writes Saved/Demo/onnx/<role>.onnx and
checks them against PyTorch when onnx's reference evaluator can run them.

    .venv\\Scripts\\python.exe tools\\demo\\export_onnx.py
"""
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments/project1_fixed_vs_dynamic"))
import run_eval as ev  # noqa: E402
import spec  # noqa: E402

OUT = ROOT / "Saved/Demo/onnx"


def models():
    """The very modules run_eval evaluates, taken from its closure so both share one loader."""
    policy = ev.load_policy_fn(str(ROOT / spec.load_design()["checkpoint"]))
    cells = dict(zip(policy.__wrapped__.__code__.co_freevars, policy.__wrapped__.__closure__))
    return cells["models"].cell_contents, policy


def sample(rng, role):
    """In-range observation with the padding a 5v5, five-point match has."""
    x = rng.uniform(-1, 1, spec.AGENT_OBS_DIM).astype(np.float32)
    mask = np.zeros(24, np.float32)
    mask[4:8] = mask[8 + 5:16] = mask[16 + 5:24] = 1
    x[7 + 4 * 9:7 + 8 * 9] = 0
    x[79 + 5 * 8:79 + 8 * 8] = 0
    x[143 + 5 * 7:143 + 8 * 7] = 0
    x[199:223] = mask
    x[223:226] = 0
    x[223 + spec.ROLES.index(role)] = 1
    return x


def main():
    from onnx import load
    from onnx.reference import ReferenceEvaluator

    OUT.mkdir(parents=True, exist_ok=True)
    nets, policy = models()
    rng = np.random.default_rng(7)
    for role in spec.ROLES:
        path = OUT / f"{role}.onnx"
        # The fused MultiheadAttention path has no ONNX form; the plain one computes the same thing.
        torch.backends.mha.set_fastpath_enabled(False)
        torch.onnx.export(nets[role], torch.zeros(1, spec.AGENT_OBS_DIM), str(path), dynamo=False,
                          input_names=["observation"], output_names=["eqs_weights"], opset_version=17)
        torch.backends.mha.set_fastpath_enabled(True)
        net = ReferenceEvaluator(load(str(path)))
        worst = 0.0
        for _ in range(50):
            x = sample(rng, role)
            worst = max(worst, float(np.abs(net.run(None, {"observation": x[None]})[0][0] - policy(role, x)).max()))
        print(f"{role}: {path.stat().st_size / 1024:.0f} KB, largest difference from PyTorch {worst:.2e}")
        if worst > 1e-4:
            raise SystemExit(f"{role}: the exported model does not match")


if __name__ == "__main__":
    main()
