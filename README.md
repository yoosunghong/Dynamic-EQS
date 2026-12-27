# Dynamic EQS — RL-Based EQS Weight Optimization for UE5

**Engine:** UE5.6 | **Language:** C++17 / Python | **Platform:** Windows / Linux (AWS) | **Schola:** 2.0.1

## Overview

Dynamic EQS replaces hand-tuned UE5 EQS scoring weights with values inferred by reinforcement learning policies at runtime. Agents learn optimal spatial positioning in a 5v5 capture-point game through dynamically tuned EQS parameters.

The system connects UE5 to Ray RLlib via the Schola plugin (gRPC bridge), trains role-specific policies using **MAPPO (Multi-Agent PPO)**, and supports cloud-scale parallel training on AWS.

For a 5v5 arena that works without the external ModularSciFi geometry, open
[`Crosscourt_5v5`](Content/Game/Maps/Training/Crosscourt_5v5.umap) in UE 5.6.
The [layout and verification guide](tools/arena/README.md) covers its eight parallel courts.
The original training level is unchanged. The fixed-vs-dynamic experiment now runs on this arena.

A [standalone Windows demo](tools/demo/README.md) runs the learned policy inside the game and shows it
next to hand-fixed weights, with no editor or Python. Its scores are not experiment results.

## Architecture

```
┌──────────────────────────────────────────────────────┐
│  Ray RLlib (MAPPO)                                   │
│  3 Actor policies: Strike / Vanguard / Support       │
│  Centralized Critic (71-dim global team state)       │
└───────────────────┬──────────────────────────────────┘
                    │ gRPC (Schola)
┌───────────────────▼──────────────────────────────────┐
│  Dynamic EQS Plugin (reusable middleware)             │
│  Policy output (7-dim) → EQS weight injection        │
└───────────────────┬──────────────────────────────────┘
                    │
┌───────────────────▼──────────────────────────────────┐
│  UE5 EQS (48 samples, 8 weighted tests)              │
│  → Best tactical position → NavMesh navigation       │
└──────────────────────────────────────────────────────┘
```

**Plugin layer** extends Schola with EQS-specific abstractions:

```
Schola (base)                  Dynamic EQS (plugin)            Game (this project)
───────────────────────────────────────────────────────────────────────────────────
UInferenceComponent         →  UDynamicEQSAgentComponent    →  UDEScholaAgent
UBoxObserver                →  UDynamicEQSObserverBase      →  UDETacticalObserver
UBoxActuator                →  UDynamicEQSActuatorBase      →  UDETacticalParameterActuator
```

Uses `FInstancedStruct` for game-logic decoupling — zero compile-time dependency on game modules.

## Observation & Action

**Observation (226-dim entity-centric per agent; 297-dim with the 71-dim global state used by the centralized critic):**

| Range | Dim | Content |
|---|---|---|
| `[0:7]` | 7 | Self token — pos, health, velocity |
| `[7:79]` | 72 | Ally tokens (8x9) — rel pos, health, hp delta, alive, class one-hot |
| `[79:143]` | 64 | Enemy tokens (8x8) — rel pos, health, visibility, class one-hot |
| `[143:199]` | 56 | Capture point tokens (8x7) — rel pos, ownership, progress (currently always 0), assignment, value (currently always 0.5) |
| `[199:223]` | 24 | Padding masks (ally/enemy/base, 8 each) |
| `[223:226]` | 3 | Class one-hot (strike, vanguard, support) |

**Action (7-dim continuous):** EQS weights in [-1, 1] — enemy/ally base proximity, cover density, enemy visibility, ally proximity, combat range, assigned base proximity.

## MAPPO Training

