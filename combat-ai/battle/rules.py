"""전투 규칙 상수.

공개된 게임 규칙을 바탕으로 정리한 값이다. "추정" 표시가 붙은 값은
게임 안에서 직접 확인하지 못한 값이라 실제 플레이 기록과 비교해 조정해야 한다.
"""

# 정신력(SP) 범위와 앞면 확률: P(앞면) = 50% + SP%
SP_MIN = -45
SP_MAX = 45

# 합(clash)이 같은 값으로 끝없이 비기는 것을 막는 안전장치
MAX_CLASH_ROUNDS = 99

# 합 횟수 1회당 합 승리 측 피해량 보너스 (+3%)
CLASH_COUNT_DAMAGE_BONUS = 0.03

# 물리(참격·관통·타격) 내성 배율
RESIST_MULT = {
    "fatal": 2.0,      # 취약
    "weak": 1.5,       # 약점
    "normal": 1.0,     # 보통
    "endure": 0.75,    # 견딤
    "ineff": 0.5,      # 저항
    "immune": 0.0,     # 면역
}

# 흐트러짐 단계별로 물리 내성이 이 값으로 바뀐다
STAGGER_RESIST = {1: 2.0, 2: 2.5, 3: 3.0}

# 공격 레벨 - 방어 레벨 차이 보정: 1 + d / (|d| + 25)
LEVEL_DIFF_DIVISOR = 25

# 정신력 변화 (추정, 조정 필요)
SP_ON_CLASH_WIN = 10
SP_ON_CLASH_LOSE = -5     # 추정
SP_ON_KILL = 10           # 추정
SP_ON_ALLY_DEATH = -10    # 추정

# 스킬 사용 1회당 얻는 죄악 자원 (추정, 공명 보너스 미반영)
SIN_PER_SKILL_USE = 1

SINS = ("wrath", "lust", "sloth", "gluttony", "gloom", "pride", "envy")
SIN_KO = {
    "wrath": "분노", "lust": "색욕", "sloth": "나태", "gluttony": "탐식",
    "gloom": "우울", "pride": "오만", "envy": "질투",
}
ATTACK_TYPES = ("slash", "pierce", "blunt")
ATTACK_TYPE_KO = {"slash": "참격", "pierce": "관통", "blunt": "타격",
                  "guard": "수비", "evade": "회피", "counter": "반격"}

# 인격 덱 구성: 스킬 1 ×3, 스킬 2 ×2, 스킬 3 ×1. 매 턴 2장을 보여 준다
DEFAULT_SKILL_COPIES = (3, 2, 1)
HAND_SIZE = 2
