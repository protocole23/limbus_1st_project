"""피해량 계산  [위키 Damage Formula].

코인 피해 = 내림( 코인 위력 × (1 + 정적 보정) × (1 + 동적 보정) ), 최소 1, 최소 코인 위력의 5%
정적 보정 = 죄악 내성 보정 + 물리 내성 보정(흐트러짐이면 +1/+1.5/+2 중 큰 값)
          + 공격/방어 레벨 차이 보정 + 합 횟수 × 0.03 (+ 치명타 0.2, 아직 미반영)

패시브와 코인 효과(출혈·화상 등 상태 이상, 동적 보정)는 아직 넣지 않았다.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional

from . import rules
from .clash_calculator import ClashResult, clash
from .models import Skill, Unit
from .skill_calculator import binomial, heads_probability


def level_factor(attack_level: int, defense_level: int) -> float:
    """레벨 차이만 있을 때의 피해 배율 (1 + 보정)."""
    return 1 + rules.level_advantage(attack_level, defense_level)


def static_modifier(skill: Skill, target: Optional[Unit], attacker: Optional[Unit] = None,
                    clash_rounds: float = 0.0, defense_skill: Optional[Skill] = None) -> float:
    mod = clash_rounds * rules.CLASH_COUNT_DAMAGE_BONUS
    if target is not None:
        mod += target.phys_res_mod(skill.attack_type)
        mod += target.sin_res_mod(skill.sin)
        if attacker is not None:
            off = attacker.offense_level(skill)
            dfn = target.level + (defense_skill.defmod if defense_skill is not None else target.defmod)
            mod += rules.level_advantage(off, max(1, dfn))
    return mod


def damage_multiplier(skill: Skill, target: Optional[Unit], clash_rounds: float = 0.0,
                      attacker: Optional[Unit] = None) -> float:
    """내림 전 배율 (1 + 정적 보정). 공격 스킬이 아니면 0."""
    if not skill.is_attack:
        return 0.0
    return 1 + static_modifier(skill, target, attacker, clash_rounds)


def coin_roll_distribution(skill: Skill, coin_index: int, sp: int, power_bonus: int = 0) -> dict:
    """공격 단계 i번째(1부터) 코인의 위력 분포. 앞 코인들의 앞면이 누적된다."""
    p = heads_probability(sp)
    dist: dict = {}
    for k, pk in enumerate(binomial(coin_index, p)):
        v = max(0, skill.base_power + power_bonus + skill.coin_power * k)
        dist[v] = dist.get(v, 0.0) + pk
    return dist


def expected_hit_damage(skill: Skill, coins: int, sp: int, target: Optional[Unit],
                        clash_rounds: float = 0.0, attacker: Optional[Unit] = None,
                        power_bonus: int = 0) -> float:
    """남은 coins개 코인으로 공격할 때 피해 기댓값 (내림·최소 피해 규칙까지 정확히 반영)."""
    if coins <= 0 or not skill.is_attack:
        return 0.0
    mod = static_modifier(skill, target, attacker, clash_rounds)
    total = 0.0
    for i in range(1, coins + 1):
        for v, pv in coin_roll_distribution(skill, i, sp, power_bonus).items():
            total += pv * rules.final_damage(v, mod)
    return total


def roll_hit_damage(skill: Skill, coins: int, sp: int, target: Optional[Unit],
                    clash_rounds: int = 0, attacker: Optional[Unit] = None, power_bonus: int = 0,
                    rng: random.Random | None = None) -> list:
    """공격 단계를 실제로 굴려 코인별 (코인 위력, 피해) 목록을 돌려준다.

    흐트러짐은 코인마다 바뀔 수 있어서 피해는 호출하는 쪽이 코인마다 다시 계산하는 편이 정확하다.
    이 함수는 계산 시점의 상태로 한꺼번에 계산한다.
    """
    rng = rng or random
    if coins <= 0 or not skill.is_attack:
        return []
    p = heads_probability(sp)
    mod = static_modifier(skill, target, attacker, clash_rounds)
    heads, out = 0, []
    for _ in range(coins):
        heads += rng.random() < p
        roll = max(0, skill.base_power + power_bonus + skill.coin_power * heads)
        out.append((roll, rules.final_damage(roll, mod)))
    return out


@dataclass
class ClashForecast:
    clash: ClashResult
    damage_to_b: float      # A가 B에게 주는 피해 기댓값
    damage_to_a: float      # B가 A에게 주는 피해 기댓값

    def summary(self) -> str:
        return (f"{self.clash.summary()}\n"
                f"상대에게 주는 피해 기댓값 {self.damage_to_b:.1f} · 받는 피해 기댓값 {self.damage_to_a:.1f}")


def level_clash_bonus(a: Skill, b: Skill, unit_a: Optional[Unit], unit_b: Optional[Unit]) -> tuple:
    """레벨 차이로 생기는 합 위력 보너스 (A, B)."""
    if unit_a is None or unit_b is None:
        return 0, 0
    la, lb = unit_a.offense_level(a), unit_b.offense_level(b)
    return rules.clash_power_from_levels(la, lb), rules.clash_power_from_levels(lb, la)


def forecast_clash(a: Skill, b: Skill, unit_a: Optional[Unit] = None, unit_b: Optional[Unit] = None,
                   sp_a: Optional[int] = None, sp_b: Optional[int] = None,
                   bonus_a: int = 0, bonus_b: int = 0, use_levels: bool = True) -> ClashForecast:
    """합 결과와 양쪽 피해 기댓값을 한 번에 계산한다."""
    if sp_a is None:
        sp_a = unit_a.sp if unit_a else 0
    if sp_b is None:
        sp_b = unit_b.sp if unit_b else 0
    la, lb = level_clash_bonus(a, b, unit_a, unit_b) if use_levels else (0, 0)
    res = clash(a, b, sp_a, sp_b, bonus_a + la, bonus_b + lb)
    dmg_b = dmg_a = 0.0
    for (side, coins), (p, rounds) in res.outcomes.items():
        if side == "A":
            dmg_b += p * _expected_with_rounds(a, coins, sp_a, unit_b, rounds, unit_a, bonus_a)
        elif side == "B":
            dmg_a += p * _expected_with_rounds(b, coins, sp_b, unit_a, rounds, unit_b, bonus_b)
    return ClashForecast(res, dmg_b, dmg_a)


def _expected_with_rounds(skill, coins, sp, target, rounds, attacker, bonus):
    # 합 횟수 기댓값이 정수가 아니므로 양옆 정수로 선형 보간한다 (내림 때문에 비선형).
    lo = int(rounds)
    frac = rounds - lo
    d_lo = expected_hit_damage(skill, coins, sp, target, lo, attacker, bonus)
    if frac < 1e-9:
        return d_lo
    d_hi = expected_hit_damage(skill, coins, sp, target, lo + 1, attacker, bonus)
    return d_lo * (1 - frac) + d_hi * frac


def forecast_unopposed(a: Skill, target: Optional[Unit] = None, sp: int = 0,
                       attacker: Optional[Unit] = None, bonus: int = 0) -> float:
    """합 없이 일방 공격할 때 피해 기댓값."""
    return expected_hit_damage(a, a.coins, sp, target, 0, attacker, bonus)
