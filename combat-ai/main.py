"""림버스 전투 계산기·가상 전투 명령줄 도구.

예시
  python main.py skills "LCB Sinner Don Quixote"
  python main.py clash "LCB Sinner Don Quixote" 3 "LCB Sinner Yi Sang" 3 --sp-a 20
  python main.py demo --seed 3
  python main.py eval --episodes 200
  python main.py imitate --episodes 300
"""
from __future__ import annotations

import argparse
import sys

sys.stdout.reconfigure(encoding="utf-8") if hasattr(sys.stdout, "reconfigure") else None


def cmd_skills(a):
    from battle.data_loader import find_identity, load_identities
    from battle.skill_calculator import describe
    u = find_identity(a.name, load_identities(a.uptie))
    r = u.resist
    print(f"{u.name}  체력 {u.max_hp} · 속도 {u.speed_range[0]}~{u.speed_range[1]} · "
          f"내성 참격 ×{r['slash']} 관통 ×{r['pierce']} 타격 ×{r['blunt']}")
    for n, s in enumerate(u.skills, 1):
        print(f"  스킬 {n} (×{s.copies}) {describe(s, a.sp)}")
    if u.defense:
        print(f"  수비     {describe(u.defense, a.sp)}")


def cmd_clash(a):
    from battle.damage_calculator import forecast_clash
    from battle.data_loader import find_identity, load_identities
    from battle.skill_calculator import describe
    ids = load_identities(a.uptie)
    ua, ub = find_identity(a.a, ids), find_identity(a.b, ids)
    sa, sb = ua.skills[a.skill_a - 1], ub.skills[a.skill_b - 1]
    ua.sp, ub.sp = a.sp_a, a.sp_b
    print(f"A {ua.name} (정신력 {a.sp_a}): {describe(sa, a.sp_a)}")
    print(f"B {ub.name} (정신력 {a.sp_b}): {describe(sb, a.sp_b)}")
    f = forecast_clash(sa, sb, ua, ub, bonus_a=a.bonus_a, bonus_b=a.bonus_b)
    print(f.summary())
    for (side, coins), (p, rounds) in sorted(f.clash.outcomes.items(), key=lambda x: -x[1][0]):
        if side != "draw":
            print(f"  {side} 승리, 남은 코인 {coins}개: {p * 100:5.1f}% (평균 합 {rounds:.2f}회)")


def _env(a):
    from env.limbus_env import LimbusBattleEnv
    return LimbusBattleEnv(max_allies=a.allies, max_enemies=a.enemies)


def cmd_demo(a):
    from agent.action_space import describe_action
    from agent.policy import GreedyPolicy
    env, pol = _env(a), GreedyPolicy()
    env.reset(seed=a.seed)
    done, total = False, 0.0
    while not done:
        print(env.render())
        act = pol.act(env)
        print("  선택:", ", ".join(f"아군{i} {describe_action(*env.decode(int(x)))}" for i, x in enumerate(act)))
        _, r, term, trunc, info = env.step(act)
        for line in info["events"].log:
            print("   ·", line)
        total += r
        done = term or trunc
    print(f"결과: {info['result']} · 총 보상 {total:.1f}")


def cmd_eval(a):
    from agent.policy import GreedyPolicy, RandomPolicy
    from evaluation.performance import evaluate
    env = _env(a)
    for pol in (RandomPolicy(seed=0), GreedyPolicy()):
        print(evaluate(env, pol, a.episodes, seed=a.seed).line())


def cmd_imitate(a):
    import tempfile
    from pathlib import Path

    from agent.policy import GreedyPolicy
    from dataset.recorder import Recorder, record_episodes
    from evaluation.performance import evaluate
    from learning.imitation_learning import BCConfig, BCPolicy, load_dataset
    env = _env(a)
    db = Path(a.db or Path(tempfile.mkdtemp()) / "plays.sqlite")
    rec = Recorder(db)
    n = record_episodes(env, GreedyPolicy(), rec, a.episodes, "greedy", seed=10_000)
    print(f"계산기 정책 플레이 {n}턴 기록 → {db}")
    X, M, Y = load_dataset(rec, "greedy")
    bc = BCPolicy(env.obs_size, env.max_allies, env.n_actions, BCConfig(epochs=a.epochs)).fit(X, M, Y)
    print(f"학습 데이터 일치율 {bc.accuracy(X, M, Y) * 100:.1f}%")
    print(evaluate(env, bc, 100, seed=0).line())
    print(evaluate(env, GreedyPolicy(), 100, seed=0).line())


def cmd_train_rl(a):
    from learning.reinforcement_learning import train_maskable_ppo
    train_maskable_ppo(lambda: _env(a), total_steps=a.steps)


def main(argv=None):
    p = argparse.ArgumentParser(description="림버스 전투 계산기 · 가상 전투")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("skills", help="인격 스킬 보기")
    s.add_argument("name")
    s.add_argument("--uptie", type=int, default=4)
    s.add_argument("--sp", type=int, default=0)
    s.set_defaults(func=cmd_skills)

    s = sub.add_parser("clash", help="두 인격 스킬의 합 계산")
    s.add_argument("a")
    s.add_argument("skill_a", type=int)
    s.add_argument("b")
    s.add_argument("skill_b", type=int)
    s.add_argument("--sp-a", type=int, default=0)
    s.add_argument("--sp-b", type=int, default=0)
    s.add_argument("--bonus-a", type=int, default=0)
    s.add_argument("--bonus-b", type=int, default=0)
    s.add_argument("--uptie", type=int, default=4)
    s.set_defaults(func=cmd_clash)

    for name, fn, hlp in (("demo", cmd_demo, "가상 전투 한 판 보기"),
                          ("eval", cmd_eval, "정책 비교"),
                          ("imitate", cmd_imitate, "모방학습 예제"),
                          ("train-rl", cmd_train_rl, "강화학습 (sb3-contrib 필요)")):
        s = sub.add_parser(name, help=hlp)
        s.add_argument("--allies", type=int, default=3)
        s.add_argument("--enemies", type=int, default=3)
        s.add_argument("--seed", type=int, default=0)
        s.add_argument("--episodes", type=int, default=200)
        s.add_argument("--epochs", type=int, default=30)
        s.add_argument("--steps", type=int, default=200_000)
        s.add_argument("--db", default=None)
        s.set_defaults(func=fn)

    a = p.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
