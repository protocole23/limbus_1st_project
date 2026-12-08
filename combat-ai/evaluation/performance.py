"""정책 성능 평가와 비교.

- 같은 시드의 전투를 정책마다 똑같이 돌린다 (짝지은 비교).
- 승률에는 95% 신뢰구간(Wilson)을, 정책 간 승률 차이에는 짝지은 부트스트랩 95% 구간을 붙인다.
- 여러 시나리오 묶음(거울 대전 / 위키 실제 적, 적 행동 패턴별)을 한 번에 돌린다.
- 결과를 JSON으로 저장하고 이전 결과와 비교한다.

    python main.py eval --episodes 1000 --save results/base.json
    python main.py eval-compare results/base.json results/new.json
"""
from __future__ import annotations

import json
import math
import os
import random
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

# 시나리오 묶음: 이름 -> LimbusBattleEnv 인자
SUITES: Dict[str, dict] = {
    "거울대전·속도표적": {"scenario": "mirror", "targeting": "speed"},
    "거울대전·무작위표적": {"scenario": "mirror", "targeting": "random"},
    "실제적·속도표적": {"scenario": "encounter", "targeting": "speed"},
    "실제적·약자집중": {"scenario": "encounter", "targeting": "lowest_hp"},
}


@dataclass
class Episode:
    seed: int
    result: str
    reward: float
    turns: int
    clash_wins: int
    clash_losses: int
    ally_deaths: int
    damage_dealt: float
    damage_taken: float


@dataclass
class EvalReport:
    policy: str
    episodes: int
    win_rate: float
    lose_rate: float
    timeout_rate: float
    avg_reward: float
    avg_turns: float
    avg_clash_win_rate: float
    avg_ally_deaths: float
    win_ci: tuple = (0.0, 0.0)
    reward_ci: tuple = (0.0, 0.0)
    suite: str = ""
    per_episode: List[Episode] = field(default_factory=list, repr=False)

    def line(self) -> str:
        return (f"{self.policy:<10} 승률 {self.win_rate * 100:5.1f}% "
                f"[{self.win_ci[0] * 100:4.1f}~{self.win_ci[1] * 100:4.1f}] · 패배 {self.lose_rate * 100:5.1f}% · "
                f"시간초과 {self.timeout_rate * 100:4.1f}% · 평균 보상 {self.avg_reward:7.1f} · "
                f"평균 턴 {self.avg_turns:4.1f} · 합 승률 {self.avg_clash_win_rate * 100:4.1f}% · "
                f"아군 사망 {self.avg_ally_deaths:.2f}")


def wilson(k: int, n: int, z: float = 1.96) -> tuple:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def mean_ci(xs: List[float], z: float = 1.96) -> tuple:
    n = len(xs)
    if n < 2:
        return (xs[0], xs[0]) if xs else (0.0, 0.0)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    h = z * sd / math.sqrt(n)
    return (m - h, m + h)


def run_episode(env, policy, seed: int) -> Episode:
    env.reset(seed=seed)
    if hasattr(policy, "reseed"):
        policy.reseed(seed)
    done, total = False, 0.0
    cw = cl = deaths = 0
    dealt = taken = 0.0
    info = {}
    while not done:
        _, r, term, trunc, info = env.step(policy.act(env))
        ev = info["events"]
        total += r
        cw += ev.clash_wins
        cl += ev.clash_losses
        deaths += ev.ally_deaths
        dealt += ev.damage_dealt
        taken += ev.damage_taken
        done = term or trunc
    return Episode(seed, info["result"], total, info["turn"], cw, cl, deaths, dealt, taken)


def summarize(name: str, eps: List[Episode], suite: str = "") -> EvalReport:
    n = max(1, len(eps))
    wins = sum(e.result == "win" for e in eps)
    cw = sum(e.clash_wins for e in eps)
    cl = sum(e.clash_losses for e in eps)
    return EvalReport(
        name, len(eps), wins / n, sum(e.result == "lose" for e in eps) / n,
        sum(e.result == "timeout" for e in eps) / n, sum(e.reward for e in eps) / n,
        sum(e.turns for e in eps) / n, cw / max(1, cw + cl), sum(e.ally_deaths for e in eps) / n,
        wilson(wins, len(eps)), mean_ci([e.reward for e in eps]), suite, eps)


def evaluate(env, policy, episodes: int = 100, seed: int = 0) -> EvalReport:
    eps = [run_episode(env, policy, seed + k) for k in range(episodes)]
    return summarize(getattr(policy, "name", type(policy).__name__), eps)


# ---------------------------------------------------------------------- 병렬 평가
def _worker(args):
    env_kwargs, policy_factory, seeds = args
    from env.limbus_env import LimbusBattleEnv
    env = LimbusBattleEnv(**env_kwargs)
    pol = policy_factory()
    return [run_episode(env, pol, s) for s in seeds]


def evaluate_parallel(env_kwargs: dict, policy_factory: Callable, episodes: int, seed: int = 0,
                      workers: Optional[int] = None) -> List[Episode]:
    """정책 팩토리는 모듈 최상위 함수여야 한다(프로세스로 넘기기 위해)."""
    workers = workers or max(1, min(8, (os.cpu_count() or 2)))
    seeds = list(range(seed, seed + episodes))
    if workers <= 1 or episodes < 40:
        return _worker((env_kwargs, policy_factory, seeds))
    chunks = [seeds[i::workers] for i in range(workers)]
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(_worker, [(env_kwargs, policy_factory, c) for c in chunks]))
    eps = [e for p in parts for e in p]
    return sorted(eps, key=lambda e: e.seed)


