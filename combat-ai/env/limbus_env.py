"""Gymnasium 형식 가상 전투 환경.

행동: 아군 유닛마다 정수 하나 = 선택지(스킬 A / 스킬 B / E.G.O / 수비) × 적 슬롯
      → MultiDiscrete([N_CHOICES * max_enemies] * max_allies)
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

from .battle_sim import CHOICE_DEFENSE, N_CHOICES, BattleSim, random_scenario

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
                 max_allies: int = 3, max_enemies: int = 3,
                 reward_weights: Optional[RewardWeights] = None, render_mode: Optional[str] = None):
        self.sim_factory = sim_factory or (lambda seed: random_scenario(max_allies, max_enemies, seed=seed))
        self.max_allies, self.max_enemies = max_allies, max_enemies
        self.weights = reward_weights or RewardWeights()
        self.render_mode = render_mode
        self.sim: Optional[BattleSim] = None
        self.n_actions = N_CHOICES * max_enemies
        self.obs_size = len(self._dummy_obs())
        if spaces is not None:
            self.action_space = spaces.MultiDiscrete([self.n_actions] * max_allies)
            self.observation_space = spaces.Box(-5.0, 5.0, shape=(self.obs_size,), dtype=np.float32)

    # ------------------------------------------------------------------ 인터페이스
    def reset(self, *, seed: Optional[int] = None, options: Optional[dict] = None):
        if gym is not None:
            super().reset(seed=seed)
        self.sim = self.sim_factory(seed)
        assert len(self.sim.allies) <= self.max_allies and len(self.sim.enemies) <= self.max_enemies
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
        return a // self.max_enemies, a % self.max_enemies

    def encode(self, choice: int, target: int) -> int:
        return choice * self.max_enemies + target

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
                for j in range(self.max_enemies):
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
            it = s.enemy_intents[j] if j < len(s.enemy_intents) else None
            plan = f"→ 아군{it.target} {it.skill.name}" if it else ""
            lines.append(f"  적{j} {e.name} HP {e.hp:.0f}/{e.max_hp} SP {e.sp} 속도 {e.speed}"
                         f"{' [흐트러짐]' if e.stagger_level else ''} {plan}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ 관측
    def _unit_feats(self, u) -> list:
        return [float(u.alive), u.hp / u.max_hp, u.sp / 45, u.stagger_level / 3, u.speed / 10]

    def _dummy_obs(self):
        per_ally = 5 + 2 * (4 + len(TYPES)) + 2
        per_enemy = 5 + (4 + len(TYPES)) + self.max_allies + 3
        forecast = self.max_allies * N_CHOICES * self.max_enemies * 4
        return [0.0] * (self.max_allies * per_ally + self.max_enemies * per_enemy + forecast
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
        for j in range(self.max_enemies):
            if j < len(sim.enemies):
                e = sim.enemies[j]
                it = sim.enemy_intents[j] if j < len(sim.enemy_intents) else None
                v += self._unit_feats(e)
                v += _skill_feats(it.skill if it else None, e.sp)
                v += [float(it is not None and it.target == i) for i in range(self.max_allies)]
                v += [e.resist_mult(t) / 3 for t in rules.ATTACK_TYPES]
            else:
                v += [0.0] * (5 + (4 + len(TYPES)) + self.max_allies + 3)
        # 계산기 예측: 아군 × 선택지 × 적마다 (주는 피해, 받는 피해, 합 승률)
        for i in range(self.max_allies):
            for c in range(N_CHOICES):
                for j in range(self.max_enemies):
                    if (i < len(sim.allies) and j < len(sim.enemies) and sim.valid_choice(i, c)
                            and sim.valid_target(j)):
                        f = sim.forecast(i, c, j)
                        hp = max(1.0, sim.enemies[j].hp)
                        v += [f["dealt"] / 50, f["taken"] / 50, f["win"], min(f["dealt"] / hp, 2.0)]
                    else:
                        v += [0.0, 0.0, 0.0, 0.0]
        v += [min(x, 20) / 10 for x in sim.resources.as_vector()]
        v += [sim.turn / sim.max_turns]
        return np.asarray(v, dtype=np.float32)

    def _info(self) -> dict:
        return {"turn": self.sim.turn, "result": self.sim.result, "action_mask": self.action_masks()}
