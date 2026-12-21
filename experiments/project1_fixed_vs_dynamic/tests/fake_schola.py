"""
A stand-in for Schola's gRPCProtocol + the UE side of the evaluation contract.

It models only what the Python evaluator depends on:
  - protocol slot order that differs from UE EnvironmentId order
  - seeds/options applied by slot before the reset
  - reset and step data returned in slot order
  - the info keys DETrainer::GetInfo emits in EvalMode
  - a tiny deterministic "match" whose final score depends on the seed and on
    the actions received, so different arms give different results

It is not a model of the game. It proves the Python plumbing; the engine side
still has to be checked with `run_eval.py --selftest` against a real build.
"""

from __future__ import annotations

import numpy as np
from gymnasium import spaces

ROLES = ("Strike", "Vanguard", "Support")
OBS_DIM = 226
N_AGENTS = 5
N_CP = 5


class FakeSimulator:
    def start(self, properties):
        pass

    def stop(self):
        pass


class _Env:
    def __init__(self, ue_id: int):
        self.no_floor = False        # map geometry missing: agents fall every step
        self.ue_id = ue_id
        self.eval_mode = False
        self.pair_id = ""
        self.role_phase = -1
        self.tier = -1
        self.seeded = False
        self.seed_raw = 0
        self.seed_eff = 0
        self.episode = 0
        self.reset_state()

    # training round-robin unless a fixed phase is set (mirrors UDESquadManager)
    def _roles(self):
        offset = self.role_phase if self.role_phase >= 0 else self.episode
        return [(i + offset) % 3 for i in range(N_AGENTS)]

    def reset_state(self):
        self.episode += 1
        self.t = 0
        self.ended = False
        self.end_reason = ""
        self.scores = [0, 0]
        self.final = [0, 0]
        self.parts = [[0, 0, 0], [0, 0, 0]]     # kill, capture, hold per team
        self.owners = [-1] * N_CP
        self.roles = self._roles()
        rng = np.random.default_rng(self.seed_eff)
        self.spawn = rng.uniform(-500, 500, size=(2, N_AGENTS, 3)).round(2)
        self.yaw = rng.uniform(-180, 180, size=(2, N_AGENTS)).round(3)
        self.length = 6 + int(rng.integers(0, 4))
        self.assigned = [int(x) for x in rng.integers(0, N_CP, size=N_AGENTS)]
        self.queries = [0] * N_AGENTS
        self.recv = [np.zeros(7, dtype=np.float32) for _ in range(N_AGENTS)]
        self.action_sum = 0.0

    def agent_ids(self):
        return [f"env{self.ue_id}_agent{i}" for i in range(N_AGENTS)]

    def obs(self, i):
        o = np.zeros(OBS_DIM, dtype=np.float32)
        o[3] = 1.0
        for b in range(N_CP):                    # base tokens + mask (0 = present)
            o[143 + b * 7] = (b - i) / 10.0
            o[143 + b * 7 + 1] = self.ue_id / 10.0
        o[215 + N_CP:223] = 1.0
        o[223 + self.roles[i]] = 1.0
        return o

    def step(self, actions):
        if self.ended:
            return
        self.t += 1
        for i, aid in enumerate(self.agent_ids()):
            a = np.asarray(actions[aid], dtype=np.float32)
            self.recv[i] = a
            self.queries[i] += 1
            self.action_sum += float(a.sum())
        # blue (team 1) gains from the seed and from what it was sent
        if self.t == 2:
            self.owners[0] = 1
            self._add(1, 1, 20)
        self._add(1, 2, self.owners.count(1))
        self._add(0, 2, self.owners.count(0))
        if self.t == 3:
            self._add(0, 0, 5 * (1 + self.seed_eff % 3))
        if self.t >= self.length:
            self._add(1, 0, 5 * int(round(abs(self.action_sum))) % 50)
            self.ended = True
            self.end_reason = "Timeout"
            self.final = list(self.scores)

    def _add(self, team, kind, pts):
        self.scores[team] += pts
        self.parts[team][kind] += pts

    def info(self, i, first_step):
        winner = 1 if self.scores[1] > self.scores[0] else (0 if self.scores[0] > self.scores[1] else -1)
        info = {
            "MatchEnded": "true" if self.ended else "false",
            "TeamScore0": str(self.scores[0]), "TeamScore1": str(self.scores[1]),
            "WinnerTeamID": str(winner),         # present every step, like the real trainer
            "MaxSteps": "1000",
            "Class": f"EDEClassType::{ROLES[self.roles[i]]}",
            "IsAlive": "true",
            "global_state": ",".join(["0.0"] * 71),
        }
        if not self.eval_mode:
            return info
        fin = self.final if self.ended else self.scores
        info.update({
            "EvalMode": "1", "EnvironmentId": str(self.ue_id), "PairId": self.pair_id,
            "RolePhase": str(self.role_phase), "OpponentTier": str(self.tier),
            "MatchEndReason": self.end_reason, "MatchTime": f"{float(self.t):.1f}",
            "FinalScore0": str(fin[0]), "FinalScore1": str(fin[1]),
            "CPOwners": ",".join(str(o) for o in self.owners),
            "CPPositions": ";".join(f"{c * 100.0:.1f},0.0,0.0" for c in range(N_CP)),
            "CPCount0": str(self.owners.count(0)), "CPCount1": str(self.owners.count(1)),
            "ScoreRules": "kill=5,capture=20,hold=1.000,win=500,duration=300.0",
            "Pos": f"0.00,0.00,{-980.0 * self.t if self.no_floor else 0.0:.2f}", "Yaw": "0.000", "TeamID": "1", "SlotId": "0",
            "HealthPct": "1.000000", "AssignedBaseIndex": str(self.assigned[i]),
            "IsScriptedAI": "false",
            "RecvWeights": ",".join(f"{x:.6f}" for x in self.recv[i]),
            "EQSSuccess": "true", "EQSQueries": str(self.queries[i]), "EQSFallbacks": "0",
            "MoveResult": "1", "EQSTarget": "10.0,20.0,0.0",
        })
        if self.seeded:
            info["SeedRaw"] = str(self.seed_raw)
            info["SeedEffective"] = str(self.seed_eff)
        if self.ended:
            info["FinalWinnerTeamID"] = str(winner)
        for team in (0, 1):
            for k, name in enumerate(("ScoreKill", "ScoreCapture", "ScoreHold")):
                info[f"{name}{team}"] = str(self.parts[team][k])
        if first_step:
            entries = []
            for team in (0, 1):
                for s in range(N_AGENTS):
                    p = self.spawn[team][s]
                    scripted = team == 0
                    entries.append(
                        f"{team}:0:{self.roles[s]}:{p[0]:.2f},{p[1]:.2f},{p[2]:.2f}:{self.yaw[team][s]:.3f}:"
                        f"1.000000:{self.assigned[s]}:{1 if scripted else 0}:"
                        f"{self.tier if scripted else -1}:{0.5 if scripted else 0.0:.4f}")
            info["Roster"] = "|".join(entries)
        return info


