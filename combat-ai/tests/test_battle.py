import random

import numpy as np
import pytest

from battle import rules
from battle.clash_calculator import clash, simulate_clash
from battle.damage_calculator import expected_hit_damage, forecast_clash, level_factor
from battle.models import Skill, Unit
from battle.resource_manager import SinResources, passive_active, resonance
from battle.skill_calculator import coin_hit_powers, heads_probability, skill_power_distribution


def S(b, c, n, t="slash", sin="wrath"):
    return Skill("t", b, c, n, t, sin)


def test_heads_probability_follows_sanity():
    assert heads_probability(0) == 0.5
    assert heads_probability(45) == pytest.approx(0.95)
    assert heads_probability(-45) == pytest.approx(0.05)
    assert heads_probability(100) == pytest.approx(0.95)   # 범위 밖은 자름


def test_power_distribution_sums_to_one_and_floors_at_zero():
    d = skill_power_distribution(S(3, -4, 2), sp=0)
    assert sum(d.values()) == pytest.approx(1.0)
    assert min(d) == 0          # 3 - 8 -> 0
    assert d[3] == pytest.approx(0.25)


def test_coin_hit_powers_accumulate():
    # 기본 5, +3, 3코인, 정신력 45 → 앞면 95%
    hp = coin_hit_powers(S(5, 3, 3), 3, sp=45)
    assert hp[0] == pytest.approx(5 + 3 * 0.95)
    assert hp[2] == pytest.approx(5 + 3 * 0.95 * 3)


def test_clash_deterministic_cases():
    r = clash(S(10, 0, 2), S(5, 0, 3))
    assert r.win == pytest.approx(1.0)
    assert r.outcomes[("A", 2)][0] == pytest.approx(1.0)
    assert r.outcomes[("A", 2)][1] == pytest.approx(3.0)   # 상대 코인 3개를 깎는 데 3번
    d = clash(S(5, 0, 1), S(5, 0, 1))
    assert d.draw == pytest.approx(1.0)


def test_clash_probabilities_sum_to_one_and_symmetric():
    r = clash(S(4, 4, 2), S(4, 4, 2))
    assert r.win + r.lose + r.draw == pytest.approx(1.0)
    assert r.win == pytest.approx(r.lose)


def test_clash_matches_monte_carlo():
    a, b = S(3, 3, 3), S(6, 2, 3)
    exact = clash(a, b, sp_a=20, sp_b=-10)
    rng = random.Random(1)
    n = 20000
    wins = sum(simulate_clash(a, b, 20, -10, rng=rng)[0] == "A" for _ in range(n))
    assert wins / n == pytest.approx(exact.win, abs=0.015)


def test_sanity_increases_win_rate():
    a, b = S(3, 4, 3), S(4, 4, 2)
    assert clash(a, b, sp_a=30).win > clash(a, b, sp_a=0).win > clash(a, b, sp_a=-30).win


def test_negative_coin_skill():
    # 앞면이면 위력이 깎이는 스킬: 정신력이 높을수록 불리
    neg = S(20, -5, 2)
    assert clash(neg, S(16, 0, 1), sp_a=40).win < clash(neg, S(16, 0, 1), sp_a=-40).win


def test_damage_uses_resistance_stagger_and_clash_count():
    target = Unit("t", 100, (3, 6), [S(1, 1, 1)], resist={"slash": 2.0, "pierce": 1.0, "blunt": 0.5})
    base = expected_hit_damage(S(10, 0, 1), 1, 0, None)
    assert base == pytest.approx(10)
    assert expected_hit_damage(S(10, 0, 1), 1, 0, target) == pytest.approx(20)
    assert expected_hit_damage(S(10, 0, 1, "blunt"), 1, 0, target) == pytest.approx(5)
    assert expected_hit_damage(S(10, 0, 1, "blunt"), 1, 0, target, clash_rounds=2) == pytest.approx(5 * 1.06)
    target.stagger_level = 1
    assert expected_hit_damage(S(10, 0, 1, "blunt"), 1, 0, target) == pytest.approx(20)


def test_level_factor():
    assert level_factor(10, 10) == 1
    assert level_factor(35, 10) == pytest.approx(1.5)
    assert level_factor(10, 35) == pytest.approx(0.5)


def test_forecast_clash_damage():
    f = forecast_clash(S(10, 0, 2), S(5, 0, 2))
    assert f.damage_to_a == 0
    assert f.damage_to_b == pytest.approx(2 * 10 * (1 + 2 * rules.CLASH_COUNT_DAMAGE_BONUS))


def test_stagger_thresholds():
    u = Unit("t", 100, (3, 6), [S(1, 1, 1)], stagger_thresholds=[0.7, 0.4])
    u.reset()
    assert u.apply_damage(20) == 0
    assert u.apply_damage(40) == 2
    assert u.stagger_level == 2


def test_resources_resonance_passive():
    chain = [S(1, 1, 1, sin="lust"), S(1, 1, 1, sin="lust"), S(1, 1, 1, sin="lust"), S(1, 1, 1, sin="gloom")]
    assert resonance(chain) == {"lust": 3, "gloom": 1}
    res = SinResources()
    res.gain_from_skills(chain)
    assert res.amount["lust"] == 3
    assert passive_active({"sin": "lust", "req": "공명 3"}, chain)
    assert not passive_active({"sin": "gloom", "req": "공명 2"}, chain)
    assert passive_active({"sin": "lust", "req": "보유 3"}, chain, res)
    assert not passive_active({"sin": "lust", "req": "보유 4"}, chain, res)
    assert res.spend({"lust": 2}) and res.amount["lust"] == 1
    assert not res.spend({"lust": 2})
