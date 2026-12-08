"""계산기 검증.

1. 위키 계산 예시 (validation/cases/wiki_examples.json) — 공식이 문서와 같은지
2. 실제 게임 관측값 (validation/cases/*.json 중 kind가 clash_forecast / damage / clash_result)
   - clash_forecast: 게임 화면의 합 예측 %와 계산기의 첫 판 승률 비교
   - damage: 코인 하나의 실제 피해 숫자와 계산값 비교
   - clash_result: 실제 합 승패 기록으로 예측 보정(구간별 예측 승률 vs 실제 승률, Brier 점수)
3. 자체 일관성 — 시뮬레이터에서 굴린 합 결과 빈도가 계산기 확률과 같은지

    python main.py validate
    python main.py validate --cases validation/cases/my_observations.json
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from battle import rules
from battle.clash_calculator import clash, simulate_clash
from battle.damage_calculator import level_clash_bonus, static_modifier
from battle.models import Skill, Unit
from battle.skill_calculator import heads_probability

CASES_DIR = Path(__file__).resolve().parent / "cases"


@dataclass
class CaseResult:
    name: str
    kind: str
    expected: float
    got: float
    ok: bool
    note: str = ""


@dataclass
class Report:
    results: List[CaseResult] = field(default_factory=list)
    calibration: Optional[dict] = None
    skipped_examples: int = 0

    @property
    def passed(self) -> int:
        return sum(r.ok for r in self.results)

    def lines(self) -> List[str]:
        out = []
        for r in self.results:
            mark = "통과" if r.ok else "불일치"
            out.append(f"[{mark}] {r.kind:<15} {r.name}: 기대 {r.expected:g} · 계산 {r.got:g}"
                       + (f" ({r.note})" if r.note else ""))
        out.append(f"합계: {len(self.results)}개 중 {self.passed}개 통과")
        if self.skipped_examples:
            out.append(f"형식 예시 항목 {self.skipped_examples}개는 건너뜀 (example: true)")
        if self.calibration:
            c = self.calibration
            out.append(f"합 결과 기록 {c['n']}개 · Brier {c['brier']:.3f} (0에 가까울수록 좋음, 동전 던지기 0.25)")
            for b in c["bins"]:
                out.append(f"  예측 {b['lo']:.0%}~{b['hi']:.0%}: {b['n']}개, 예측 평균 {b['pred']:.0%}, 실제 {b['obs']:.0%}")
        return out


def _wiki_case(c: dict) -> CaseResult:
    k = c["kind"]
    tol = c.get("tol", 1e-6)
    if k == "heads":
        got = heads_probability(c["sp"])
    elif k == "static_mod":
        u = Unit("t", 100, (1, 1), [], resist={t: c["phys"] for t in rules.ATTACK_TYPES},
                 sin_resist={"wrath": c["sin"]})
        u.stagger_level = c.get("stagger", 0)
        got = static_modifier(Skill("s", 1, 0, 1, "slash", "wrath"), u)
    elif k == "level":
        got = rules.level_advantage(10 + c["diff"], 10) if c["diff"] >= 0 else rules.level_advantage(10, 10 - c["diff"])
    elif k == "min_damage":
        got = rules.final_damage(c["roll"], c["static"])
    elif k == "crit_vs_clash":
        got = c["clash_count"] * rules.CLASH_COUNT_DAMAGE_BONUS
    else:
        raise ValueError(k)
    return CaseResult(c["name"], k, c["expected"], round(got, 4), abs(got - c["expected"]) <= tol)


def _units(c: dict):
    from battle.data_loader import find_enemy, find_identity, load_enemies, load_identities
    ally = find_identity(c["ally"], load_identities(c.get("uptie", 4), level=c.get("level_ally", rules.DEFAULT_LEVEL)))
    ally.sp = c.get("ally_sp", 0)
    a_skill = ally.skills[c["ally_skill"] - 1]
    enemy = find_enemy(str(c["enemy_id"]), load_enemies(c.get("level_enemy", rules.DEFAULT_LEVEL)))
    enemy.sp = c.get("enemy_sp", 0)
    e_skill = None
    if "enemy_skill" in c:
        want = str(c["enemy_skill"]).lower()
        e_skill = next((s for s in enemy.skills if s.name.lower() == want), None)
        if e_skill is None and want.isdigit():
            e_skill = enemy.skills[int(want) - 1]
    return ally, a_skill, enemy, e_skill


def _observed_case(c: dict, preds: list) -> Optional[CaseResult]:
    k = c["kind"]
    ally, a_skill, enemy, e_skill = _units(c)
    if k == "clash_forecast":
        ba, bb = level_clash_bonus(a_skill, e_skill, ally, enemy)
        r = clash(a_skill, e_skill, ally.sp, enemy.sp, ba, bb)
        got = r.first_round_win * 100
        tol = c.get("tol", 1.0)
        return CaseResult(f"{ally.name} {a_skill.name} vs {enemy.name} {e_skill.name}", k,
                          c["observed_percent"], round(got, 1), abs(got - c["observed_percent"]) <= tol,
                          f"비김 {r.first_round_tie * 100:.1f}%")
    if k == "damage":
        enemy.stagger_level = c.get("stagger_level", 0)
        mod = static_modifier(a_skill, enemy, ally, c.get("clash_count", 0))
        got = rules.final_damage(c["coin_roll"], mod)
        return CaseResult(f"{ally.name} {a_skill.name} → {enemy.name} 코인 {c['coin_roll']}", k,
                          c["observed_damage"], got, abs(got - c["observed_damage"]) <= c.get("tol", 0),
                          f"정적 보정 {mod:+.3f}")
    if k == "clash_result":
        ba, bb = level_clash_bonus(a_skill, e_skill, ally, enemy)
        p = clash(a_skill, e_skill, ally.sp, enemy.sp, ba, bb).win
        preds.append((p, 1.0 if c["observed_win"] else 0.0))
        return None
    raise ValueError(k)


def _calibration(preds: list, n_bins: int = 5) -> Optional[dict]:
    if not preds:
        return None
    brier = sum((p - o) ** 2 for p, o in preds) / len(preds)
    bins = []
    for b in range(n_bins):
        lo, hi = b / n_bins, (b + 1) / n_bins
        sel = [(p, o) for p, o in preds if lo <= p < hi or (b == n_bins - 1 and p == 1.0)]
        if sel:
            bins.append({"lo": lo, "hi": hi, "n": len(sel), "pred": sum(p for p, _ in sel) / len(sel),
                         "obs": sum(o for _, o in sel) / len(sel)})
    return {"n": len(preds), "brier": brier, "bins": bins}


def self_consistency(n: int = 4000, seed: int = 0) -> List[CaseResult]:
    """시뮬레이터의 합 굴림 빈도 vs 계산기 확률 (오차 3표준편차 이내면 통과)."""
    rng = random.Random(seed)
    pairs = [((3, 3, 3), (6, 2, 3), 20, -10), ((4, 7, 1), (5, 3, 2), 0, 0), ((20, -5, 2), (16, 0, 1), -20, 0),
             ((3, 4, 4), (8, 8, 1), 45, -45)]
    out = []
    for a, b, spa, spb in pairs:
        A, B = Skill("A", *a), Skill("B", *b)
        exact = clash(A, B, spa, spb).win
        wins = sum(simulate_clash(A, B, spa, spb, rng=rng)[0] == "A" for _ in range(n))
        freq = wins / n
        sd = max(1e-9, (exact * (1 - exact) / n) ** 0.5)
        out.append(CaseResult(f"{a} vs {b} (정신력 {spa}/{spb})", "self_check", round(exact, 4), round(freq, 4),
                              abs(freq - exact) <= 3 * sd + 1e-9))
    return out


def run(case_files: Optional[List[Path]] = None, include_self_check: bool = True) -> Report:
    files = case_files or sorted(CASES_DIR.glob("*.json"))
    rep = Report()
    preds: list = []
    for f in files:
        data = json.loads(Path(f).read_text(encoding="utf-8"))
        for c in data.get("cases", []):
            if c.get("example"):
                rep.skipped_examples += 1
                continue
            if c["kind"] in ("clash_forecast", "damage", "clash_result"):
                r = _observed_case(c, preds)
            else:
                r = _wiki_case(c)
            if r is not None:
                rep.results.append(r)
    if include_self_check:
        rep.results += self_consistency()
    rep.calibration = _calibration(preds)
    return rep
