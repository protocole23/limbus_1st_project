"""합 계산.

합 규칙:
1. 양쪽이 남은 코인을 모두 던져 최종 위력을 비교한다.
2. 위력이 낮은 쪽이 코인 1개를 잃는다. 같으면 아무도 잃지 않고 다시 던진다.
3. 한쪽 코인이 0개가 될 때까지 반복한다. 이긴 쪽은 남은 코인으로 공격한다.

정신력은 합 도중에 바뀌지 않는다고 보고 정확한 확률 분포를 동적 계획법으로 구한다.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, Tuple

from . import rules
from .models import Skill
from .skill_calculator import heads_probability, power_distribution


@dataclass
class ClashResult:
    win: float                       # A가 이길 확률
    lose: float                      # B가 이길 확률
    draw: float                      # 끝까지 비길 확률 (위력이 고정된 두 스킬이 같을 때만)
    # (승자 'A'/'B', 남은 코인 수) -> (확률, 그 경우의 합 횟수 기댓값)
    outcomes: Dict[Tuple[str, int], Tuple[float, float]] = field(default_factory=dict)
    expected_rounds: float = 0.0
    first_round_win: float = 0.0     # 첫 코인 던지기에서 이길 확률 (게임의 합 예측 % 와 같은 기준)
    first_round_tie: float = 0.0

    def remaining_coin_distribution(self, side: str) -> Dict[int, float]:
        return {c: p for (s, c), (p, _) in self.outcomes.items() if s == side}

    def summary(self) -> str:
        return (f"합 승률 {self.win * 100:.1f}% · 패배 {self.lose * 100:.1f}%"
                + (f" · 무승부 {self.draw * 100:.1f}%" if self.draw > 1e-9 else "")
                + f" · 평균 합 횟수 {self.expected_rounds:.2f}"
                + f" · 첫 판 승률 {self.first_round_win * 100:.1f}%")


def _round_probs(dist_a: Dict[int, float], dist_b: Dict[int, float]) -> Tuple[float, float, float]:
    win = lose = tie = 0.0
    for va, pa in dist_a.items():
        for vb, pb in dist_b.items():
            if va > vb:
                win += pa * pb
            elif va < vb:
                lose += pa * pb
            else:
                tie += pa * pb
    return win, lose, tie


def clash(a: Skill, b: Skill, sp_a: int = 0, sp_b: int = 0,
          bonus_a: int = 0, bonus_b: int = 0,
          coins_a: int | None = None, coins_b: int | None = None) -> ClashResult:
    """스킬 A와 B가 합했을 때 결과 분포.

    bonus_a / bonus_b: 최종 위력에 더하는 값 (합 위력 증가, 조건부 위력 보너스 등)
    """
    pa, pb = heads_probability(sp_a), heads_probability(sp_b)
    na = a.coins if coins_a is None else coins_a
    nb = b.coins if coins_b is None else coins_b

    @lru_cache(maxsize=None)
    def dist_a(n):
        return power_distribution(a.base_power, a.coin_power, n, pa, bonus_a)

    @lru_cache(maxsize=None)
    def dist_b(n):
        return power_distribution(b.base_power, b.coin_power, n, pb, bonus_b)

    @lru_cache(maxsize=None)
    def solve(x: int, y: int):
        """(x, y) 상태에서 끝날 때까지의 결과. 반환: {종료상태: (확률, 확률×남은 합 횟수)}"""
        w, l, t = _round_probs(dist_a(x), dist_b(y))
        if 1 - t < 1e-12:
            return {("draw", 0): (1.0, float(rules.MAX_CLASH_ROUNDS))}
        decisive = 1 - t
        rounds_per_step = 1 / decisive          # 비긴 판까지 포함한 평균 판 수
        out: Dict[Tuple[str, int], list] = {}
        for q, nxt in ((w / decisive, (x, y - 1)), (l / decisive, (x - 1, y))):
            if q <= 0:
                continue
            nx, ny = nxt
            if ny == 0:
                sub = {("A", nx): (1.0, 0.0)}
            elif nx == 0:
                sub = {("B", ny): (1.0, 0.0)}
            else:
                sub = solve(nx, ny)
            for key, (p, pr) in sub.items():
                acc = out.setdefault(key, [0.0, 0.0])
                acc[0] += q * p
                acc[1] += q * (p * rounds_per_step + pr)
        return {k: (v[0], v[1]) for k, v in out.items()}

    if na <= 0 or nb <= 0:
        # 코인이 없는 쪽은 바로 진다
        key = ("A", na) if nb <= 0 and na > 0 else ("B", nb)
        return ClashResult(win=float(key[0] == "A"), lose=float(key[0] == "B"), draw=0.0,
                           outcomes={key: (1.0, 0.0)}, expected_rounds=0.0)

    w0, _, t0 = _round_probs(dist_a(na), dist_b(nb))
    raw = solve(na, nb)
    outcomes = {k: (p, (pr / p if p else 0.0)) for k, (p, pr) in raw.items()}
    win = sum(p for (s, _), (p, _) in outcomes.items() if s == "A")
    lose = sum(p for (s, _), (p, _) in outcomes.items() if s == "B")
    draw = sum(p for (s, _), (p, _) in outcomes.items() if s == "draw")
    exp_rounds = sum(v[1] for v in raw.values())
    return ClashResult(win=win, lose=lose, draw=draw, outcomes=outcomes, expected_rounds=exp_rounds,
                       first_round_win=w0, first_round_tie=t0)


def simulate_clash(a: Skill, b: Skill, sp_a: int = 0, sp_b: int = 0,
                   bonus_a: int = 0, bonus_b: int = 0, rng: random.Random | None = None):
    """합 한 번을 실제로 굴린다. 반환: (승자 'A'/'B'/'draw', 남은 코인, 합 횟수)"""
    rng = rng or random
    pa, pb = heads_probability(sp_a), heads_probability(sp_b)
    x, y, rounds = a.coins, b.coins, 0
    while x > 0 and y > 0 and rounds < rules.MAX_CLASH_ROUNDS:
        rounds += 1
        va = max(0, a.base_power + bonus_a + a.coin_power * sum(rng.random() < pa for _ in range(x)))
        vb = max(0, b.base_power + bonus_b + b.coin_power * sum(rng.random() < pb for _ in range(y)))
        if va > vb:
            y -= 1
        elif vb > va:
            x -= 1
    if y == 0 and x > 0:
        return "A", x, rounds
    if x == 0 and y > 0:
        return "B", y, rounds
    return "draw", 0, rounds
