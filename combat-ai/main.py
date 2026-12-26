"""림버스 전투 계산기·가상 전투 명령줄 도구.

예시
  python main.py skills "LCB Sinner Don Quixote"
  python main.py clash "LCB Sinner Don Quixote" 3 "LCB Sinner Yi Sang" 3 --sp-a 20
  python main.py demo --seed 3
  python main.py eval --episodes 1000 --save results/base.json
  python main.py eval-compare results/base.json results/new.json
  python main.py validate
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


def cmd_guide(a):
    from battle.data_loader import find_identity, load_guides, load_identities
    name = find_identity(a.name, load_identities()).name
    g = load_guides().get(name)
    if not g:
        print(f"{name}: 아직 정리된 사용법이 없어요.")
        return
    print(f"{name}" + (f" ({g['name_ko']})" if g["name_ko"] else ""))
    for k, label in (("how", "운용"), ("resource", "자원·조건"), ("team", "조합"), ("caution", "주의")):
        print(f"  {label}: {g[k]}")
    print(f"  근거: {', '.join(g['sources']) or '게임 스킬 설명'}")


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
    return LimbusBattleEnv(max_allies=a.allies, max_enemies=a.enemies, scenario=a.scenario, targeting=a.targeting)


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
    from agent.policy import make_greedy, make_random
    from evaluation.performance import SUITES, run_suites, save_results
    suites = {k: v for k, v in SUITES.items() if not a.suite or any(s in k for s in a.suite)}
    res = run_suites({"계산기 탐욕": make_greedy, "무작위": make_random}, a.episodes, a.seed, suites,
                     base_env={"max_allies": a.allies, "max_enemies": a.enemies}, workers=a.workers)
    if a.save:
        save_results(res, a.save)
        print(f"저장: {a.save}")


def cmd_eval_compare(a):
    from evaluation.performance import compare_files
    print("\n".join(compare_files(a.old, a.new)))


def cmd_validate(a):
    from pathlib import Path

    from validation.validate import run
    rep = run([Path(x) for x in a.cases] if a.cases else None, include_self_check=not a.no_self_check)
    print("\n".join(rep.lines()))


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

    s = sub.add_parser("guide", help="인격 사용법 보기")
    s.add_argument("name")
    s.set_defaults(func=cmd_guide)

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

    s = sub.add_parser("eval-compare", help="저장한 평가 결과 두 개 비교")
    s.add_argument("old")
    s.add_argument("new")
    s.set_defaults(func=cmd_eval_compare)

    s = sub.add_parser("validate", help="계산기 검증 (위키 예시·실제 관측값·자체 일관성)")
    s.add_argument("--cases", nargs="*", help="관측값 JSON 파일 (기본: validation/cases/*.json)")
    s.add_argument("--no-self-check", action="store_true")
    s.set_defaults(func=cmd_validate)

    for name, fn, hlp in (("demo", cmd_demo, "가상 전투 한 판 보기"),
                          ("eval", cmd_eval, "시나리오별 정책 비교 (신뢰구간 포함)"),
                          ("imitate", cmd_imitate, "모방학습 예제"),
                          ("train-rl", cmd_train_rl, "강화학습 (sb3-contrib 필요)")):
        s = sub.add_parser(name, help=hlp)
        s.add_argument("--allies", type=int, default=3)
        s.add_argument("--enemies", type=int, default=3)
        s.add_argument("--seed", type=int, default=0)
        s.add_argument("--episodes", type=int, default=1000 if name == "eval" else 200)
        s.add_argument("--epochs", type=int, default=30)
        s.add_argument("--steps", type=int, default=200_000)
        s.add_argument("--db", default=None)
        s.add_argument("--scenario", default="mirror", choices=["mirror", "encounter", "mixed"])
        s.add_argument("--targeting", default="speed", choices=["speed", "random", "lowest_hp"])
        s.add_argument("--suite", nargs="*", help="eval: 이 글자가 들어간 시나리오 묶음만")
        s.add_argument("--save", default=None, help="eval: 결과 JSON 저장 경로")
        s.add_argument("--workers", type=int, default=None)
        s.set_defaults(func=fn)

    a = p.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