- **3 independent Actor policies** (`strike_policy`, `vanguard_policy`, `support_policy`) with per-entity-type Self-Attention + Cross-Attention encoders
- **Centralized Critic** on 71-dim global team state (all agent positions/health/strategies + map state)
- **Dual Value Estimation:** learnable mix coefficient blends local value (agent obs) and central value (global state)
- **Curriculum:** auto-promotes ScriptedAI opponent tier (Basic → Standard → Aggressive) based on rolling win rate thresholds (55%, 65%)
- **Evaluation:** `eval_live.py` runs best vs. latest checkpoints in parallel against ScriptedAI Tier 3
- **Fixed vs. dynamic comparison:** `experiments/project1_fixed_vs_dynamic/` runs the paired H / M / D experiment specified in `docs/improvement/`. Results are in [Fixed vs. dynamic EQS weights](#fixed-vs-dynamic-eqs-weights) below

## Fixed vs. dynamic EQS weights

Does letting the policy change the 7 EQS weights per state beat sending one fixed vector per role? A paired experiment ran 432 matches (2026-12-20) on `Crosscourt_5v5` against the scripted Red team: three arms on the same 144 seeded starts, 8 parallel arenas, first to 600 points or 300 s. All 432 matches were valid.

| Arm | Vector sent every step | Blue score margin (mean ± sd) | Blue W / L |
|---|---|---:|---:|
| H · manual | Per-role constants of the scripted AI | −292.7 ± 182.4 | 9 / 135 |
| M · mean | Per-role mean of the policy's own outputs | +80.2 ± 248.2 | 96 / 48 |
| D · dynamic | Policy output for the current state | +146.2 ± 243.6 | 101 / 43 |

| Contrast (paired by start) | Estimate | 95% interval |
|---|---:|---:|
| D − M (primary) | +65.9 | [+19.5, +115.0] |
| D − H (secondary) | +438.9 | [+399.2, +481.2] |

![Block means of the D − M and D − H differences](experiments/project1_fixed_vs_dynamic/runs/r1/block_differences.svg)

How to read it:

- In this experiment the dynamic arm beat the policy's own mean vector by about 66 points of a 600-point match. **The follow-up below did not confirm it.** The interval excludes zero, but the win counts are close (101 vs 96) and M was ahead in 5 of the 18 blocks. The difference is near zero in one of the three role compositions (+18.0, +84.5, +95.3; not a pre-specified analysis).
- Most of the gap to the hand-set constants comes from the vector itself, not from changing it per state: the fixed mean vector M is already about 373 points above H (difference of the arm means).
- Scope: one checkpoint, a map it was not trained on, a scripted opponent. M is derived from the same policy, so this does not show that dynamic weights beat a well-tuned fixed vector. The `EnemyVisibility` axis barely changes EQS scores in this build.
- The same seed fixes the start but not the trajectory. Repeating H on identical starts moved the margin by 183.6 points on average (24 pilot pairs), which is why the unit of analysis is the block, not the match.

### Follow-up (r2): against the best of five fixed candidates

A second experiment (2026-12-21, 528 matches on new seeds, all valid) asked whether the dynamic arm also beats a fixed vector picked for performance. Five fixed candidates on the line from H to M were compared on 240 development matches; the best one was then fixed and played against the dynamic arm on 144 new starts (288 matches).

| Fixed candidate (weight on M) | 0 (= H) | 0.25 | 0.5 | 0.75 | 1 (= M) |
|---|---:|---:|---:|---:|---:|
| Blue score margin, mean of 48 matches | −303.6 | −278.0 | −170.1 | −53.5 | **+136.8** |

| Arm (144 matches each) | Blue score margin (mean ± sd) | Blue W / L |
|---|---:|---:|
| Selected fixed vector (= M) | +86.9 ± 244.9 | 90 / 54 |
| D · dynamic | +110.1 ± 230.2 | 98 / 46 |

| Contrast (paired by start) | Estimate | 95% interval |
|---|---:|---:|
| D − selected fixed (primary) | +23.3 | [−11.3, +55.7] |

![Block means of the D − selected fixed difference](experiments/project1_fixed_vs_dynamic/runs/r2/block_differences.svg)

- The selected candidate was M itself, so this repeats the D − M contrast on new seeds. The direction is the same, but the interval contains zero: taken together, the two experiments do not establish that changing the weights per state beats the policy's own mean vector. No pooled estimate is given because none was specified in advance.
- The fixed vectors themselves differ clearly: the margin rose monotonically from the hand-set constants to the policy mean. Most of the performance came from which vector is sent, not from changing it per state.
- The candidates lie on one line between H and M. Whether a fixed vector better than M exists was not tested.
- Cost: the dynamic arm needs one forward pass per agent per step, 1.5–1.8 ms on one CPU thread (268,111 parameters per role, measured offline); a fixed vector needs none.

Analysis rules were fixed before each test stage. r2: [results table](experiments/project1_fixed_vs_dynamic/runs/r2/analysis.md) · [per-match data](experiments/project1_fixed_vs_dynamic/runs/r2/episodes.csv) · [weights during the median match](experiments/project1_fixed_vs_dynamic/runs/r2/example_weights.svg). r1: [results table](experiments/project1_fixed_vs_dynamic/runs/r1/analysis.md) · [numbers](experiments/project1_fixed_vs_dynamic/runs/r1/analysis.json) · [per-match data](experiments/project1_fixed_vs_dynamic/runs/r1/episodes.csv) · [manifest](experiments/project1_fixed_vs_dynamic/runs/r1/manifest.json) · [how to run](experiments/project1_fixed_vs_dynamic/README.md) · [plan and record (Korean)](docs/improvement/README.md)

## Agent Roles & Rewards

| Role | Archetype | Key Reward Signals |
|---|---|---|
| **Strike** | Ranged DPS | Base approach, zone presence, capture bonus, too-close penalty |
| **Vanguard** | Melee Tank | Base approach, zone presence, melee engagement bonus |
| **Support** | Rear Healer | Ally-chase (5-step target cache), heal reward, rear-positioning bonus |

Combat abilities use priority scoring: Attack targets weakest/highest-priority enemies (Support-class first), Heal targets lowest-health allies.

## AWS Parallel Training

| Component | Role |
|---|---|
| **Docker** | UE5 headless Linux + CUDA 12.1 base + Xvfb virtual display |
| **Ray Cluster** | Head (g4dn.xlarge GPU, on-demand) + Workers (c5.2xlarge CPU, Spot x0-4) |
| **S3** | Checkpoint sync via s3fs FUSE mount |
| **Terraform** | VPC, subnets, IAM, security groups provisioning |
| **Monitoring** | TensorBoard / W&B |

## Tech Stack

| Category | Technologies |
|---|---|
| Game Engine | UE5.6 (C++17) |
| RL Framework | Ray RLlib 2.7, PyTorch, MAPPO |
| UE5-Python Bridge | Schola Plugin (gRPC) |
| NN Inference | ONNX Runtime via UE5 NNE |
| Ability System | UE5 GAS (GameplayAbility, GameplayEffect, GameplayTag) |
| Cloud | AWS (EC2, EKS), Docker, Terraform |

## Project Structure

```
CORTEX/
├── Source/DE/                    # UE5 C++ game module
│   ├── Public/Characters/        # ADECharacter (agent pawn)
│   ├── Public/Schola/            # DEScholaAgent, Observer, Actuator
│   ├── Public/Actors/            # DECapturePoint
│   ├── Public/Team/              # DEMatchManager
│   └── Docs/                     # Detailed technical documentation
├── Source/DynamicEQS/            # Reusable EQS plugin
├── DE_Training/training/         # Python training scripts (Ray RLlib)
│   ├── train.py                  # Training entry point
│   ├── eval_live.py              # Live evaluation pipeline
│   └── policy.py                 # EntityCentricPolicy (attention-based)
└── aws/                          # Dockerfile, cluster.yaml, Terraform
```

## Prerequisites

- Unreal Engine 5.6, C++17 (MSVC 2019+)
- Schola 2.0.1 plugin
- Python 3.8+, PyTorch 2.0+, `ray[rllib]`
- (Optional) AWS CLI, Docker, Terraform for cloud training

---

**Last Updated:** 2026-03-28
