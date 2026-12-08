"""가상 전투 시뮬레이터 (게임과 연결되지 않는 학습용 환경).

실제 게임을 단순화한 규칙:
- 매 턴 유닛마다 속도를 굴리고, 덱(스킬1 ×3, 스킬2 ×2, 스킬3 ×1)에서 스킬 2장을 보여 준다.
- 아군은 유닛마다 [보이는 스킬 2장 / E.G.O / 수비 스킬] 중 하나와 공격할 적을 고른다.
- 적이 그 아군을 노리고 있거나, 아군 속도가 그 적보다 빠르면 합이 일어난다 (합 가로채기).
- 나머지 공격은 일방 공격이다. 행동은 속도가 빠른 순서로 처리한다.
- 수비 스킬은 그 아군을 노리는 첫 공격과 합한다. 이기면 피해를 받지 않고, 공격은 하지 않는다.
- 체력이 흐트러짐 구간을 넘으면 흐트러짐 상태가 되어 다음 턴이 끝날 때까지 행동하지 못하고 내성이 취약이 된다.

아직 넣지 않은 것: 패시브 효과, 상태 이상(출혈·화상 등), 광역 공격(공격 가중치), 실제 적 데이터.
"""
from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from battle import rules
from battle.clash_calculator import simulate_clash
from battle.damage_calculator import (forecast_clash, forecast_unopposed, roll_hit_damage)
from battle.models import Ego, Skill, Unit
from battle.resource_manager import SinResources, ego_usable
from battle.skill_calculator import expected_power

# 행동 선택지
CHOICE_SKILL_1 = 0
CHOICE_SKILL_2 = 1
CHOICE_EGO = 2
CHOICE_DEFENSE = 3
N_CHOICES = 4
CHOICE_KO = {0: "스킬 A", 1: "스킬 B", 2: "E.G.O", 3: "수비"}

DEFAULT_STAGGER = (0.65, 0.35)   # 흐트러짐 구간 (추정, 실제 값은 인격·적마다 다름)


@dataclass
class TurnEvents:
    kills: int = 0
    ally_deaths: int = 0
    clash_wins: int = 0
    clash_losses: int = 0
    damage_dealt: float = 0.0
    damage_taken: float = 0.0
    egos_used: int = 0
    unnecessary_egos: int = 0
    invalid_actions: int = 0
    staggers_dealt: int = 0
    log: List[str] = field(default_factory=list)


@dataclass
class Intent:
    """이번 턴 한 유닛의 행동."""
    side: str                 # "ally" / "enemy"
    idx: int
    skill: Skill
    target: int               # 상대편 인덱스 (수비면 -1)
    choice: int = 0
    ego: Optional[Ego] = None
    partner: Optional["Intent"] = None   # 합 상대
    done: bool = False


