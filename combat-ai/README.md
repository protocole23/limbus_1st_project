# combat-ai: 림버스 전투 계산기 · 가상 전투 환경

자율 플레이 AI 계획서의 **3단계(전투 규칙 계산기)** 와 **5단계용 가상 전투 환경**이에요.
모두 게임 밖에서만 돌아가고, 게임 화면이나 입력에는 손대지 않아요. CPU만으로 충분히 돌아가요.

데이터
- 인격·E.G.O 스킬: 사이트 데이터(`../planner/ids-detail.json`, `../planner/egos.json`)
- 인격 흐트러짐 구간·방어 레벨 보정·체력 성장, 실제 적 349명: 림버스 위키에서 받은 `gamedata/` (CC BY-SA).
  `python tools/fetch_wiki_data.py`로 다시 받을 수 있어요.

## 설치와 실행

```bash
cd combat-ai
pip install -r requirements.txt      # numpy, gymnasium(선택), pytest

python main.py skills "LCB Sinner Don Quixote"                       # 스킬 보기
python main.py clash "LCB Sinner Don Quixote" 3 "LCB Sinner Yi Sang" 3 --sp-a 20   # 합 계산
python main.py demo --seed 3 --scenario encounter    # 위키 실제 적과 가상 전투 한 판
python main.py guide "LCB Sinner Yi Sang"            # 인격별 사용법 보기
python main.py validate                              # 계산기 검증
python main.py eval --episodes 1000 --save results/new.json        # 시나리오별 정책 평가
python main.py eval-compare results/baseline.json results/new.json  # 이전 결과와 비교
python main.py imitate                # 모방학습 예제
python main.py train-rl               # 강화학습 (stable-baselines3, sb3-contrib 필요)
python -m pytest -q                   # 테스트
```

## 폴더

| 폴더 | 내용 |
|---|---|
| `battle/` | 계산기. `skill_calculator`(앞면 확률·위력 분포), `clash_calculator`(합 결과 정확한 확률, 첫 판 승률), `damage_calculator`(위키 피해 공식), `resource_manager`(죄악 자원·공명·E.G.O 비용·패시브 조건), `data_loader`(사이트·위키 데이터 읽기), `rules`(규칙 상수와 공식) |
| `env/` | `battle_sim`(가상 전투 규칙), `limbus_env`(Gymnasium 환경, 행동 마스크) |
| `validation/` | 계산기 검증. `cases/wiki_examples.json`(위키 계산 예시), `cases/observed_example.json`(실제 관측값 기록 형식) |
| `evaluation/` | 시나리오 묶음별 평가, 신뢰구간, 짝지은 비교, 결과 저장·비교 |
| `agent/` | 무작위·계산기 탐욕 정책, 행동 인코딩 |
| `learning/` | 보상 가중치, numpy 모방학습, MaskablePPO |
| `dataset/` | SQLite 플레이 기록 |
| `tools/` | 위키 데이터 받기 |
| `knowledge/` | 인격별 사용법 요약 197개(`identity-guides.json`, `src/`에서 `build.py`로 생성)와 미확인 영상 후보. `basis`는 근거: `review` 영문 공략, `summary` 일본어 단평과 스킬 설명, `skill_text` 스킬 설명만 |
| `results/` | 저장한 평가 결과 (`baseline.json`이 비교 기준) |

## 계산 규칙 (위키 기준)

- 앞면 확률 = 50% + 정신력% (정신력 -45~45)
- 합: 양쪽이 남은 코인을 모두 던져 비교, 진 쪽이 코인 1개를 잃음, 같으면 다시 던짐. 레벨이 높은 쪽은 차이 3당 합 위력 +1
- 코인 피해 = 내림(코인 위력 × (1 + 정적 보정)), 최소 1·최소 코인 위력의 5%
  - 정적 보정 = 물리 내성 보정 + 죄악 내성 보정 + 레벨 차이 보정 d/(|d|+25) + 합 횟수 × 0.03
  - 내성 보정: x≥1이면 x−1, x<1이면 (x−1)/2 (저항 x0.5는 −25%), 면역은 −50%
  - 흐트러짐: 물리 내성 보정이 +1 / +1.5 / +2 중 큰 값
