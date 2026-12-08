"""스킬과 코인 계산.

- 정신력에 따른 앞면 확률
- 코인 n개를 던졌을 때 스킬 위력의 확률 분포
- 공격 단계에서 코인별 위력 분포 (앞 코인들의 앞면이 누적됨)
"""
from __future__ import annotations

from functools import lru_cache
from math import comb
from typing import Dict

from . import rules
from .models import Skill


def heads_probability(sp: int) -> float:
    """앞면 확률 = 50% + 정신력%. 정신력은 -45~45로 자른다."""
    sp = max(rules.SP_MIN, min(rules.SP_MAX, sp))
    return 0.5 + sp / 100.0


@lru_cache(maxsize=4096)
def binomial(n: int, p: float) -> tuple:
    """앞면 개수 k가 나올 확률 목록 (k = 0..n)."""
    return tuple(comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(n + 1))


def power_distribution(base: int, coin_power: int, coins: int, p_heads: float,
                       power_bonus: int = 0) -> Dict[int, float]:
    """코인을 모두 던졌을 때 최종 위력의 분포. 위력은 0 아래로 내려가지 않는다."""
    dist: Dict[int, float] = {}
    for k, pk in enumerate(binomial(coins, p_heads)):
        if pk == 0:
            continue
        v = max(0, base + power_bonus + coin_power * k)
        dist[v] = dist.get(v, 0.0) + pk
    return dist


def skill_power_distribution(skill: Skill, sp: int = 0, coins: int | None = None,
                             power_bonus: int = 0) -> Dict[int, float]:
    n = skill.coins if coins is None else coins
    return power_distribution(skill.base_power, skill.coin_power, n,
                              heads_probability(sp), power_bonus)


def expected_power(skill: Skill, sp: int = 0, power_bonus: int = 0) -> float:
    return sum(v * p for v, p in skill_power_distribution(skill, sp, power_bonus=power_bonus).items())


def coin_hit_powers(skill: Skill, coins: int, sp: int = 0, power_bonus: int = 0) -> list:
    """공격 단계에서 i번째 코인이 맞힐 때 위력의 기댓값 목록.

    공격할 때 코인은 하나씩 던지고, i번째 코인의 위력은
    기본 위력 + (1~i번째 코인 중 앞면 수 × 코인 위력)이다.
    """
    p = heads_probability(sp)
    out = []
    for i in range(1, coins + 1):
        exp = 0.0
        for k, pk in enumerate(binomial(i, p)):
            exp += pk * max(0, skill.base_power + power_bonus + skill.coin_power * k)
        out.append(exp)
    return out


def describe(skill: Skill, sp: int = 0) -> str:
    sign = "+" if skill.coin_power >= 0 else ""
    return (f"{skill.name} [{rules.ATTACK_TYPE_KO.get(skill.attack_type, skill.attack_type)}"
            f"/{rules.SIN_KO.get(skill.sin, skill.sin or '-')}] "
            f"{skill.base_power} {sign}{skill.coin_power} ×{skill.coins}코인 "
            f"(최소 {skill.min_power} · 최대 {skill.max_power} · 기댓값 {expected_power(skill, sp):.1f})")
