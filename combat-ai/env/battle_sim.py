"""가상 전투 시뮬레이터 (게임과 연결되지 않는 학습용 환경).

위키(Battles, Skills, Damage Formula 문서)에 적힌 규칙을 따르되, 아래는 단순화했다.

턴 진행
- 턴 시작: 유닛마다 속도를 굴린다. 적은 슬롯(max_actions)마다 속도를 따로 굴린다.
- 아군은 덱(스킬1 ×3, 스킬2 ×2, 스킬3 ×1)에서 2장을 보고 [스킬 A / 스킬 B / E.G.O / 수비] 중 하나와
  노릴 적 슬롯을 고른다. 적은 슬롯마다 덱에서 스킬 하나를 뽑고 행동 패턴에 따라 아군을 노린다.
- 정신력 -45인 수감자는 그 턴에 행동하지 못하고(패닉), 다음 턴 정신력이 0이 된다. (침식은 미구현)

합 짝짓기 (행동 충돌 규칙)
1. 맞합: 적 슬롯이 아군 X를 노리고, X도 그 슬롯을 공격하면 합. 속도와 상관없음.
2. 가로채기: 아직 합 상대가 없는 적 슬롯을, 그 슬롯보다 속도가 빠른 아군이 공격하면 합.
   적 공격 대상이 그 아군으로 바뀐다. 여러 아군이 같은 슬롯을 노리면 빠른 아군이 먼저,
   속도가 같으면 배치 순서(번호가 작은 아군)가 먼저다.
3. 맞합이 가로채기보다 우선한다. 이미 합 상대가 정해진 슬롯을 노린 아군은 일방 공격을 한다.
4. 나머지 공격은 일방 공격이다.

행동 처리
- 짝(합)과 단독 공격을 참가자 중 가장 빠른 속도 순서로 처리한다. 같으면 무작위.
- 처리 시점에 죽었거나 흐트러진 유닛의 스킬은 취소된다. 합 상대가 취소되면 남은 쪽이 일방 공격한다.
- 공격 대상이 이미 죽었으면 그 공격은 취소된다.
- 수비 스킬(아군만): 일방 공격을 받을 때 반응한다.
  가드: 첫 코인 전에 위력만큼 보호막.  회피: 코인마다 회피 위력 ≥ 코인 위력이면 회피, 실패하면 끝.
  반격: 공격이 끝난 뒤 공격한 적에게 일방 공격 (턴당 1번).
- 흐트러짐: 흐트러짐 구간을 넘으면 그 턴 남은 시간과 다음 턴 동안 행동 불가, 물리 내성 보정 상승.

아직 없는 것: 패시브, 상태 이상, 광역 공격(공격 가중치), 적의 수비 스킬, 턴마다 늘어나는 슬롯, 침식.
"""
from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from battle import rules
from battle.clash_calculator import simulate_clash
from battle.damage_calculator import (forecast_clash, forecast_unopposed, level_clash_bonus,
                                      static_modifier)
from battle.models import Ego, Skill, Unit
from battle.resource_manager import SinResources, ego_usable
from battle.skill_calculator import expected_power, heads_probability, skill_power_distribution

# 행동 선택지
CHOICE_SKILL_1 = 0
CHOICE_SKILL_2 = 1
CHOICE_EGO = 2
CHOICE_DEFENSE = 3
N_CHOICES = 4
CHOICE_KO = {0: "스킬 A", 1: "스킬 B", 2: "E.G.O", 3: "수비"}

DEFAULT_STAGGER = (0.65, 0.35)   # 데이터에 흐트러짐 구간이 없을 때 (추정)

# 적 행동 패턴
TARGETING = ("speed", "random", "lowest_hp")
TARGETING_KO = {"speed": "빠른 적이 느린 아군을 노림 (위키 일반 전투 규칙)",
                "random": "무작위", "lowest_hp": "체력 비율이 낮은 아군 집중"}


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
    staggers_taken: int = 0
    intercepts: int = 0
    evades: int = 0
    shield_absorbed: float = 0.0
    ego_conflicts: int = 0    # 여러 아군이 같은 죄악 자원으로 E.G.O를 골라 뒤 순서가 못 쓴 횟수
    log: List[str] = field(default_factory=list)


