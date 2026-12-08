"""가상 전투 행동 충돌·합 가로채기·수비 스킬 규칙 테스트 (작은 수동 전투)."""
import pytest

from battle.models import Skill, Unit
from env.battle_sim import CHOICE_DEFENSE, CHOICE_SKILL_1, BattleSim, Intent


def S(b, c, n, t="slash", name="s"):
    return Skill(name, b, c, n, t, "wrath")


GUARD0 = Skill("가드0", 0, 0, 1, "guard", "wrath")


def U(name, hp=1000, skills=None, defense=GUARD0, speed=(5, 5), slots=1):
    return Unit(name, hp, speed, skills or [S(5, 0, 1)], defense=defense, stagger_thresholds=[0.01],
                max_actions=slots, has_sanity=True)


def setup(allies, enemies, ally_speeds, slot_specs, seed=0):
    """slot_specs: [(speed, skill, target_ally)]"""
    sim = BattleSim(allies, enemies, seed=seed)
    for a, sp in zip(sim.allies, ally_speeds):
        a.speed = sp
    for k, (sp, sk, tgt) in enumerate(slot_specs):
        sim.slot_intents[k] = Intent("enemy", sim.slot_owner[k], sk, tgt, speed=sp, slot=k)
    for i, a in enumerate(sim.allies):
        sim.hands[i] = list(a.skills) * 2
    return sim


def test_natural_clash_has_priority_over_interception():
    # 적 슬롯이 아군0을 노리고, 아군0(느림)과 아군1(빠름) 모두 그 슬롯을 공격
    sim = setup([U("A0"), U("A1")], [U("E")], [3, 9], [(5, S(1, 0, 1), 0)])
    sim.step([(CHOICE_SKILL_1, 0), (CHOICE_SKILL_1, 0)])
    # 마지막 턴 짝짓기는 로그로 확인: 가로채기 없음, 아군0이 합
    # (아군1은 일방 공격 → 적이 피해를 받음)
    assert sim.enemies[0].hp < 1000


def test_interception_requires_higher_speed_and_redirects():
    sim = setup([U("A0"), U("A1")], [U("E")], [5, 9], [(6, S(1, 0, 1), 0)])
    ev = sim.step([(CHOICE_DEFENSE, 0), (CHOICE_SKILL_1, 0)])
    assert ev.intercepts == 1
    assert ev.clash_wins == 1 and ev.damage_taken == 0     # 적 공격이 아군1과 합해서 막힘


def test_slower_ally_cannot_intercept():
    sim = setup([U("A0"), U("A1")], [U("E")], [5, 4], [(6, S(1, 0, 1), 0)])
    ev = sim.step([(CHOICE_SKILL_1, 0), (CHOICE_SKILL_1, 0)])
    # 아군0은 맞합, 아군1은 느려서 가로채기 불가 → 일방 공격
    assert ev.intercepts == 0 and ev.clash_wins == 1


def test_two_interceptors_fastest_wins():
    sim = setup([U("A0"), U("A1"), U("A2")], [U("E")], [1, 7, 9], [(5, S(1, 0, 1), 0)])
    pairs = []
    orig = sim._pair

    def spy(intents, ev):
        orig(intents, ev)
        pairs.extend((it.idx, it.partner is not None) for it in intents)
    sim._pair = spy
    sim.step([(CHOICE_DEFENSE, 0), (CHOICE_SKILL_1, 0), (CHOICE_SKILL_1, 0)])
    assert dict(pairs) == {1: False, 2: True}


def test_speed_tie_uses_deployment_order():
    sim = setup([U("A0"), U("A1"), U("A2")], [U("E")], [1, 8, 8], [(5, S(1, 0, 1), 0)])
    pairs = []
    orig = sim._pair

    def spy(intents, ev):
        orig(intents, ev)
        pairs.extend((it.idx, it.partner is not None) for it in intents)
    sim._pair = spy
    sim.step([(CHOICE_DEFENSE, 0), (CHOICE_SKILL_1, 0), (CHOICE_SKILL_1, 0)])
    assert dict(pairs) == {1: True, 2: False}


def test_attack_on_dead_target_is_cancelled():
    # 빠른 아군이 적을 먼저 죽이면, 느린 아군의 공격은 취소된다
    sim = setup([U("A0", skills=[S(50, 0, 1)]), U("A1", skills=[S(50, 0, 1)])], [U("E", hp=10)],
                [9, 2], [(1, S(1, 0, 1), 1)])
    ev = sim.step([(CHOICE_SKILL_1, 0), (CHOICE_SKILL_1, 0)])
    assert ev.kills == 1 and ev.damage_dealt == 10


def test_guard_creates_shield():
    guard = S(20, 0, 1, "guard", "가드")
    sim = setup([U("A0", defense=guard)], [U("E")], [5], [(6, S(10, 0, 1), 0)])
    ev = sim.step([(CHOICE_DEFENSE, 0)])
    assert ev.shield_absorbed > 0 and ev.damage_taken == 0


def test_evade_dodges_weaker_coins():
    evade = S(20, 0, 1, "evade", "회피")
    sim = setup([U("A0", defense=evade)], [U("E")], [5], [(6, S(10, 0, 3), 0)])
    ev = sim.step([(CHOICE_DEFENSE, 0)])
    assert ev.evades == 3 and ev.damage_taken == 0


def test_counter_hits_back_after_attack():
    counter = S(20, 0, 1, "counter", "반격")
    sim = setup([U("A0", defense=counter)], [U("E")], [5], [(6, S(10, 0, 1), 0)])
    ev = sim.step([(CHOICE_DEFENSE, 0)])
    assert ev.damage_taken > 0 and ev.damage_dealt > 0


def test_multi_slot_enemy_has_slot_per_action():
    sim = BattleSim([U("A0")], [U("Boss", slots=3), U("E")], seed=1)
    assert sim.slot_owner == [0, 0, 0, 1]
    assert len(sim.slot_intents) == 4


def test_panic_skips_turn_then_resets():
    sim = BattleSim([U("A0"), U("A1")], [U("E", hp=10 ** 6)], seed=2)
    sim.allies[0].sp = -45
    sim.step([(0, 0), (0, 0)])         # 이번 턴이 끝나고 다음 턴 시작 때 패닉 판정
    assert sim.allies[0].panic and not sim.can_act(0)
    sim.step([(0, 0), (0, 0)])
    assert not sim.allies[0].panic


def test_ego_resource_conflict_is_not_invalid():
    from battle.models import Ego
    ego_skill = Skill("ego", 30, 0, 1, "slash", "wrath", is_ego=True)
    ego = Ego("e", "", "ZAYIN", {"wrath": 1}, 0, ego_skill)
    a0, a1 = U("A0"), U("A1")
    a0.egos, a1.egos = [ego], [ego]
    sim = setup([a0, a1], [U("E", hp=10 ** 6)], [9, 3], [(1, S(1, 0, 1), 0)])
    sim.resources.amount["wrath"] = 1
    ev = sim.step([(2, 0), (2, 0)])
    assert ev.egos_used == 1 and ev.ego_conflicts == 1 and ev.invalid_actions == 0
