import numpy as np
import pytest

pytest.importorskip("numpy")

from battle.data_loader import attach_egos, find_identity, load_egos, load_identities
from agent.policy import GreedyPolicy, RandomPolicy
from env.battle_sim import make_scenario
from env.limbus_env import LimbusBattleEnv
from evaluation.performance import evaluate


def test_load_site_data():
    ids = load_identities()
    assert len(ids) > 150
    for u in ids.values():
        assert len(u.skills) == 3
        assert all(s.coins >= 1 for s in u.skills)
        assert u.speed_range[0] <= u.speed_range[1]
        assert u.sinner
    don = find_identity("LCB Sinner Don Quixote", ids)
    assert don.resist["blunt"] == 2.0
    attach_egos(don, load_egos())
    assert don.egos and all(e.sinner == "Don Quixote" for e in don.egos)
    assert all(e.cost for e in don.egos)


def test_env_runs_and_masks_are_respected():
    env = LimbusBattleEnv()
    obs, info = env.reset(seed=1)
    assert obs.shape == (env.obs_size,)
    if hasattr(env, "observation_space"):
        assert env.observation_space.contains(obs)
    pol = RandomPolicy(seed=0)
    for _ in range(40):
        a = pol.act(env)
        obs, r, term, trunc, info = env.step(a)
        assert info["events"].invalid_actions == 0
        assert np.isfinite(obs).all()
        if term or trunc:
            break
    assert info["result"] in ("win", "lose", "timeout")


def test_greedy_beats_random():
    env = LimbusBattleEnv()
    g = evaluate(env, GreedyPolicy(), 60, seed=100)
    r = evaluate(env, RandomPolicy(seed=1), 60, seed=100)
    assert g.win_rate > r.win_rate


def test_fixed_scenario_is_reproducible():
    sims = [make_scenario(["LCB Sinner Don Quixote", "LCB Sinner Yi Sang"], ["LCB Sinner Faust"], seed=5)
            for _ in range(2)]
    for s in sims:
        while not s.done:
            s.step([(0, 0), (0, 0)])
    assert sims[0].result == sims[1].result and sims[0].turn == sims[1].turn


def test_imitation_learning_pipeline(tmp_path):
    from dataset.recorder import Recorder, record_episodes
    from learning.imitation_learning import BCConfig, BCPolicy, load_dataset
    env = LimbusBattleEnv()
    rec = Recorder(tmp_path / "p.sqlite")
    n = record_episodes(env, GreedyPolicy(), rec, 30, "greedy")
    assert n > 0
    X, M, Y = load_dataset(rec, "greedy")
    bc = BCPolicy(env.obs_size, env.max_allies, env.n_actions, BCConfig(epochs=15)).fit(X, M, Y, verbose=False)
    assert bc.accuracy(X, M, Y) > 0.4
    env.reset(seed=0)
    a = bc.act(env)
    assert env.action_masks().reshape(env.max_allies, -1)[np.arange(env.max_allies), a].all()


def test_guides_match_identities():
    from battle.data_loader import load_guides
    guides = load_guides()
    assert set(guides) <= set(load_identities())
    for g in guides.values():
        assert all(g[k] for k in ("how", "resource", "team", "caution"))
        assert g["basis"] in ("review", "summary", "skill_text")
