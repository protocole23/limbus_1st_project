"""기본 정책들.

- RandomPolicy: 쓸 수 있는 행동 중 무작위
- GreedyPolicy: 전투 규칙 계산기로 선택지마다 (주는 피해 - 받는 피해 + 합 승률 보너스)를
  계산해 가장 좋은 것을 고른다. 학습 모델의 비교 기준이자 모방학습 교사로 쓴다.
"""
from __future__ import annotations

import random

import numpy as np

from env.battle_sim import CHOICE_DEFENSE, CHOICE_EGO, N_CHOICES


class RandomPolicy:
    name = "무작위"

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def reseed(self, seed):
        """평가할 때 판마다 시드를 고정해서 병렬로 돌려도 결과가 같게 한다."""
        self.rng.seed(seed)

    def act(self, env) -> np.ndarray:
        masks = env.action_masks().reshape(env.max_allies, env.n_actions)
        return np.array([self.rng.choice(np.flatnonzero(m)) for m in masks])


class GreedyPolicy:
    name = "계산기 탐욕"

    def __init__(self, taken_weight: float = 1.0, win_bonus: float = 5.0, kill_bonus: float = 30.0,
                 ego_threshold: float = 1.3):
        self.taken_weight = taken_weight
        self.win_bonus = win_bonus
        self.kill_bonus = kill_bonus
        self.ego_threshold = ego_threshold     # E.G.O는 최고 스킬보다 이 배수 이상 좋을 때만

    def score(self, sim, i, choice, j) -> float:
        f = sim.forecast(i, choice, j)
        s = f["dealt"] - self.taken_weight * f["taken"] + self.win_bonus * f["win"]
        if choice != CHOICE_DEFENSE:
            e = sim.enemies[sim.slot_owner[j]]
            if f["dealt"] >= e.hp:
                s += self.kill_bonus
        return s

    def act(self, env) -> np.ndarray:
        sim = env.sim
        out = []
        masks = env.action_masks().reshape(env.max_allies, env.n_actions)
        for i in range(env.max_allies):
            valid = np.flatnonzero(masks[i])
            if i >= len(sim.allies) or not sim.can_act(i):
                out.append(int(valid[0]))
                continue
            scored = []
            for a in valid:
                c, j = env.decode(int(a))
                scored.append((self.score(sim, i, c, j), c, int(a)))
            best_skill = max((s for s, c, _ in scored if c not in (CHOICE_EGO,)), default=0.0)
            pick = max(scored, key=lambda x: x[0])
            if pick[1] == CHOICE_EGO and pick[0] < best_skill * self.ego_threshold:
                pick = max((x for x in scored if x[1] != CHOICE_EGO), key=lambda x: x[0])
            out.append(pick[2])
        return np.array(out)


# 병렬 평가용 팩토리 (프로세스로 넘기려면 모듈 최상위 함수여야 함)
def make_random():
    return RandomPolicy(seed=0)


def make_greedy():
    return GreedyPolicy()