@dataclass
class Intent:
    """이번 턴 슬롯 하나의 행동."""
    side: str                 # "ally" / "enemy"
    idx: int                  # 유닛 번호
    skill: Skill
    target: int               # 아군 행동: 적 슬롯 번호 / 적 행동: 아군 번호 / 수비: -1
    speed: int = 0
    choice: int = 0
    ego: Optional[Ego] = None
    partner: Optional["Intent"] = None
    done: bool = False
    slot: int = -1            # 적 슬롯이면 슬롯 번호


class BattleSim:
    def __init__(self, allies: Sequence[Unit], enemies: Sequence[Unit], max_turns: int = 30,
                 seed: Optional[int] = None, targeting: str = "speed", max_enemy_slots: Optional[int] = None):
        assert targeting in TARGETING, targeting
        self.template_allies = [copy.deepcopy(u) for u in allies]
        self.template_enemies = [copy.deepcopy(u) for u in enemies]
        self.max_turns = max_turns
        self.targeting = targeting
        self.rng = random.Random(seed)
        # 적 슬롯 배치 (고정): slot -> 적 번호
        slots = []
        for j, e in enumerate(self.template_enemies):
            slots += [j] * max(1, e.max_actions)
        if max_enemy_slots is not None:
            slots = slots[:max_enemy_slots]
        self.slot_owner: List[int] = slots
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
            u.panic = False
        self.resources = SinResources()
        self.turn = 0
        self.result: Optional[str] = None     # "win" / "lose" / "timeout"
        self._start_turn()

    @property
    def n_slots(self) -> int:
        return len(self.slot_owner)

    def _start_turn(self):
        self.turn += 1
        for u in self.allies:
            if u.panic:                       # 패닉 다음 턴: 정신력 0으로 회복
                u.panic = False
                u.sp = 0
            elif u.alive and u.has_sanity and u.sp <= rules.SP_MIN:
                u.panic = True
        self.hands: Dict[int, List[Skill]] = {}
        for i, u in enumerate(self.allies):
            u.speed = self.rng.randint(*u.speed_range) if u.alive else 0
            self.hands[i] = self._draw(u)
        for u in self.allies + self.enemies:
            u.shield = 0.0
            u._counter_used = False
            u._evade_broken = False
        self.slot_intents: List[Optional[Intent]] = []
        speeds = []
        for s, j in enumerate(self.slot_owner):
            e = self.enemies[j]
            sp = self.rng.randint(*e.speed_range) if e.alive else 0
            speeds.append(sp)
        for j, e in enumerate(self.enemies):
            own = [speeds[s] for s, o in enumerate(self.slot_owner) if o == j]
            e.speed = max(own) if own else 0
        for s, j in enumerate(self.slot_owner):
            e = self.enemies[j]
            if not e.alive or e.stagger_level:
                self.slot_intents.append(None)
                continue
            skill = self.rng.choice(e.deck())
            self.slot_intents.append(Intent("enemy", j, skill, -1, speed=speeds[s], slot=s))
        self._assign_enemy_targets()

    def _assign_enemy_targets(self):
        alive = [i for i, a in enumerate(self.allies) if a.alive]
        live_intents = [it for it in self.slot_intents if it is not None]
        if not alive:
            for it in live_intents:
                it.target = -1
            return
        if self.targeting == "random":
            for it in live_intents:
                it.target = self.rng.choice(alive)
        elif self.targeting == "lowest_hp":
            order = sorted(alive, key=lambda i: (self.allies[i].hp / self.allies[i].max_hp, i))
            for it in live_intents:
                it.target = order[0] if self.rng.random() < 0.7 else self.rng.choice(alive)
        else:   # speed: 빠른 슬롯부터 느린 아군을 차례로 노림
            slow_first = sorted(alive, key=lambda i: (self.allies[i].speed, self.rng.random()))
            fast_first = sorted(live_intents, key=lambda it: (-it.speed, self.rng.random()))
            for k, it in enumerate(fast_first):
                it.target = slow_first[k % len(slow_first)]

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
        return u.alive and not u.stagger_level and not u.panic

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

    def valid_target(self, slot: int) -> bool:
        return 0 <= slot < self.n_slots and self.enemies[self.slot_owner[slot]].alive

    def skill_for(self, i: int, choice: int) -> Optional[Skill]:
        if choice in (CHOICE_SKILL_1, CHOICE_SKILL_2):
            return self.hands[i][choice]
        if choice == CHOICE_EGO:
            e = self.best_ego(i)
            return e.skill if e else None
        if choice == CHOICE_DEFENSE:
            return self.allies[i].defense
        return None

    def would_clash(self, i: int, slot: int) -> bool:
        """아군 i가 슬롯을 공격하면 합이 일어나는지 (다른 아군 선택은 무시한 단독 판정)."""
        it = self.slot_intents[slot] if slot < len(self.slot_intents) else None
        if it is None:
            return False
        return it.target == i or self.allies[i].speed > it.speed

    def incoming(self, i: int) -> List[Intent]:
        return [it for it in self.slot_intents if it is not None and it.target == i]

    def forecast(self, i: int, choice: int, slot: int) -> Dict[str, float]:
        """선택지 하나의 예상 결과 (계산기 기반, 다른 아군 선택은 무시). 정책·관측에 쓴다."""
        skill = self.skill_for(i, choice)
        a = self.allies[i]
        zero = {"win": 0.0, "dealt": 0.0, "taken": 0.0, "clash": 0.0}
        if skill is None:
            return zero
        if choice == CHOICE_DEFENSE:
            return self._forecast_defense(i, skill)
        if not self.valid_target(slot):
            return zero
        e = self.enemies[self.slot_owner[slot]]
        if self.would_clash(i, slot):
            f = forecast_clash(skill, self.slot_intents[slot].skill, a, e)
            return {"win": f.clash.win, "dealt": f.damage_to_b, "taken": f.damage_to_a, "clash": 1.0}
        dealt = forecast_unopposed(skill, e, a.sp, a)
        taken = sum(forecast_unopposed(it.skill, a, self.enemies[it.idx].sp, self.enemies[it.idx])
                    for it in self.incoming(i))
        return {"win": 0.0, "dealt": dealt, "taken": taken, "clash": 0.0}

    def _forecast_defense(self, i: int, dskill: Skill) -> Dict[str, float]:
        """수비 스킬 근사 예측: 들어오는 일방 공격 피해를 얼마나 줄이는지."""
        a = self.allies[i]
        inc = self.incoming(i)
        if not inc:
            return {"win": 0.0, "dealt": 0.0, "taken": 0.0, "clash": 0.0}
        raw = [forecast_unopposed(it.skill, a, self.enemies[it.idx].sp, self.enemies[it.idx]) for it in inc]
        taken = sum(raw)
        dealt = 0.0
        if dskill.attack_type == "guard":
            taken = max(0.0, taken - expected_power(dskill, a.sp))
        elif dskill.attack_type == "evade":
            it = inc[0]
            ev = skill_power_distribution(dskill, a.sp)
            att = skill_power_distribution(it.skill, self.enemies[it.idx].sp, coins=1)
            p_dodge = sum(pe * pa for ve, pe in ev.items() for va, pa in att.items() if ve >= va)
            taken = raw[0] * (1 - p_dodge) + sum(raw[1:])
        elif dskill.attack_type == "counter":
            it = inc[0]
            counter = Skill(**{**dskill.__dict__, "attack_type": _counter_type(dskill)})
            dealt = forecast_unopposed(counter, self.enemies[it.idx], a.sp, a)
        return {"win": 0.0, "dealt": dealt, "taken": taken, "clash": 0.0}

    # ------------------------------------------------------------------ 진행
    def step(self, actions: Sequence[tuple]) -> TurnEvents:
        """actions[i] = (choice, 적 슬롯). 행동할 수 없는 아군의 값은 무시한다."""
        ev = TurnEvents()
        if self.done:
            return ev
        intents: List[Intent] = []
        chain: List[Skill] = []
        self.defending: Dict[int, Skill] = {}
        ego_ok_at_start = {i: self.best_ego(i) is not None for i in range(len(self.allies))}
        # 자원 충돌: E.G.O는 빠른 아군부터 자원을 쓴다 (속도 같으면 배치 순서)
        order = sorted(range(len(self.allies)), key=lambda i: (-self.allies[i].speed, i))
        for i in order:
            u = self.allies[i]
            if not self.can_act(i):
                continue
            choice, target = actions[i] if i < len(actions) else (0, 0)
            if choice == CHOICE_EGO and ego_ok_at_start[i] and self.best_ego(i) is None:
                ev.ego_conflicts += 1
                ev.log.append(f"{u.name}: 앞 아군이 자원을 먼저 써서 E.G.O 대신 스킬 A 사용")
                choice = CHOICE_SKILL_1
            if not self.valid_choice(i, choice):
                ev.invalid_actions += 1
                choice = CHOICE_SKILL_1
            if choice != CHOICE_DEFENSE and not self.valid_target(target):
                ev.invalid_actions += 1
                target = next(s for s in range(self.n_slots) if self.valid_target(s))
            if choice == CHOICE_DEFENSE:
                self.defending[i] = u.defense
                chain.append(u.defense)
                continue
            ego = None
            if choice == CHOICE_EGO:
                ego = self.best_ego(i)
                tgt = self.enemies[self.slot_owner[target]]
                best_skill = max(forecast_unopposed(s, tgt, u.sp, u) for s in self.hands[i])
                if forecast_unopposed(ego.skill, tgt, u.sp, u) <= best_skill:
                    ev.unnecessary_egos += 1
                self.resources.spend(ego.cost)
                u.change_sp(-ego.sp_cost)
                ev.egos_used += 1
            skill = ego.skill if ego else self.skill_for(i, choice)
            intents.append(Intent("ally", i, skill, target, speed=u.speed, choice=choice, ego=ego))
            chain.append(skill)
        self.resources.gain_from_skills(chain)
        self._pair(intents, ev)

        everyone = intents + [x for x in self.slot_intents if x is not None]
        order = sorted(everyone, key=lambda x: (-max(x.speed, x.partner.speed if x.partner else 0),
                                                self.rng.random()))
        for it in order:
            if it.done:
                continue
            self._resolve(it, ev)
            if self._check_end():
                break
        self._end_turn()
        return ev

    def _pair(self, intents: List[Intent], ev: TurnEvents):
        by_speed = sorted(intents, key=lambda x: (-x.speed, x.idx))
        # 1) 맞합
        for it in by_speed:
            e = self.slot_intents[it.target]
            if e is not None and e.partner is None and e.target == it.idx:
                it.partner, e.partner = e, it
        # 2) 가로채기
        for it in by_speed:
            if it.partner is not None:
                continue
            e = self.slot_intents[it.target]
            if e is not None and e.partner is None and it.speed > e.speed:
                it.partner, e.partner = e, it
                if e.target != it.idx:
                    ev.intercepts += 1
                    ev.log.append(f"{self.allies[it.idx].name}이(가) {self.enemies[e.idx].name}의 공격을 가로챔")
                e.target = it.idx

    # ------------------------------------------------------------------ 처리
    def _unit(self, it: Intent) -> Unit:
        return self.allies[it.idx] if it.side == "ally" else self.enemies[it.idx]

    def _target_unit(self, it: Intent) -> Optional[Unit]:
        if it.target < 0:
            return None
        if it.side == "ally":
            return self.enemies[self.slot_owner[it.target]] if it.target < self.n_slots else None
        return self.allies[it.target] if it.target < len(self.allies) else None

    def _can_still_act(self, it: Intent) -> bool:
        u = self._unit(it)
        return u.alive and not u.stagger_level and not getattr(u, "panic", False)

    def _resolve(self, it: Intent, ev: TurnEvents):
        it.done = True
        p = it.partner
        if p is not None:
            p.done = True
        actor_ok = self._can_still_act(it)
        partner_ok = p is not None and self._can_still_act(p)
        if p is not None and actor_ok and partner_ok:
            tgt_a, tgt_p = self._target_unit(it), self._target_unit(p)
            if tgt_a is not None and tgt_a.alive and tgt_p is not None and tgt_p.alive:
                self._clash(it, p, ev)
                return
        if actor_ok:
            self._one_sided(it, ev)
        if p is not None and partner_ok:
            self._one_sided(p, ev)

    def _clash(self, a: Intent, b: Intent, ev: TurnEvents):
        ua, ub = self._unit(a), self._unit(b)
        bonus_a, bonus_b = level_clash_bonus(a.skill, b.skill, ua, ub)
        winner, coins, rounds = simulate_clash(a.skill, b.skill, ua.sp, ub.sp, bonus_a, bonus_b, rng=self.rng)
        if winner == "draw":
            ev.log.append(f"{ua.name} vs {ub.name}: 무승부")
            return
        w, l = (a, b) if winner == "A" else (b, a)
        uw, ul = self._unit(w), self._unit(l)
        uw.change_sp(rules.sp_on_clash_win(rounds, *uw.sp_win))
        ul.change_sp(rules.sp_on_clash_lose(rounds, *ul.sp_lose))
        if w.side == "ally":
            ev.clash_wins += 1
        else:
            ev.clash_losses += 1
        ev.log.append(f"합 {rounds}회: {uw.name}({w.skill.name}) 승리 → {ul.name}({l.skill.name})")
        self._attack(uw, w.skill, ul, coins, rounds, w.side, ev, reactive=False)

    def _one_sided(self, it: Intent, ev: TurnEvents):
        actor, target = self._unit(it), self._target_unit(it)
        if target is None or not target.alive or not it.skill.is_attack:
            return
        self._attack(actor, it.skill, target, it.skill.coins, 0, it.side, ev, reactive=True)

    def _attack(self, actor: Unit, skill: Skill, target: Unit, coins: int, rounds: int, side: str,
                ev: TurnEvents, reactive: bool):
        """코인을 하나씩 던져 피해를 준다. reactive면 대상 아군의 수비 스킬이 반응한다."""
        dskill = None
        if reactive and side == "enemy":
            ti = self.allies.index(target)
            d = self.defending.get(ti)
            if d is not None and not target.stagger_level and target.alive:
                dskill = d
        if dskill is not None and dskill.attack_type == "guard" and not getattr(target, "_guard_used", False):
            power = self._roll(dskill, target.sp)
            off = actor.offense_level(skill)
            bonus = rules.clash_power_from_levels(target.level + dskill.defmod, off)
            target.shield += power + bonus
            target._guard_used = True
            ev.log.append(f"{target.name} 가드: 보호막 {power + bonus}")
        p = heads_probability(actor.sp)
        heads = 0
        for _ in range(coins):
            if not target.alive or not actor.alive:
                break
            heads += self.rng.random() < p
            roll = max(0, skill.base_power + skill.coin_power * heads)
            if dskill is not None and dskill.attack_type == "evade" and not target._evade_broken \
                    and not target.stagger_level:
                if self._roll(dskill, target.sp) >= roll:
                    ev.evades += 1
                    continue
                target._evade_broken = True
            used_def = dskill if dskill is not None and dskill.attack_type in ("guard", "evade") else None
            mod = static_modifier(skill, target, actor, rounds, used_def)
            dmg = rules.final_damage(roll, mod)
            shield_before = getattr(target, "shield", 0.0)
            dmg = min(dmg, target.hp + shield_before)
            crossed = target.apply_damage(dmg)
            absorbed = shield_before - target.shield
            hp_dmg = dmg - absorbed
            if side == "ally":
                ev.damage_dealt += hp_dmg
                ev.staggers_dealt += crossed
            else:
                ev.damage_taken += hp_dmg
                ev.staggers_taken += crossed
                ev.shield_absorbed += absorbed
        if not target.alive:
            self._on_death(actor, target, side, ev)
            return
        # 반격: 공격이 끝난 뒤
        if dskill is not None and dskill.attack_type == "counter" and not target._counter_used \
                and target.alive and not target.stagger_level and actor.alive:
            target._counter_used = True
            counter = Skill(**{**dskill.__dict__, "attack_type": _counter_type(dskill)})
            ev.log.append(f"{target.name} 반격")
            self._attack(target, counter, actor, counter.coins, 0, "ally", ev, reactive=False)

    def _roll(self, skill: Skill, sp: int) -> int:
        p = heads_probability(sp)
        heads = sum(self.rng.random() < p for _ in range(skill.coins))
        return max(0, skill.base_power + skill.coin_power * heads)

    def _on_death(self, actor: Unit, target: Unit, side: str, ev: TurnEvents):
        actor.change_sp(rules.SP_ON_KILL)
        if side == "ally":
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
            u._guard_used = False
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