class FakeProtocol:
    """slot_to_ue: UE EnvironmentId held by each protocol slot, e.g. [3, 0, 7, 1, 6, 2, 5, 4]."""

    def __init__(self, slot_to_ue, *, seed_by_ue_id_bug=False, spurious_term_env=None,
                 ignore_options=False, short_obs_agent=None, no_floor=False):
        self.slot_to_ue = list(slot_to_ue)
        self.envs = [_Env(ue) for ue in self.slot_to_ue]      # indexed by slot
        for e in self.envs:
            e.no_floor = no_floor
        self.properties = {}
        self.seed_by_ue_id_bug = seed_by_ue_id_bug
        self.spurious_term_env = spurious_term_env
        self.ignore_options = ignore_options
        self.short_obs_agent = short_obs_agent
        self.reset_calls = []

    def start(self):
        pass

    def close(self):
        pass

    def send_startup_msg(self, auto_reset_type=None):
        pass

    def get_definition(self):
        ids = [e.agent_ids() for e in self.envs]
        box = spaces.Box(-1.0, 1.0, shape=(7,), dtype=np.float32)
        act = [{aid: box for aid in e.agent_ids()} for e in self.envs]
        return ids, None, None, act

    def _env_for_key(self, key):
        """Schola applies reset entries by connector index (= slot)."""
        if self.seed_by_ue_id_bug:
            return next(e for e in self.envs if e.ue_id == key)
        return self.envs[key]

    def send_reset_msg(self, seeds=None, options=None):
        self.reset_calls.append((seeds, options))
        if seeds is not None:
            for key, seed in enumerate(seeds):
                if seed is not None:
                    e = self._env_for_key(key)
                    e.seeded, e.seed_raw = True, int(seed)
                    e.seed_eff = int(seed) + 1337 * e.ue_id
        if options is not None and not self.ignore_options:
            for key, opts in enumerate(options):
                if "EvalMode" not in opts:
                    continue
                e = self._env_for_key(key)
                e.eval_mode = opts["EvalMode"] == "1"
                e.pair_id = opts.get("PairId", "")
                e.role_phase = int(opts.get("RolePhase", -1))
                e.tier = int(opts.get("OpponentTier", -1))
        obs, infos = [], []
        for e in self.envs:
            e.reset_state()
            obs.append({aid: self._obs(e, i, aid) for i, aid in enumerate(e.agent_ids())})
            infos.append({aid: e.info(i, True) for i, aid in enumerate(e.agent_ids())})
        return obs, infos

    def _obs(self, e, i, aid):
        o = e.obs(i)
        return o[:200] if aid == self.short_obs_agent else o

    def send_action_msg(self, actions, action_space):
        obs, rew, term, trunc, infos = [], [], [], [], []
        for slot, e in enumerate(self.envs):
            e.step(actions[slot])
            spurious = (e.ue_id == self.spurious_term_env and e.t == 2 and not e.ended)
            obs.append({aid: self._obs(e, i, aid) for i, aid in enumerate(e.agent_ids())})
            rew.append({aid: 0.0 for aid in e.agent_ids()})
            term.append({aid: bool(e.ended or spurious) for aid in e.agent_ids()})
            trunc.append({aid: False for aid in e.agent_ids()})
            infos.append({aid: e.info(i, False) for i, aid in enumerate(e.agent_ids())})
        return obs, rew, term, trunc, infos, None, None
