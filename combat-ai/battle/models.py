"""전투 계산에 쓰는 데이터 구조."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import rules


@dataclass(frozen=True)
class Skill:
    """스킬 하나. coin_power가 음수면 앞면일 때 위력이 줄어드는 스킬이다."""

    name: str
    base_power: int
    coin_power: int
    coins: int
    attack_type: str = "slash"      # slash / pierce / blunt / guard / evade
    sin: str = ""                   # 죄악 속성 (rules.SINS)
    attack_weight: int = 1          # 공격 가중치 (맞히는 대상 수)
    copies: int = 1                 # 덱에 들어가는 장수
    description: str = ""
    coin_texts: tuple = ()
    is_ego: bool = False

    @property
    def is_attack(self) -> bool:
        return self.attack_type in rules.ATTACK_TYPES

    @property
    def max_power(self) -> int:
        return max(self.base_power, self.base_power + self.coin_power * self.coins)

    @property
    def min_power(self) -> int:
        return max(0, min(self.base_power, self.base_power + self.coin_power * self.coins))


@dataclass(frozen=True)
class Ego:
    name: str
    sinner: str
    risk: str
    cost: Dict[str, int]
    sp_cost: int
    skill: Skill
    corrosion: Optional[Skill] = None


@dataclass
class Unit:
    """전투에 참가하는 유닛 (아군 인격 또는 적)."""

    name: str
    max_hp: int
    speed_range: tuple
    skills: List[Skill]                         # 스킬 1~3 (덱 구성용)
    defense: Optional[Skill] = None
    resist: Dict[str, float] = field(default_factory=lambda: {t: 1.0 for t in rules.ATTACK_TYPES})
    sin_resist: Dict[str, float] = field(default_factory=dict)
    stagger_thresholds: List[float] = field(default_factory=list)  # 최대 체력 대비 비율, 내림차순
    passives: list = field(default_factory=list)
    level: int = 0
    sinner: str = ""
    egos: List[Ego] = field(default_factory=list)
    pid: int = 0

    # 전투 중 상태
    hp: float = 0.0
    sp: int = 0
    stagger_level: int = 0
    speed: int = 0

    def __post_init__(self):
        if not self.hp:
            self.hp = float(self.max_hp)

    @property
    def alive(self) -> bool:
        return self.hp > 0

    def reset(self):
        self.hp = float(self.max_hp)
        self.sp = 0
        self.stagger_level = 0
        self.speed = 0
        self._broken = set()

    def deck(self) -> List[Skill]:
        out: List[Skill] = []
        for s in self.skills:
            out.extend([s] * max(1, s.copies))
        return out

    def resist_mult(self, attack_type: str) -> float:
        if self.stagger_level:
            return rules.STAGGER_RESIST.get(self.stagger_level, 3.0)
        return self.resist.get(attack_type, 1.0)

    def apply_damage(self, amount: float) -> int:
        """체력 피해를 주고 새로 넘은 흐트러짐 구간 수를 돌려준다."""
        before = self.hp / self.max_hp
        self.hp = max(0.0, self.hp - amount)
        after = self.hp / self.max_hp
        broken = getattr(self, "_broken", set())
        crossed = 0
        for i, th in enumerate(self.stagger_thresholds):
            if i not in broken and before > th >= after:
                broken.add(i)
                crossed += 1
        self._broken = broken
        if crossed and self.alive:
            self.stagger_level = min(3, self.stagger_level + crossed)
        return crossed

    def change_sp(self, delta: int):
        self.sp = max(rules.SP_MIN, min(rules.SP_MAX, self.sp + delta))
