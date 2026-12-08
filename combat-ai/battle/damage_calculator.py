"""피해량 계산.

코인 하나의 피해 = 코인 위력 × 물리 내성 × 죄악 내성 × 레벨 보정 × (1 + 합 횟수 × 3%) × 기타 배율

패시브와 코인 효과(출혈, 화상 등 상태 이상)는 아직 피해에 넣지 않는다.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional

from . import rules
from .clash_calculator import ClashResult, clash
from .models import Skill, Unit
from .skill_calculator import coin_hit_powers, heads_probability


def level_factor(attack_level: int, defense_level: int) -> float:
    d = attack_level - defense_level
    return 1 + d / (abs(d) + rules.LEVEL_DIFF_DIVISOR)


def damage_multiplier(skill: Skill, target: Optional[Unit], clash_rounds: float = 0.0,
                      attacker_level: int = 0, extra: float = 1.0) -> float:
    if not skill.is_attack:
        return 0.0
    m = extra * (1 + clash_rounds * rules.CLASH_COUNT_DAMAGE_BONUS)
    if target is not None:
        m *= target.resist_mult(skill.attack_type)
        m *= target.sin_resist.get(skill.sin, 1.0)
        m *= level_factor(attacker_level, target.level)
    return m


def expected_hit_damage(skill: Skill, coins: int, sp: int, target: Optional[Unit],
                        clash_rounds: float = 0.0, attacker_level: int = 0,
                        power_bonus: int = 0) -> float:
    """남은 코인 coins개로 공격할 때 피해 기댓값 (일방 공격 또는 합 승리 후)."""
    if coins <= 0 or not skill.is_attack:
        return 0.0
    powers = coin_hit_powers(skill, coins, sp, power_bonus)
    return sum(powers) * damage_multiplier(skill, target, clash_rounds, attacker_level)


def roll_hit_damage(skill: Skill, coins: int, sp: int, target: Optional[Unit],
                    clash_rounds: int = 0, attacker_level: int = 0, power_bonus: int = 0,
                    rng: random.Random | None = None) -> list:
    """공격 단계를 실제로 굴려 코인별 피해 목록을 돌려준다."""
    rng = rng or random
    if coins <= 0 or not skill.is_attack:
        return []
    p = heads_probability(sp)
    mult = damage_multiplier(skill, target, clash_rounds, attacker_level)
    heads, out = 0, []
    for _ in range(coins):
        heads += rng.random() < p
        out.append(max(0, skill.base_power + power_bonus + skill.coin_power * heads) * mult)
    return out


@dataclass
class ClashForecast:
    clash: ClashResult
    damage_to_b: float      # A가 B에게 주는 피해 기댓값
    damage_to_a: float      # B가 A에게 주는 피해 기댓값

    def summary(self) -> str:
        return (f"{self.clash.summary()}\n"
                f"상대에게 주는 피해 기댓값 {self.damage_to_b:.1f} · 받는 피해 기댓값 {self.damage_to_a:.1f}")


def forecast_clash(a: Skill, b: Skill, unit_a: Optional[Unit] = None, unit_b: Optional[Unit] = None,
                   sp_a: Optional[int] = None, sp_b: Optional[int] = None,
                   bonus_a: int = 0, bonus_b: int = 0) -> ClashForecast:
    """합 결과와 양쪽 피해 기댓값을 한 번에 계산한다."""
    sp_a = unit_a.sp if sp_a is None and unit_a else (sp_a or 0)
    sp_b = unit_b.sp if sp_b is None and unit_b else (sp_b or 0)
    lv_a = unit_a.level if unit_a else 0
    lv_b = unit_b.level if unit_b else 0
    res = clash(a, b, sp_a, sp_b, bonus_a, bonus_b)
    dmg_b = dmg_a = 0.0
    for (side, coins), (p, rounds) in res.outcomes.items():
        if side == "A":
            dmg_b += p * expected_hit_damage(a, coins, sp_a, unit_b, rounds, lv_a, bonus_a)
        elif side == "B":
            dmg_a += p * expected_hit_damage(b, coins, sp_b, unit_a, rounds, lv_b, bonus_b)
    return ClashForecast(res, dmg_b, dmg_a)


def forecast_unopposed(a: Skill, target: Optional[Unit] = None, sp: int = 0,
                       attacker_level: int = 0, bonus: int = 0) -> float:
    """합 없이 일방 공격할 때 피해 기댓값."""
    return expected_hit_damage(a, a.coins, sp, target, 0.0, attacker_level, bonus)
