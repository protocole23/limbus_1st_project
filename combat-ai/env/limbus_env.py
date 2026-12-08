"""Gymnasium 형식 가상 전투 환경.

행동: 아군 유닛마다 정수 하나 = 선택지(스킬 A / 스킬 B / E.G.O / 수비) × 적 슬롯
      → MultiDiscrete([N_CHOICES * max_slots] * max_allies)
      적 하나가 슬롯 여러 개(한 턴 여러 행동)를 가질 수 있어서 대상은 "적"이 아니라 "적 슬롯"이다.
관측: 아군·적 상태, 이번 턴 보이는 스킬, 적의 공격 대상, 계산기 예측값, 죄악 자원을 0~1 근처로 맞춘 벡터
action_masks(): 쓸 수 없는 선택지를 False로 표시 (sb3-contrib MaskablePPO와 호환)

gymnasium이 설치되어 있지 않아도 reset/step 인터페이스는 똑같이 동작한다.
"""
from __future__ import annotations

from typing import Callable, Optional

import numpy as np

from battle import rules
from battle.skill_calculator import expected_power
from learning.reward import RewardWeights, compute_reward

from .battle_sim import CHOICE_DEFENSE, N_CHOICES, BattleSim, encounter_scenario, random_scenario

try:
    import gymnasium as gym
    from gymnasium import spaces
    _Base = gym.Env
except ImportError:  # gymnasium 없이도 쓸 수 있게
    gym = None
    spaces = None
    _Base = object

TYPES = ("slash", "pierce", "blunt", "guard", "evade")


def _skill_feats(skill, sp) -> list:
    if skill is None:
        return [0.0] * (4 + len(TYPES))
    onehot = [float(skill.attack_type == t) for t in TYPES]
    return [skill.base_power / 30, skill.coin_power / 30, skill.coins / 5,
            expected_power(skill, sp) / 50] + onehot


