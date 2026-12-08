"""사이트(planner/) 데이터에서 인격·E.G.O 스킬을 읽어 온다.

- planner/ids-detail.json : 인격 스킬 (동기화 1~4단계), 패시브, 물리 내성
- planner/egos.json       : E.G.O 각성/침식 스킬, 자원 비용, 정신력 비용
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from . import rules
from .models import Ego, Skill, Unit

PLANNER_DIR = Path(__file__).resolve().parents[2] / "planner"

SINNERS = ("Yi Sang", "Faust", "Don Quixote", "Ryōshū", "Meursault", "Hong Lu",
           "Heathcliff", "Ishmael", "Rodion", "Sinclair", "Outis", "Gregor")


def _int(v, default=0) -> int:
    m = re.search(r"-?\d+", str(v or ""))
    return int(m.group()) if m else default


def _resist(v) -> float:
    s = str(v or "").strip().lower().rstrip(".")
    if s.startswith("ineff"):
        s = "ineff"
    if s in rules.RESIST_MULT:
        return rules.RESIST_MULT[s]
    try:
        return float(s)
    except ValueError:
        return 1.0


def _type(v) -> str:
    t = str(v or "").strip().lower()
    return "guard" if t == "defense" else t


def _sinner_of(name: str) -> str:
    for s in SINNERS:
        if name.endswith(s):
            return s
    return ""


def _pick_uptie(levels: dict, uptie: int) -> dict:
    keys = sorted(levels, key=int)
    avail = [k for k in keys if int(k) <= uptie]
    return levels[avail[-1] if avail else keys[0]]


@lru_cache(maxsize=4)
def _load(name: str, planner_dir: str) -> list:
    with open(Path(planner_dir) / name, encoding="utf-8") as f:
        return json.load(f)


def load_identities(uptie: int = 4, planner_dir: Path = PLANNER_DIR) -> Dict[str, Unit]:
    """인격 이름(영문) -> Unit. 체력·속도는 위키 표기값 그대로다."""
    out: Dict[str, Unit] = {}
    for row in _load("ids-detail.json", str(planner_dir)):
        skills: List[Skill] = []
        defense: Optional[Skill] = None
        copies = list(rules.DEFAULT_SKILL_COPIES)
        for sk in row.get("sk", []):
            u = _pick_uptie(sk["u"], uptie)
            coins = _int(sk.get("coin")) or max(1, len(u.get("c") or [])) or 1
            skill = Skill(
                name=u.get("nm") or sk.get("en", ""),
                base_power=_int(u.get("bp")),
                coin_power=_int(u.get("cp")),
                coins=coins,
                attack_type=_type(sk.get("type")),
                sin=(sk.get("sin") or "").lower(),
                attack_weight=_int(sk.get("atk"), 1) or 1,
                copies=_int(sk.get("amt"), 0),
                description=u.get("d", ""),
                coin_texts=tuple(u.get("c") or ()),
            )
            if sk.get("slot") == "수비":
                defense = defense or skill
            else:
                if not skill.copies:
                    idx = len(skills)
                    skill = Skill(**{**skill.__dict__, "copies": copies[idx] if idx < 3 else 1})
                skills.append(skill)
        spd = [int(x) for x in re.findall(r"\d+", row.get("spd", ""))] or [3, 6]
        res = row.get("res") or []
        resist = {t: _resist(res[i]) if i < len(res) else 1.0 for i, t in enumerate(rules.ATTACK_TYPES)}
        unit = Unit(
            name=row["n"], max_hp=_int(row.get("hp"), 70) or 70,
            speed_range=(min(spd), max(spd)), skills=skills, defense=defense,
            resist=resist, passives=row.get("ps", []), sinner=_sinner_of(row["n"]),
            pid=int(row.get("pid") or 0),
        )
        out[unit.name] = unit
    return out


def load_egos(uptie: int = 4, planner_dir: Path = PLANNER_DIR) -> Dict[str, Ego]:
    out: Dict[str, Ego] = {}
    for row in _load("egos.json", str(planner_dir)):
        def mk(key):
            levels = (row.get("skill") or {}).get(key)
            if not levels:
                return None
            u = _pick_uptie(levels, uptie)
            return Skill(
                name=u.get("nm") or row.get("kn", ""), base_power=_int(u.get("bp")),
                coin_power=_int(u.get("cp")), coins=_int(u.get("coin"), 1) or 1,
                attack_type=_type(u.get("type")), sin=(u.get("sin") or row.get("sin", "")).lower(),
                description=u.get("d", ""), coin_texts=tuple(u.get("c") or ()), is_ego=True,
            )
        a = mk("a")
        if a is None:
            continue
        cost = {k.lower(): _int(v) for k, v in (row.get("cost") or {}).items() if _int(v)}
        san = row.get("san") or [0]
        out[row["n"]] = Ego(name=row.get("kn") or row["n"], sinner=row.get("s", ""),
                            risk=row.get("risk", ""), cost=cost, sp_cost=_int(san[0]),
                            skill=a, corrosion=mk("c"))
    return out


def find_identity(query: str, identities: Dict[str, Unit] | None = None) -> Unit:
    """영문 이름 일부로 인격을 찾는다 (예: 'LCB Sinner Don Quixote', 'W Corp. L3 Cleanup Agent Ishmael')."""
    identities = identities or load_identities()
    q = query.lower()
    exact = [u for n, u in identities.items() if n.lower() == q]
    if exact:
        return exact[0]
    hits = [u for n, u in identities.items() if q in n.lower()]
    if not hits:
        raise KeyError(f"인격을 찾지 못했어요: {query}")
    return hits[0]


def attach_egos(unit: Unit, egos: Dict[str, Ego] | None = None) -> Unit:
    egos = egos or load_egos()
    unit.egos = [e for e in egos.values() if e.sinner == unit.sinner]
    return unit
