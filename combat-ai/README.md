# combat-ai: 림버스 전투 계산기 · 가상 전투 환경

자율 플레이 AI 계획서의 **3단계(전투 규칙 계산기)** 와 **5단계용 가상 전투 환경**이에요.
모두 게임 밖에서만 돌아가고, 게임 화면이나 입력에는 손대지 않아요.
인격·E.G.O 스킬은 사이트 데이터(`../planner/ids-detail.json`, `../planner/egos.json`)를 그대로 읽어요.

## 설치와 실행

```bash
cd combat-ai
pip install -r requirements.txt      # numpy, gymnasium(선택), pytest

python main.py skills "LCB Sinner Don Quixote"                       # 스킬 보기
python main.py clash "LCB Sinner Don Quixote" 3 "LCB Sinner Yi Sang" 3 --sp-a 20   # 합 계산
python main.py demo --seed 3          # 가상 전투 한 판 (계산기 정책)
python main.py eval --episodes 200    # 무작위 vs 계산기 정책 비교
python main.py imitate                # 모방학습 예제 (계산기 정책 기록 → 학습 → 평가)
python main.py train-rl               # 강화학습 (stable-baselines3, sb3-contrib 필요)
python -m pytest -q                   # 테스트
```

인격 이름은 영문 이름 일부로 찾아요 (예: `"W Corp. L3 Cleanup Agent Ishmael"`).

## 폴더

| 폴더 | 내용 |
|---|---|
| `battle/` | 계산기. `skill_calculator`(앞면 확률·위력 분포), `clash_calculator`(합 결과 정확한 확률), `damage_calculator`(내성·흐트러짐·합 횟수 보너스 피해), `resource_manager`(죄악 자원·공명·E.G.O 비용·패시브 조건), `data_loader`(사이트 데이터 읽기), `rules`(규칙 상수) |
| `env/` | `battle_sim`(가상 전투 규칙), `limbus_env`(Gymnasium 환경, 행동 마스크 포함) |
| `agent/` | `policy`(무작위, 계산기 탐욕 정책), `action_space`(행동 인코딩) |
| `learning/` | `reward`(보상 가중치), `imitation_learning`(numpy 행동 복제), `reinforcement_learning`(MaskablePPO) |
| `dataset/` | `recorder`(SQLite 플레이 기록) |
| `evaluation/` | `performance`(정책 비교) |

## 계산 규칙

- 앞면 확률 = 50% + 정신력% (정신력 -45~45)
- 합: 양쪽이 남은 코인을 모두 던져 비교, 진 쪽이 코인 1개를 잃음, 같으면 다시 던짐. 동적 계획법으로 승률·남은 코인 분포·평균 합 횟수를 정확히 계산 (몬테카를로와 대조하는 테스트 있음)
- 공격: 코인을 하나씩 던지며 앞면이 누적됨. 코인 피해 = 위력 × 물리 내성 × 죄악 내성 × 레벨 보정 × (1 + 합 횟수 × 3%)
- 흐트러짐: 체력이 구간을 넘으면 다음 턴 끝까지 행동 불가, 내성 ×2.0 / ×2.5 / ×3.0

## 아직 단순화한 부분

- 패시브 효과, 코인 효과(출혈·화상·진동 등 상태 이상), 조건부 위력 보너스는 피해에 넣지 않았어요. 조건 충족 여부(공명·보유)만 계산해요. 합 계산에는 `--bonus-a/--bonus-b`로 위력 보너스를 직접 넣을 수 있어요.
- 광역 공격(공격 가중치), 수비 스킬 세부 규칙(수비는 합만 하고 이기면 피해를 막는 것으로 처리)
- 정신력 증감량, 죄악 자원 획득량, 흐트러짐 구간(65%/35%)은 추정치예요. `battle/rules.py`에서 조정해요.
- 적은 실제 적 데이터가 없어서 인격 데이터로 만든 가상 적이에요. 적은 무작위로 스킬과 대상을 골라요.

## 현재 성능 (3 대 3, 무작위 편성 100판)

| 정책 | 승률 |
|---|---|
| 무작위 | 33% |
| 계산기 탐욕 | 66% |
| 모방학습 (계산기 정책 300판 학습) | 34% |

모방학습은 파이프라인이 동작하는지 확인하는 수준이에요. 다음 단계는 계산기 예측을 더 잘 쓰는 모델(PyTorch)과 강화학습이에요.