class LimbusBattleEnv(_Base):
    metadata = {"render_modes": ["ansi"]}

    def __init__(self, sim_factory: Optional[Callable[[Optional[int]], BattleSim]] = None,
                 max_allies: int = 3, max_enemies: int = 3, max_slots: Optional[int] = None,
                 scenario: str = "mirror", targeting: str = "speed",
                 reward_weights: Optional[RewardWeights] = None, render_mode: Optional[str] = None):
        """scenario: mirror(인격 대 인격) / encounter(위키 실제 적) / mixed(반반)"""
        self.max_allies, self.max_enemies = max_allies, max_enemies
        self.max_slots = max_slots or max_enemies * 2
        self.scenario, self.targeting = scenario, targeting
        self.sim_factory = sim_factory or self._default_factory
        self.weights = reward_weights or RewardWeights()
        self.render_mode = render_mode
        self.sim: Optional[BattleSim] = None
        self.n_actions = N_CHOICES * self.max_slots
        self.obs_size = len(self._dummy_obs())
        if spaces is not None:
            self.action_space = spaces.MultiDiscrete([self.n_actions] * max_allies)
            self.observation_space = spaces.Box(-5.0, 5.0, shape=(self.obs_size,), dtype=np.float32)

    def _default_factory(self, seed):
        kind = self.scenario
        if kind == "mixed":
            kind = "encounter" if (seed or 0) % 2 else "mirror"
        if kind == "encounter":
            return encounter_scenario(self.max_allies, self.max_enemies, seed=seed, targeting=self.targeting,
                                      max_enemy_slots=self.max_slots)
        sim = random_scenario(self.max_allies, self.max_enemies, seed=seed, targeting=self.targeting)
        return sim

    # ------------------------------------------------------------------ 인터페이스
    def reset(self, *, seed: Optional[int] = None, options: Optional[dict] = None):
        if gym is not None:
            super().reset(seed=seed)
        self.sim = self.sim_factory(seed)
        assert len(self.sim.allies) <= self.max_allies and self.sim.n_slots <= self.max_slots
        return self._obs(), self._info()

    def step(self, action):
        sim = self.sim
        acts = [self.decode(int(a)) for a in np.asarray(action).reshape(-1)]
        ev = sim.step(acts)
        reward = compute_reward(ev, sim.result, self.weights)
        terminated = sim.result in ("win", "lose")
        truncated = sim.result == "timeout"
        info = self._info()
        info["events"] = ev
        return self._obs(), float(reward), terminated, truncated, info

    def decode(self, a: int) -> tuple:
        return a // self.max_slots, a % self.max_slots

    def encode(self, choice: int, target: int) -> int:
        return choice * self.max_slots + target

    def action_masks(self) -> np.ndarray:
        """유닛별 마스크를 이어 붙인 1차원 배열 (길이 max_allies × n_actions)."""
        sim = self.sim
        masks = np.zeros((self.max_allies, self.n_actions), dtype=bool)
        for i in range(self.max_allies):
            if i >= len(sim.allies) or not sim.can_act(i):
                masks[i, 0] = True          # 행동 불가: 아무 값이나 무시됨
                continue
            for c in range(N_CHOICES):
                if not sim.valid_choice(i, c):
                    continue
                for j in range(self.max_slots):
                    if c == CHOICE_DEFENSE:
                        masks[i, self.encode(c, j)] = j == 0   # 수비는 대상 불필요
                    elif sim.valid_target(j):
                        masks[i, self.encode(c, j)] = True
            if not masks[i].any():
                masks[i, 0] = True
        return masks.reshape(-1)

    def render(self):
        s = self.sim
        lines = [f"턴 {s.turn} · {s.resources}"]
        for i, u in enumerate(s.allies):
            hand = ", ".join(f"{k.name}({k.base_power}{k.coin_power:+d}×{k.coins})" for k in s.hands.get(i, []))
            lines.append(f"  아군{i} {u.name} HP {u.hp:.0f}/{u.max_hp} SP {u.sp} 속도 {u.speed}"
                         f"{' [흐트러짐]' if u.stagger_level else ''} | {hand}")
        for j, e in enumerate(s.enemies):
            lines.append(f"  적{j} {e.name} HP {e.hp:.0f}/{e.max_hp} SP {e.sp}"
                         f"{' [흐트러짐]' if e.stagger_level else ''}")
            for k, it in enumerate(s.slot_intents):
                if s.slot_owner[k] == j and it is not None:
                    lines.append(f"      슬롯{k} 속도 {it.speed} → 아군{it.target} {it.skill.name}"
                                 f"({it.skill.base_power}{it.skill.coin_power:+d}×{it.skill.coins})")
        return "\n".join(lines)

    # ------------------------------------------------------------------ 관측
    def _unit_feats(self, u) -> list:
        return [float(u.alive), u.hp / u.max_hp, u.sp / 45, u.stagger_level / 3, u.speed / 10]

    def _dummy_obs(self):
        per_ally = 5 + 2 * (4 + len(TYPES)) + 2
        per_slot = 5 + (4 + len(TYPES)) + self.max_allies + 3 + 1
        forecast = self.max_allies * N_CHOICES * self.max_slots * 4
        return [0.0] * (self.max_allies * per_ally + self.max_slots * per_slot + forecast
                        + len(rules.SINS) + 1)

    def _obs(self) -> np.ndarray:
        sim = self.sim
        v: list = []
        for i in range(self.max_allies):
            if i < len(sim.allies):
                u = sim.allies[i]
                hand = sim.hands.get(i, [])
                v += self._unit_feats(u)
                for k in range(2):
                    v += _skill_feats(hand[k] if k < len(hand) else None, u.sp)
                ego = sim.best_ego(i)
                v += [float(ego is not None), expected_power(ego.skill, u.sp) / 50 if ego else 0.0]
            else:
                v += [0.0] * (5 + 2 * (4 + len(TYPES)) + 2)
        for k in range(self.max_slots):
            if k < sim.n_slots:
                e = sim.enemies[sim.slot_owner[k]]
                it = sim.slot_intents[k]
                v += [float(e.alive), e.hp / e.max_hp, e.sp / 45, e.stagger_level / 3,
                      (it.speed if it else 0) / 10]
                v += _skill_feats(it.skill if it else None, e.sp)
                v += [float(it is not None and it.target == i) for i in range(self.max_allies)]
                v += [e.resist_mult(t) / 3 for t in rules.ATTACK_TYPES]
                v += [float(k > 0 and sim.slot_owner[k - 1] == sim.slot_owner[k])]   # 앞 슬롯과 같은 적
            else:
                v += [0.0] * (5 + (4 + len(TYPES)) + self.max_allies + 3 + 1)
        # 계산기 예측: 아군 × 선택지 × 적마다 (주는 피해, 받는 피해, 합 승률)
        for i in range(self.max_allies):
            for c in range(N_CHOICES):
                for j in range(self.max_slots):
                    if (i < len(sim.allies) and j < sim.n_slots and sim.valid_choice(i, c)
                            and (c == CHOICE_DEFENSE or sim.valid_target(j))):
                        if c == CHOICE_DEFENSE and j > 0:
                            v += [0.0, 0.0, 0.0, 0.0]
                            continue
                        f = sim.forecast(i, c, j)
                        hp = max(1.0, sim.enemies[sim.slot_owner[j]].hp)
                        v += [f["dealt"] / 50, f["taken"] / 50, f["win"], min(f["dealt"] / hp, 2.0)]
                    else:
                        v += [0.0, 0.0, 0.0, 0.0]
        v += [min(x, 20) / 10 for x in sim.resources.as_vector()]
        v += [sim.turn / sim.max_turns]
        return np.asarray(v, dtype=np.float32)

    def _info(self) -> dict:
        return {"turn": self.sim.turn, "result": self.sim.result, "action_mask": self.action_masks()}
