"""사이트(planner/) 데이터에서 인격·E.G.O 스킬을 읽어 온다.

- planner/ids-detail.json : 인격 스킬 (동기화 1~4단계), 패시브, 물리 내성
- planner/egos.json       : E.G.O 각성/침식 스킬, 자원 비용, 정신력 비용
- gamedata/identity_extra.json : 위키 인격 문서의 흐트러짐 구간, 방어 레벨 보정, 체력 성장, 스킬 공격 레벨 보정
- gamedata/enemies.json        : 위키 적 문서의 체력·속도·내성·흐트러짐 구간·스킬·슬롯 수
(gamedata는 tools/fetch_wiki_data.py로 다시 받을 수 있다)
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
GAMEDATA_DIR = Path(__file__).resolve().parents[1] / "gamedata"
KNOWLEDGE_DIR = Path(__file__).resolve().parents[1] / "knowledge"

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


def hp_at_level(base: float, growth: float, level: int) -> int:
    """레벨에 따른 최대 체력 (기본 체력 + 성장치 × (레벨 - 1)). 성장치가 없으면 기본값."""
    if not growth or not level:
        return int(base)
    return int(round(base + growth * (level - 1)))


@lru_cache(maxsize=2)
def _gamedata(name: str, gamedata_dir: str) -> dict:
    f = Path(gamedata_dir) / name
    if not f.exists():
        return {}
    with open(f, encoding="utf-8") as fh:
        return json.load(fh)


def load_identities(uptie: int = 4, planner_dir: Path = PLANNER_DIR, level: int = rules.DEFAULT_LEVEL,
                    gamedata_dir: Path = GAMEDATA_DIR) -> Dict[str, Unit]:
    """인격 이름(영문) -> Unit. 위키 보충 데이터가 있으면 흐트러짐 구간·레벨 보정·체력 성장을 반영한다."""
    extra_all = _gamedata("identity_extra.json", str(gamedata_dir)).get("identities", {})
    out: Dict[str, Unit] = {}
    for row in _load("ids-detail.json", str(planner_dir)):
        extra = extra_all.get(row["n"], {})
        xsk = extra.get("skills") or []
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
                xd = extra.get("defense") or {}
                if not skill.is_defense and xd.get("type") in rules.DEFENSE_TYPES:
                    skill = Skill(**{**skill.__dict__, "attack_type": xd["type"]})
                skill = Skill(**{**skill.__dict__, "defmod": int(xd.get("defmod", 0))})
                defense = defense or skill
            else:
                idx = len(skills)
                upd = {}
                if not skill.copies:
                    upd["copies"] = copies[idx] if idx < 3 else 1
                if idx < len(xsk):
                    upd["atkmod"] = int(xsk[idx].get("atkmod", 0))
                    upd["attack_weight"] = int(xsk[idx].get("weight", skill.attack_weight))
                if upd:
                    skill = Skill(**{**skill.__dict__, **upd})
                skills.append(skill)
        spd = [int(x) for x in re.findall(r"\d+", row.get("spd", ""))] or [3, 6]
        res = row.get("res") or []
        resist = {t: _resist(res[i]) if i < len(res) else 1.0 for i, t in enumerate(rules.ATTACK_TYPES)}
        base_hp = extra.get("hp") or _int(row.get("hp"), 70) or 70
        unit = Unit(
            name=row["n"], max_hp=hp_at_level(base_hp, extra.get("hp_growth", 0), level),
            speed_range=(min(spd), max(spd)), skills=skills, defense=defense,
            resist=resist, passives=row.get("ps", []), sinner=_sinner_of(row["n"]),
            pid=int(row.get("pid") or 0), level=level, defmod=int(extra.get("defmod", 0)),
            stagger_thresholds=list(extra.get("stagger") or []),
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


_SP_RE = re.compile(r"Base Value is (\d+(?:\.\d+)?),? raised by (\d+(?:\.\d+)?)%")


def _sp_rule(text: str, default: tuple) -> tuple:
    m = _SP_RE.search(text or "")
    return (float(m.group(1)), float(m.group(2)) / 100) if m else default


def load_enemies(level: int | None = rules.DEFAULT_LEVEL, gamedata_dir: Path = GAMEDATA_DIR) -> Dict[str, Unit]:
    """위키 적 데이터 -> {적 id: Unit}. level이 None이면 위키 기본 체력을 그대로 쓴다."""
    data = _gamedata("enemies.json", str(gamedata_dir)).get("enemies", [])
    out: Dict[str, Unit] = {}
    for e in data:
        attacks, defense = [], None
        for s in e["skills"]:
            sk = Skill(name=s["name"], base_power=s["base"], coin_power=s["coin_power"], coins=s["coins"],
                       attack_type=s["type"], sin=s["sin"], attack_weight=s.get("weight", 1),
                       copies=s.get("copies", 1), atkmod=s.get("atkmod", 0), defmod=s.get("defmod", 0),
                       description=s.get("effect", ""), coin_texts=tuple(s.get("coin_effects", ())))
            if sk.is_attack:
                attacks.append(sk)
            elif defense is None:
                defense = sk
        if not attacks:
            continue
        lv = level if level is not None else (e.get("level") or rules.DEFAULT_LEVEL)
        # 환상체는 보통 정신력이 없다(항상 앞면 50%). 사람 적은 문서에 항목이 없어도 있다고 본다.
        has_sanity = e.get("kind") != "abnormality" or bool(e.get("sp_gain") or e.get("sp_loss"))
        u = Unit(
            name=e["name"], max_hp=hp_at_level(e["hp"], e.get("hp_growth", 0), lv if level is not None else 0),
            speed_range=tuple(e["speed"]), skills=attacks, defense=defense,
            resist=dict(e["resist"]), sin_resist=dict(e["sin_resist"]),
            stagger_thresholds=list(e.get("stagger") or []), level=lv, defmod=e.get("defmod", 0),
            max_actions=e.get("max_actions", 1),
            sp_win=_sp_rule(e.get("sp_gain"), (rules.SP_WIN_BASE, rules.SP_WIN_PER_CLASH)),
            sp_lose=_sp_rule(e.get("sp_loss"), (rules.SP_LOSE_BASE, rules.SP_LOSE_PER_CLASH)),
            has_sanity=has_sanity, faction=e.get("faction", ""), location=e.get("location", ""),
            pid=int(e["id"]) if str(e["id"]).isdigit() else 0,
        )
        out[str(e["id"])] = u
    return out


def find_enemy(query: str, enemies: Dict[str, Unit] | None = None) -> Unit:
    enemies = enemies or load_enemies()
    if query in enemies:
        return enemies[query]
    q = query.lower()
    exact = [u for u in enemies.values() if u.name.lower() == q]
    hits = exact or [u for u in enemies.values() if q in u.name.lower()]
    if not hits:
        raise KeyError(f"적을 찾지 못했어요: {query}")
    return hits[0]


@lru_cache(maxsize=1)
def load_guides() -> Dict[str, dict]:
    """인격별 사용법 요약 (knowledge/identity-guides.json). 키는 load_identities()와 같은 영어 이름."""
    path = KNOWLEDGE_DIR / "identity-guides.json"
    return {g["id"]: g for g in json.loads(path.read_text(encoding="utf-8"))["guides"]}