class BattleSim:
    def __init__(self, allies: Sequence[Unit], enemies: Sequence[Unit], max_turns: int = 30,
                 seed: Optional[int] = None):
        self.template_allies = [copy.deepcopy(u) for u in allies]
        self.template_enemies = [copy.deepcopy(u) for u in enemies]
        self.max_turns = max_turns
        self.rng = random.Random(seed)
        self.reset()

    # ------------------------------------------------------------------ 상태
    def reset(self, seed: Optional[int] = None):
        if seed is not None:
            self.rng.seed(seed)
        self.allies = [copy.deepcopy(u) for u in self.template_allies]
        self.enemies = [copy.deepcopy(u) for u in self.template_enemies]
        for u in self.allies + self.enemies:
            u.reset()
            if not u.stagger_thresholds:
                u.stagger_thresholds = list(DEFAULT_STAGGER)
            u._stagger_turns = 0
        self.resources = SinResources()
        self.turn = 0
        self.result: Optional[str] = None     # "win" / "lose" / "timeout"
        self._start_turn()

    def _start_turn(self):
        self.turn += 1
        self.hands: Dict[int, List[Skill]] = {}
        for i, u in enumerate(self.allies):
            u.speed = self.rng.randint(*u.speed_range) if u.alive else 0
            self.hands[i] = self._draw(u)
        self.enemy_intents: List[Optional[Intent]] = []
        for j, e in enumerate(self.enemies):
            e.speed = self.rng.randint(*e.speed_range) if e.alive else 0
            targets = [i for i, a in enumerate(self.allies) if a.alive]
            if not e.alive or e.stagger_level or not targets:
                self.enemy_intents.append(None)
                continue
            skill = self.rng.choice(self._draw(e))
            self.enemy_intents.append(Intent("enemy", j, skill, self.rng.choice(targets)))

    def _draw(self, u: Unit) -> List[Skill]:
        deck = [s for s in u.deck() if s.is_attack] or u.skills
        return [self.rng.choice(deck) for _ in range(rules.HAND_SIZE)]

    @property
    def done(self) -> bool:
        return self.result is not None

    # ------------------------------------------------------------------ 행동 검사
    def best_ego(self, i: int) -> Optional[Ego]:
        u = self.allies[i]
        usable = [e for e in u.egos if e.skill.is_attack and ego_usable(e, self.resources, u.sp)]
        return max(usable, key=lambda e: expected_power(e.skill, u.sp), default=None)

    def can_act(self, i: int) -> bool:
        u = self.allies[i]
        return u.alive and not u.stagger_level

    def valid_choice(self, i: int, choice: int) -> bool:
        if not self.can_act(i):
            return False
        if choice in (CHOICE_SKILL_1, CHOICE_SKILL_2):
            return choice < len(self.hands[i])
        if choice == CHOICE_EGO:
            return self.best_ego(i) is not None
        if choice == CHOICE_DEFENSE:
            return self.allies[i].defense is not None
        return False

    def valid_target(self, j: int) -> bool:
        return 0 <= j < len(self.enemies) and self.enemies[j].alive

    def skill_for(self, i: int, choice: int) -> Optional[Skill]:
        if choice in (CHOICE_SKILL_1, CHOICE_SKILL_2):
            return self.hands[i][choice]
        if choice == CHOICE_EGO:
            e = self.best_ego(i)
            return e.skill if e else None
        if choice == CHOICE_DEFENSE:
            return self.allies[i].defense
        return None

    def would_clash(self, i: int, j: int) -> bool:
        """아군 i가 적 j를 공격하면 합이 일어나는지 (다른 아군 선택은 무시한 단독 판정)."""
        e_int = self.enemy_intents[j] if j < len(self.enemy_intents) else None
        if e_int is None:
            return False
        return e_int.target == i or self.allies[i].speed > self.enemies[j].speed

    def forecast(self, i: int, choice: int, j: int) -> Dict[str, float]:
        """선택지 하나의 예상 결과 (계산기 기반). 정책·보상 설계에 쓴다."""
        skill = self.skill_for(i, choice)
        a, e = self.allies[i], self.enemies[j]
        if skill is None or not e.alive:
            return {"win": 0.0, "dealt": 0.0, "taken": 0.0, "clash": 0.0}
        if choice == CHOICE_DEFENSE:
            incoming = [x for x in self.enemy_intents if x and x.target == i]
            if not incoming:
                return {"win": 0.0, "dealt": 0.0, "taken": 0.0, "clash": 0.0}
            f = forecast_clash(skill, incoming[0].skill, a, self.enemies[incoming[0].idx])
            return {"win": f.clash.win, "dealt": 0.0, "taken": f.damage_to_a, "clash": 1.0}
        if self.would_clash(i, j):
            f = forecast_clash(skill, self.enemy_intents[j].skill, a, e)
            return {"win": f.clash.win, "dealt": f.damage_to_b, "taken": f.damage_to_a, "clash": 1.0}
        dealt = forecast_unopposed(skill, e, a.sp, a.level)
        return {"win": 0.0, "dealt": dealt, "taken": 0.0, "clash": 0.0}

    # ------------------------------------------------------------------ 진행
    def step(self, actions: Sequence[tuple]) -> TurnEvents:
        """actions[i] = (choice, target). 행동할 수 없는 아군의 값은 무시한다."""
        ev = TurnEvents()
        if self.done:
            return ev
        intents: List[Intent] = []
        chain: List[Skill] = []
        for i, u in enumerate(self.allies):
            if not self.can_act(i):
                continue
            choice, target = actions[i] if i < len(actions) else (0, 0)
            if not self.valid_choice(i, choice):
                ev.invalid_actions += 1
                choice = CHOICE_SKILL_1
            if choice != CHOICE_DEFENSE and not self.valid_target(target):
                ev.invalid_actions += int(choice != CHOICE_DEFENSE)
                target = next(j for j, e in enumerate(self.enemies) if e.alive)
            ego = None
            if choice == CHOICE_EGO:
                ego = self.best_ego(i)
                best_skill = max(forecast_unopposed(s, self.enemies[target], u.sp) for s in self.hands[i])
                if forecast_unopposed(ego.skill, self.enemies[target], u.sp) <= best_skill:
                    ev.unnecessary_egos += 1
                self.resources.spend(ego.cost)
                u.change_sp(-ego.sp_cost)
                ev.egos_used += 1
            skill = self.skill_for(i, choice) if ego is None else ego.skill
            intents.append(Intent("ally", i, skill, -1 if choice == CHOICE_DEFENSE else target, choice, ego))
            chain.append(skill)

        enemy_intents = [x for x in self.enemy_intents if x is not None]
        # 합 짝짓기: 속도가 빠른 아군부터
        for it in sorted(intents, key=lambda x: -self.allies[x.idx].speed):
            if it.choice == CHOICE_DEFENSE:
                tgt = next((e for e in enemy_intents if e.target == it.idx and e.partner is None), None)
            else:
                e = self.enemy_intents[it.target]
                ok = e is not None and e.partner is None and (
                    e.target == it.idx or self.allies[it.idx].speed > self.enemies[it.target].speed)
                tgt = e if ok else None
            if tgt is not None:
                it.partner, tgt.partner = tgt, it
                if it.choice != CHOICE_DEFENSE and tgt.target != it.idx:
                    tgt.target = it.idx       # 가로채기: 적의 공격 대상이 바뀜
        self.resources.gain_from_skills(chain)

        everyone = intents + enemy_intents
        order = sorted(everyone, key=lambda x: (-self._unit(x).speed, self.rng.random()))
        for it in order:
            if it.done:
                continue
            self._resolve(it, ev)
            if self._check_end():
                break
        self._end_turn()
        return ev

    def _unit(self, it: Intent) -> Unit:
        return self.allies[it.idx] if it.side == "ally" else self.enemies[it.idx]

    def _target_unit(self, it: Intent) -> Optional[Unit]:
        if it.target < 0:
            return None
        pool = self.enemies if it.side == "ally" else self.allies
        return pool[it.target] if it.target < len(pool) else None

    def _can_still_act(self, it: Intent) -> bool:
        u = self._unit(it)
        return u.alive and not u.stagger_level

    def _resolve(self, it: Intent, ev: TurnEvents):
        it.done = True
        p = it.partner
        if p is not None:
            p.done = True
        actor_ok = self._can_still_act(it)
        partner_ok = p is not None and self._can_still_act(p)
        if p is not None and actor_ok and partner_ok:
            self._clash(it, p, ev)
        elif actor_ok and it.skill.is_attack:
            self._hit(it, it.skill.coins, 0, ev)
        elif p is not None and partner_ok and p.skill.is_attack:
            self._hit(p, p.skill.coins, 0, ev)

    def _clash(self, a: Intent, b: Intent, ev: TurnEvents):
        ua, ub = self._unit(a), self._unit(b)
        winner, coins, rounds = simulate_clash(a.skill, b.skill, ua.sp, ub.sp, rng=self.rng)
        if winner == "draw":
            ev.log.append(f"{ua.name} vs {ub.name}: 무승부")
            return
        w, l = (a, b) if winner == "A" else (b, a)
        uw, ul = self._unit(w), self._unit(l)
        uw.change_sp(rules.SP_ON_CLASH_WIN)
        ul.change_sp(rules.SP_ON_CLASH_LOSE)
        if w.side == "ally":
            ev.clash_wins += 1
        else:
            ev.clash_losses += 1
        ev.log.append(f"합 {rounds}회: {uw.name}({w.skill.name}) 승리 → {ul.name}({l.skill.name})")
        if w.skill.is_attack:
            w.target = l.idx
            self._hit(w, coins, rounds, ev)

    def _hit(self, it: Intent, coins: int, rounds: int, ev: TurnEvents):
        actor, target = self._unit(it), self._target_unit(it)
        if target is None or not target.alive:
            return
        for dmg in roll_hit_damage(it.skill, coins, actor.sp, target, rounds, actor.level, rng=self.rng):
            if not target.alive:
                break
            dmg = min(dmg, target.hp)
            crossed = target.apply_damage(dmg)
            if crossed:
                target._stagger_turns = 2
            if it.side == "ally":
                ev.damage_dealt += dmg
                ev.staggers_dealt += crossed
            else:
                ev.damage_taken += dmg
        if not target.alive:
            actor.change_sp(rules.SP_ON_KILL)
            if it.side == "ally":
                ev.kills += 1
                ev.log.append(f"{target.name} 처치")
            else:
                ev.ally_deaths += 1
                ev.log.append(f"아군 {target.name} 사망")
                for a in self.allies:
                    if a.alive:
                        a.change_sp(rules.SP_ON_ALLY_DEATH)

    def _check_end(self) -> bool:
        if not any(e.alive for e in self.enemies):
            self.result = "win"
        elif not any(a.alive for a in self.allies):
            self.result = "lose"
        return self.done

    def _end_turn(self):
        for u in self.allies + self.enemies:
            if u.stagger_level:
                u._stagger_turns -= 1
                if u._stagger_turns <= 0:
                    u.stagger_level = 0
        if self._check_end():
            return
        if self.turn >= self.max_turns:
            self.result = "timeout"
            return
        self._start_turn()