def _counter_type(skill: Skill) -> str:
    """반격 스킬의 공격 유형. 데이터에 따로 없어서 타격으로 둔다 (추정)."""
    return "blunt"


# ---------------------------------------------------------------------- 시나리오
def make_scenario(ally_names: Sequence[str], enemy_names: Sequence[str] = (), enemy_ids: Sequence[str] = (),
                  enemy_hp_scale: float = 1.0, uptie: int = 4, level: int = rules.DEFAULT_LEVEL,
                  max_turns: int = 30, seed: Optional[int] = None, targeting: str = "speed",
                  max_enemy_slots: Optional[int] = None) -> BattleSim:
    """아군 인격 이름 + 적(인격 이름으로 만든 가상 적 또는 위키 적 id)으로 전투를 만든다."""
    from battle.data_loader import attach_egos, find_enemy, find_identity, load_egos, load_enemies, load_identities
    ids, egos = load_identities(uptie, level=level), load_egos(uptie)
    allies = [attach_egos(copy.deepcopy(find_identity(n, ids)), egos) for n in ally_names]
    enemies = []
    for n in enemy_names:
        e = copy.deepcopy(find_identity(n, ids))
        e.name = "적 " + e.name
        enemies.append(e)
    if enemy_ids:
        pool = load_enemies(level)
        enemies += [copy.deepcopy(find_enemy(x, pool)) for x in enemy_ids]
    for e in enemies:
        e.max_hp = max(1, int(e.max_hp * enemy_hp_scale))
        e.hp = float(e.max_hp)
    return BattleSim(allies, enemies, max_turns=max_turns, seed=seed, targeting=targeting,
                     max_enemy_slots=max_enemy_slots)