- 정신력: 합 승리 10 × (1 + 0.2 × (합 횟수 − 1)), 합 패배 −3 × (1 + 0.1 × (합 횟수 − 1)), −45면 다음 턴 패닉
- 수비 스킬: 가드(보호막), 회피(코인마다 위력 비교), 반격(공격이 끝난 뒤 일방 공격)

## 가상 전투의 합 짝짓기 규칙

1. **맞합**: 적 슬롯이 아군 X를 노리고 X도 그 슬롯을 공격하면 속도와 상관없이 합
2. **가로채기**: 합 상대가 없는 적 슬롯을, 그 슬롯보다 빠른 아군이 공격하면 합. 적 공격 대상이 그 아군으로 바뀜
3. 맞합이 가로채기보다 먼저. 여러 아군이 가로채려 하면 빠른 아군, 속도가 같으면 배치 순서가 먼저
4. 나머지는 일방 공격. 처리 순서는 빠른 순. 처리 때 대상이 죽었으면 취소, 합 상대가 흐트러지면 남은 쪽이 일방 공격
5. E.G.O 자원은 빠른 아군부터 씀. 앞 아군이 자원을 먼저 써서 못 쓰면 스킬 A로 바뀜

적 행동 패턴: `speed`(빠른 적이 느린 아군을 노림, 위키 일반 전투 규칙) / `random` / `lowest_hp`(체력 낮은 아군 집중).
적은 슬롯(한 턴 행동 수)을 여러 개 가질 수 있고, 덱 장수(amt)대로 스킬을 뽑아요.

## 계산기 검증

`python main.py validate`가 세 가지를 확인해요.

1. **위키 계산 예시 13개**: 앞면 확률, 내성 보정, 흐트러짐, 레벨 차이 표, 최소 피해 (모두 통과)
2. **실제 게임 관측값**: `validation/cases/observed_example.json` 형식대로 적어 두면 비교해요
   - `clash_forecast`: 전투 준비 화면의 합 예측 % ↔ 계산기 첫 판 승률
   - `damage`: 코인 하나의 실제 피해 숫자 ↔ 계산값
   - `clash_result`: 실제 합 승패 기록으로 예측 보정(구간별 예측 vs 실제, Brier 점수)
3. **자체 일관성**: 시뮬레이터가 굴린 합 결과 빈도 ↔ 계산기 확률

실제 게임 관측값은 아직 하나도 없어요. 몇 판 기록해 주시면 그 값으로 계산기가 맞는지 바로 확인할 수 있어요.

## 평가

`python main.py eval`은 시나리오 4묶음(거울 대전·실제 적 × 적 행동 패턴)을 기본 1,000판씩, 정책마다 같은 시드로 돌려요.
승률에는 95% 신뢰구간, 정책 간 차이에는 짝지은 부트스트랩 구간을 붙여요. `--save`로 저장하고 `eval-compare`로 이전 결과와 비교해요.

### 기준 결과 (`results/baseline.json`, 3 대 3, 묶음마다 1,000판)

| 시나리오 | 계산기 탐욕 | 무작위 | 차이 (95% 구간) |
|---|---|---|---|
| 거울 대전 · 속도 표적 | 94.4% | 38.7% | +55.7%p (+52.6~+58.8) |
| 거울 대전 · 무작위 표적 | 92.1% | 37.7% | +54.4%p (+51.3~+57.5) |
| 실제 적 · 속도 표적 | 72.4% | 48.0% | +24.4%p (+21.5~+27.0) |
| 실제 적 · 약자 집중 | 64.1% | 40.5% | +23.6%p (+20.8~+26.3) |

## 아직 단순화한 부분

- 패시브 효과, 코인 효과(출혈·화상·진동 등 상태 이상), 조건부 위력 보너스, 치명타
- 광역 공격(공격 가중치), 적의 수비 스킬, 턴마다 늘어나는 슬롯, 침식, 부위가 여럿인 환상체
- 수감자 정신력 증감, 처치·사망 시 정신력, 반격 공격 유형, 레벨 차이의 합 위력 보너스는 추정치(`battle/rules.py`)
- 적의 실제 AI 패턴은 위키에 없어서 위 세 가지 패턴으로 대신해요
