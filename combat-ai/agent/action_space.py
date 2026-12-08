"""행동 공간 설명과 변환 도우미.

유닛 하나의 행동 = (선택지, 대상)
  선택지 0: 이번 턴 보이는 스킬 A
  선택지 1: 이번 턴 보이는 스킬 B
  선택지 2: E.G.O (자원·정신력이 되는 것 중 위력 기댓값이 가장 높은 것)
  선택지 3: 수비 스킬 (나를 노리는 첫 공격과 합)
  대상: 적 슬롯 번호 (적 하나가 슬롯을 여러 개 가질 수 있음)
정수 인코딩: choice * max_slots + target
"""
from env.battle_sim import CHOICE_KO, N_CHOICES  # noqa: F401


def describe_action(choice: int, target: int) -> str:
    if choice == 3:
        return "수비"
    return f"{CHOICE_KO.get(choice, choice)} → 슬롯{target}"
