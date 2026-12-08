"""보상 함수. 값은 계획서의 초기 예시이며 실험하면서 조정한다.

합 승리만 보상하면 피해량이 낮거나 자원을 낭비하는 전략을 배울 수 있어서
피해량, 처치, 전투 결과를 함께 넣었다.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass
class RewardWeights:
    kill: float = 100.0
    clash_win: float = 10.0
    clash_loss: float = 0.0
    ally_death: float = -100.0
    battle_win: float = 500.0
    battle_lose: float = -500.0
    timeout: float = -100.0
    unnecessary_ego: float = -10.0
    damage_dealt: float = 0.5      # 체력 피해 1당
    damage_taken: float = -0.5
    stagger_dealt: float = 15.0
    invalid_action: float = -5.0
    turn_penalty: float = -1.0     # 전투를 질질 끄는 것 방지

    def to_dict(self):
        return asdict(self)


def compute_reward(ev, result, w: RewardWeights | None = None) -> float:
    w = w or RewardWeights()
    r = (w.kill * ev.kills + w.clash_win * ev.clash_wins + w.clash_loss * ev.clash_losses
         + w.ally_death * ev.ally_deaths + w.unnecessary_ego * ev.unnecessary_egos
         + w.damage_dealt * ev.damage_dealt + w.damage_taken * ev.damage_taken
         + w.stagger_dealt * ev.staggers_dealt + w.invalid_action * ev.invalid_actions
         + w.turn_penalty)
    if result == "win":
        r += w.battle_win
    elif result == "lose":
        r += w.battle_lose
    elif result == "timeout":
        r += w.timeout
    return r