def random_scenario(n_allies: int = 3, n_enemies: int = 3, seed: Optional[int] = None,
                    enemy_hp_scale: float = 1.0, max_turns: int = 30, targeting: str = "speed") -> BattleSim:
    """아군·적 모두 무작위 인격 (거울 대전)."""
    from battle.data_loader import load_identities
    rng = random.Random(seed)
    names = sorted(load_identities())
    return make_scenario(rng.sample(names, n_allies), rng.sample(names, n_enemies),
                         enemy_hp_scale=enemy_hp_scale, max_turns=max_turns, seed=seed, targeting=targeting)


def encounter_groups(min_size: int = 2) -> Dict[str, List[str]]:
    """위키 적을 등장 장소별로 묶는다. {장소: [적 id...]} (환상체 제외)"""
    from battle.data_loader import load_enemies
    groups: Dict[str, List[str]] = {}
    for eid, e in load_enemies().items():
        if e.location and e.max_actions <= 3:
            groups.setdefault(e.location, []).append(eid)
    return {k: sorted(v) for k, v in groups.items() if len(v) >= min_size}


def encounter_scenario(n_allies: int = 3, n_enemies: int = 3, seed: Optional[int] = None,
                       max_turns: int = 30, targeting: str = "speed", max_enemy_slots: Optional[int] = 6,
                       enemy_hp_scale: float = 1.0) -> BattleSim:
    """아군은 무작위 인격, 적은 같은 장소(예: Canto IV)에 나오는 위키 적 중에서 뽑는다."""
    from battle.data_loader import load_identities
    rng = random.Random(seed)
    names = sorted(load_identities())
    groups = encounter_groups()
    loc = rng.choice(sorted(groups))
    pool = groups[loc]
    picks = [rng.choice(pool) for _ in range(n_enemies)]
    return make_scenario(rng.sample(names, n_allies), enemy_ids=picks, max_turns=max_turns, seed=seed,
                         targeting=targeting, max_enemy_slots=max_enemy_slots, enemy_hp_scale=enemy_hp_scale)
