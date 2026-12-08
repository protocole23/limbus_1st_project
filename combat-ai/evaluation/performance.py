"""정책 성능 비교: 같은 시드의 전투를 여러 번 돌려 승률, 평균 보상 등을 비교한다."""
from __future__ import annotations

from dataclasses import dataclass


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

    def line(self) -> str:
        return (f"{self.policy:<10} 승률 {self.win_rate * 100:5.1f}% · 패배 {self.lose_rate * 100:5.1f}% · "
                f"시간초과 {self.timeout_rate * 100:4.1f}% · 평균 보상 {self.avg_reward:7.1f} · "
                f"평균 턴 {self.avg_turns:4.1f} · 합 승률 {self.avg_clash_win_rate * 100:4.1f}% · "
                f"아군 사망 {self.avg_ally_deaths:.2f}")


def evaluate(env, policy, episodes: int = 100, seed: int = 0) -> EvalReport:
    results = {"win": 0, "lose": 0, "timeout": 0}
    tot_r = tot_t = cw = cl = deaths = 0.0
    for ep in range(episodes):
        env.reset(seed=seed + ep)
        done = False
        while not done:
            _, r, term, trunc, info = env.step(policy.act(env))
            ev = info["events"]
            tot_r += r
            cw += ev.clash_wins
            cl += ev.clash_losses
            deaths += ev.ally_deaths
            done = term or trunc
        results[info["result"]] += 1
        tot_t += info["turn"]
    n = max(1, episodes)
    return EvalReport(getattr(policy, "name", type(policy).__name__), episodes,
                      results["win"] / n, results["lose"] / n, results["timeout"] / n,
                      tot_r / n, tot_t / n, cw / max(1, cw + cl), deaths / n)