def paired_diff(a: List[Episode], b: List[Episode], n_boot: int = 2000, seed: int = 0) -> dict:
    """같은 시드끼리 짝지어 b - a 승률 차이와 부트스트랩 95% 구간."""
    ma = {e.seed: e.result == "win" for e in a}
    pairs = [(ma[e.seed], e.result == "win") for e in b if e.seed in ma]
    n = len(pairs)
    if n == 0:
        return {"n": 0}
    diffs = [int(y) - int(x) for x, y in pairs]
    d = sum(diffs) / n
    rng = random.Random(seed)
    boots = sorted(sum(diffs[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    lo, hi = boots[int(0.025 * n_boot)], boots[int(0.975 * n_boot) - 1]
    only_b = sum(1 for x, y in pairs if y and not x)
    only_a = sum(1 for x, y in pairs if x and not y)
    return {"n": n, "diff": d, "ci": (lo, hi), "only_b_wins": only_b, "only_a_wins": only_a}


def run_suites(policies: Dict[str, Callable], episodes: int = 1000, seed: int = 0,
               suites: Optional[Dict[str, dict]] = None, base_env: Optional[dict] = None,
               workers: Optional[int] = None, verbose: bool = True) -> dict:
    """모든 시나리오 묶음 × 정책을 돌린다. 반환값은 save_results로 저장할 수 있는 dict."""
    suites = suites or SUITES
    base_env = base_env or {}
    out = {"meta": _meta(episodes, seed), "suites": {}}
    for sname, skw in suites.items():
        env_kwargs = {**base_env, **skw}
        res = {}
        t0 = time.time()
        for pname, factory in policies.items():
            eps = evaluate_parallel(env_kwargs, factory, episodes, seed, workers)
            res[pname] = summarize(pname, eps, sname)
        names = list(policies)
        diffs = {f"{names[k]}→{names[0]}": paired_diff(res[names[k]].per_episode, res[names[0]].per_episode)
                 for k in range(1, len(names))}
        out["suites"][sname] = {"env": env_kwargs, "reports": res, "paired": diffs, "seconds": time.time() - t0}
        if verbose:
            print(f"■ {sname} ({episodes}판, {time.time() - t0:.0f}초)")
            for r in res.values():
                print("  " + r.line())
            for k, d in diffs.items():
                if d.get("n"):
                    print(f"  차이 {k}: {d['diff'] * 100:+.1f}%p [{d['ci'][0] * 100:+.1f} ~ {d['ci'][1] * 100:+.1f}]"
                          f" (한쪽만 이긴 판 {d['only_b_wins']} vs {d['only_a_wins']})")
    return out


def _meta(episodes, seed) -> dict:
    try:
        cwd = Path(__file__).parent
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                cwd=cwd).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], capture_output=True, text=True,
                               cwd=cwd.parent).stdout.strip()
        if commit and dirty:
            commit += "+수정중"
    except Exception:
        commit = ""
    return {"episodes": episodes, "seed": seed, "commit": commit, "date": time.strftime("%Y-%m-%d %H:%M")}


def save_results(results: dict, path: str | Path):
    def enc(o):
        if isinstance(o, EvalReport):
            d = asdict(o)
            d.pop("per_episode")
            d["episodes_detail"] = [[e.seed, e.result, round(e.reward, 1), e.turns] for e in o.per_episode]
            return d
        raise TypeError(type(o))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(results, default=enc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def compare_files(old_path: str | Path, new_path: str | Path) -> List[str]:
    """저장한 두 결과 파일을 시나리오·정책별로 비교한다. 같은 시드면 짝지은 차이도 계산한다."""
    old = json.loads(Path(old_path).read_text(encoding="utf-8"))
    new = json.loads(Path(new_path).read_text(encoding="utf-8"))
    lines = [f"이전 {old['meta'].get('commit', '')} ({old['meta'].get('date', '')}) → "
             f"새 {new['meta'].get('commit', '')} ({new['meta'].get('date', '')})"]
    for sname, s in new["suites"].items():
        o = old["suites"].get(sname)
        if not o:
            continue
        lines.append(f"■ {sname}")
        for pname, r in s["reports"].items():
            ro = o["reports"].get(pname)
            if not ro:
                continue
            e_old = [Episode(x[0], x[1], x[2], x[3], 0, 0, 0, 0, 0) for x in ro["episodes_detail"]]
            e_new = [Episode(x[0], x[1], x[2], x[3], 0, 0, 0, 0, 0) for x in r["episodes_detail"]]
            d = paired_diff(e_old, e_new)
            ci = f" [{d['ci'][0] * 100:+.1f} ~ {d['ci'][1] * 100:+.1f}]" if d.get("n") else ""
            lines.append(f"  {pname:<10} 승률 {ro['win_rate'] * 100:5.1f}% → {r['win_rate'] * 100:5.1f}%"
                         f" ({(r['win_rate'] - ro['win_rate']) * 100:+.1f}%p{ci}) · 평균 보상 "
                         f"{ro['avg_reward']:.0f} → {r['avg_reward']:.0f}")
    return lines
