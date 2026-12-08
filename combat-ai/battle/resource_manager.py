"""죄악 자원, 공명, E.G.O 비용, 패시브 발동 조건."""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Sequence

from . import rules
from .models import Ego, Skill


class SinResources:
    def __init__(self, initial: Dict[str, int] | None = None):
        self.amount: Dict[str, int] = {s: 0 for s in rules.SINS}
        for k, v in (initial or {}).items():
            self.amount[k] = int(v)

    def gain_from_skills(self, skills: Iterable[Skill]):
        for s in skills:
            if s.sin in self.amount and not s.is_ego:
                self.amount[s.sin] += rules.SIN_PER_SKILL_USE

    def can_afford(self, cost: Dict[str, int]) -> bool:
        return all(self.amount.get(k, 0) >= v for k, v in cost.items())

    def spend(self, cost: Dict[str, int]) -> bool:
        if not self.can_afford(cost):
            return False
        for k, v in cost.items():
            self.amount[k] -= v
        return True

    def missing(self, cost: Dict[str, int]) -> Dict[str, int]:
        return {k: v - self.amount.get(k, 0) for k, v in cost.items() if self.amount.get(k, 0) < v}

    def as_vector(self) -> List[int]:
        return [self.amount[s] for s in rules.SINS]

    def __repr__(self):
        parts = [f"{rules.SIN_KO[s]} {n}" for s, n in self.amount.items() if n]
        return "죄악 자원(" + (", ".join(parts) or "없음") + ")"


def resonance(chain: Sequence[Skill]) -> Dict[str, int]:
    """스킬 연결 순서에서 같은 죄악이 연달아 이어진 최대 길이 (죄악 공명)."""
    best: Dict[str, int] = {}
    prev, run = None, 0
    for s in chain:
        if s.sin and s.sin == prev:
            run += 1
        else:
            prev, run = s.sin, 1
        if s.sin:
            best[s.sin] = max(best.get(s.sin, 0), run)
    return best


_REQ = re.compile(r"(공명|보유)\s*(\d+)")


def passive_active(passive: dict, chain: Sequence[Skill], resources: "SinResources | None" = None) -> bool:
    """인격 패시브 조건이 충족되는지.

    '공명 N': 이번 턴 스킬 연결에서 같은 죄악이 N개 이상 연달아 이어짐
    '보유 N': 해당 죄악 자원을 N개 이상 가지고 있음
    """
    m = _REQ.search(passive.get("req", "") or "")
    sin = passive.get("sin")
    if not m or not sin:
        return False
    kind, need = m.group(1), int(m.group(2))
    if kind == "공명":
        return resonance(chain).get(sin, 0) >= need
    return resources is not None and resources.amount.get(sin, 0) >= need


def ego_usable(ego: Ego, res: SinResources, sp: int) -> bool:
    return res.can_afford(ego.cost) and sp - ego.sp_cost >= rules.SP_MIN
