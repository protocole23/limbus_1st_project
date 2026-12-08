"""전투 규칙 상수와 공식.

출처: 림버스 위키(limbuscompany.wiki.gg)의 Battles, Damage Formula, Sanity, Skills 문서.
"추정" 표시가 붙은 값은 위키에서 확인하지 못한 값이라 실제 플레이 기록과 비교해 조정해야 한다.
"""
from __future__ import annotations

import math

# 정신력(SP) 범위와 앞면 확률: P(앞면) = 50% + SP%  [위키 Sanity]
SP_MIN = -45
SP_MAX = 45

# 합이 같은 값으로 끝없이 비기는 것을 막는 안전장치
MAX_CLASH_ROUNDS = 99

# 합 횟수 1회당 정적 피해 보정 +0.03  [위키 Damage Formula]
CLASH_COUNT_DAMAGE_BONUS = 0.03

# 내성 표기 배율
RESIST_MULT = {
    "fatal": 2.0, "weak": 1.5, "normal": 1.0, "endure": 0.75, "ineff": 0.5, "immune": 0.0,
}

# 흐트러짐 단계별 물리 내성 보정: 흐트러짐 +1.0, 흐트러짐+ +1.5, 흐트러짐++ +2.0  [위키 Damage Formula]
STAGGER_RES_MOD = {1: 1.0, 2: 1.5, 3: 2.0}
# 표시용 배율 (x2 / x2.5 / x3)
STAGGER_RESIST = {k: 1 + v for k, v in STAGGER_RES_MOD.items()}

# 공격 레벨 - 방어 레벨 차이 보정: d / (|d| + 25)  [위키 Damage Formula]
LEVEL_DIFF_DIVISOR = 25
# 레벨 차이 3당 합 위력 +1  [위키 Skills: 수비 스킬 기준. 합에도 같다고 가정 — 추정]
LEVELS_PER_CLASH_POWER = 3

# 최종 피해는 내림, 최소 1, 그리고 코인 위력의 5% 이상  [위키 Damage Formula]
MIN_DAMAGE_RATIO = 0.05

# 정신력 변화  [위키 적 문서의 "Factors Affecting Sanity"에서 가장 흔한 값. 수감자 값은 추정]
SP_WIN_BASE = 10          # 합 승리: 10 × (1 + 0.2 × (합 횟수 - 1))
SP_WIN_PER_CLASH = 0.2
SP_LOSE_BASE = 3          # 합 패배: 3 × (1 + 0.1 × (합 횟수 - 1))
SP_LOSE_PER_CLASH = 0.1
SP_ON_KILL = 10           # 추정
SP_ON_ALLY_DEATH = -10    # 추정

# 스킬 사용 1회당 얻는 죄악 자원 (추정, 공명 보너스 미반영)
SIN_PER_SKILL_USE = 1

SINS = ("wrath", "lust", "sloth", "gluttony", "gloom", "pride", "envy")
SIN_KO = {
    "wrath": "분노", "lust": "색욕", "sloth": "나태", "gluttony": "탐식",
    "gloom": "우울", "pride": "오만", "envy": "질투",
}
ATTACK_TYPES = ("slash", "pierce", "blunt")
DEFENSE_TYPES = ("guard", "evade", "counter")
ATTACK_TYPE_KO = {"slash": "참격", "pierce": "관통", "blunt": "타격",
                  "guard": "수비", "evade": "회피", "counter": "반격"}

# 인격 덱 구성: 스킬 1 ×3, 스킬 2 ×2, 스킬 3 ×1. 매 턴 2장을 보여 준다
DEFAULT_SKILL_COPIES = (3, 2, 1)
HAND_SIZE = 2

# 기본 레벨 (양쪽 같으면 레벨 보정 0)
DEFAULT_LEVEL = 55


def res_modifier(x: float) -> float:
    """내성 배율 → 정적 피해 보정.  x<=0: -0.5,  x<1: (x-1)/2,  x>=1: x-1  [위키 Damage Formula]

    즉 저항(x0.5)은 피해 -25%, 면역(x0)은 -50%다.
    """
    if x <= 0:
        return -0.5
    if x < 1:
        return (x - 1) / 2
    return x - 1


def level_advantage(offense: int, defense: int) -> float:
    d = offense - defense
    return d / (abs(d) + LEVEL_DIFF_DIVISOR)


def clash_power_from_levels(offense: int, defense: int) -> int:
    """레벨이 높은 쪽이 얻는 합 위력 (차이 3당 +1)."""
    d = offense - defense
    return int(d / LEVELS_PER_CLASH_POWER) if d > 0 else 0


def final_damage(coin_roll: float, static_mod: float, dynamic_mod: float = 0.0) -> int:
    """코인 위력 × (1 + 정적 보정) × (1 + 동적 보정), 내림, 최소 1·최소 위력의 5%."""
    if coin_roll <= 0:
        return 0
    dmg = coin_roll * (1 + static_mod) * (1 + dynamic_mod)
    dmg = max(dmg, MIN_DAMAGE_RATIO * coin_roll)
    return max(1, math.floor(dmg + 1e-9))


def sp_on_clash_win(clash_count: int, base: float = SP_WIN_BASE, per: float = SP_WIN_PER_CLASH) -> int:
    return round(base * (1 + per * max(0, clash_count - 1)))


def sp_on_clash_lose(clash_count: int, base: float = SP_LOSE_BASE, per: float = SP_LOSE_PER_CLASH) -> int:
    return -round(base * (1 + per * max(0, clash_count - 1)))