# ---------------------------------------------------------------------- 시나리오
def make_scenario(ally_names: Sequence[str], enemy_names: Sequence[str], enemy_hp_scale: float = 1.0,
                  uptie: int = 4, max_turns: int = 30, seed: Optional[int] = None) -> BattleSim:
    """인격 이름으로 아군·적 팀을 만든다. 적도 인격 데이터로 만든 가상 적이다."""
    from battle.data_loader import attach_egos, find_identity, load_egos, load_identities
    ids, egos = load_identities(uptie), load_egos(uptie)
    allies = [attach_egos(copy.deepcopy(find_identity(n, ids)), egos) for n in ally_names]
    enemies = []
    for n in enemy_names:
        e = copy.deepcopy(find_identity(n, ids))
        e.max_hp = int(e.max_hp * enemy_hp_scale)
        e.hp = float(e.max_hp)
        e.name = "적 " + e.name
        enemies.append(e)
    return BattleSim(allies, enemies, max_turns=max_turns, seed=seed)


def random_scenario(n_allies: int = 3, n_enemies: int = 3, seed: Optional[int] = None,
                    enemy_hp_scale: float = 1.0, max_turns: int = 30) -> BattleSim:
    from battle.data_loader import load_identities
    rng = random.Random(seed)
    names = sorted(load_identities())
    return make_scenario(rng.sample(names, n_allies), rng.sample(names, n_enemies),
                         enemy_hp_scale=enemy_hp_scale, max_turns=max_turns, seed=seed)
