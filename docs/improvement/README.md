# Dynamic EQS 실험 계획 · 역할별 고정값으로도 같은 성과를 낼 수 있는가

[실험 명세](design.json) · [경기 배정표](schedule.csv) · [포트폴리오 점검](portfolio-review.ko.md) · [Attention 비교 집계](eqs_metrics.csv)

2026.12.19 | [검토한 소스 04d7d89](https://github.com/yoosunghong/Dynamic-EQS/tree/04d7d8923b6736afa71441a8af3f79c123bb6392) | UE 5.6 · Schola 2.0.1 · Training_Basic2

코드와 에셋 이름을 점검하고 경기 배정표를 오프라인 검증했다. 엔진 변경과 실험 실행은 아직 계획 단계다. JSON과 CSV는 새 평가기가 읽을 명세다.

## 구현 상태 (2026-12-19 갱신)

아래 계획 중 코드로 옮긴 부분이다. **실험은 아직 한 경기도 실행하지 않았고, C++ 변경은 UE 5.6에서 컴파일됐지만 실행 검증 전이다.** 구현은 `feature-fixed-vs-dynamic-eval` 브랜치에 커밋되어 있다.

| 항목 | 상태 |
|---|---|
| README 관측 차원 218 → 226 | 반영 |
| 중립화 후 점수 누수(§3) | 수정. 점수 지급 직전과 중립화 시점에 실제 소유자 재집계. 빌드 후 `--selftest`와 `cp_count_mismatch` 검사로 확인 필요 |
| 리셋 후 소유 수 재집계·거점 재할당(§3-4) | 수정. 훈련 리셋에도 적용되므로 수정 전후 데이터를 합치지 않는다 |
| 리셋 시드·옵션 전달, 슬롯→환경 ID 변환(§3-1, 2) | 반영. 오프라인 테스트 통과 |
| EvalMode·PairId·RolePhase·OpponentTier 파싱(§3-3) | 반영. 빌드 통과, 미실행 |
| 종료 스냅샷, 점수 출처별 집계, 평가용 info(§3, §5) | 반영. 빌드 통과, 미실행 |
| 엄격 평가 모드: 패딩·0 대체 금지, MatchEnded만 종료로 인정(§2, §3) | 반영. 오프라인 테스트 통과 |
| 평가기·평균 산출·분석(§2, §4, §5) | [experiments/project1_fixed_vs_dynamic](../../experiments/project1_fixed_vs_dynamic/README.md). 오프라인 테스트 33건 통과 |
| 난수 스트림 분리, 리셋 중 선행 행동 차단 검증, Cover 컨텍스트 격리(§3-5~7) | 미착수 |
| 7축 전달 테스트(§2), 보정·파일럿·본실험(§4), 외부 포트폴리오 교정, §6 | 미착수 |

## 다음 세션 인수인계

**다음 작업은 3번과 5번(훈련 경로 회귀 확인, `--selftest`)이다.** 1·2·4번은 끝났다. 맵은 엔진에서 로드되지만 Python을 연결해 경기를 돌린 적은 없다. 아래 순서를 지키고, 앞 단계가 통과하기 전에는 뒤 단계로 넘어가지 않는다. 각 단계를 끝내면 위 상태 표와 이 목록을 갱신한다.

### 작업 순서

1. **체크아웃 복원 확인.** **완료(2026-12-20). 전체 체크아웃을 받을 필요가 없다.** 이 작업 사본은 부분 클론이고 sparse-checkout으로 추적 파일 4,041개가 디스크에 없다. 모두 `Content` 아래 `.uasset`이며 Paragon 캐릭터·오디오·FX가 대부분이다.
   - 정적 추적: 디스크에 있는 패키지 1,951개, `Config`, `Source`, DynamicEQS 플러그인 어디에서도 빠진 파일을 참조하지 않는다. Training_Basic2에서 도달 가능한 패키지 762개는 모두 존재한다.
   - 엔진 로드: `UnrealEditor-Cmd.exe DE.uproject /Game/Game/Maps/Training/Training_Basic2 -game -nullrhi -nosound -unattended`로 맵이 14.5초에 로드됐다. 게임 모드 `BP_TrainingGameMode_C`, 환경 8개(EnvID 0~7), 환경당 정책 에이전트 5명 등록, Schola 서버 `127.0.0.1:50051` 기동. 빠진 파일로 인한 로드 실패는 없다. Git Bash에서 실행할 때는 `MSYS_NO_PATHCONV=1`을 붙여야 `/Game/...` 경로가 깨지지 않는다.
   - 체크아웃과 무관하게 원래 있던 경고: `DEGameMode` 생성자가 찾는 `BP_ThirdPersonCharacter`의 부모 클래스 `GameAI_ProjectCharacter`가 없음(맵은 `BP_TrainingGameMode_C`를 쓰므로 영향 없음), 저장소에 없는 `BP_FollowerAgent` 참조, 애님 블루프린트 `ABP_AssaultAgent`의 0 나누기.
   - **맵의 실제 규칙은 `MaxMatchDuration=600`, `WinScoreThreshold=600`이다.** §5에 적힌 기본값(선취 500점, 제한 300초)과 다르다. 평가기는 런타임 값을 기록하므로 동작에는 문제가 없지만, §4의 소요 시간 환산은 실제 측정으로 다시 잡는다.
   - Python이 연결되지 않은 약 54초 동안 Red 스크립트 에이전트의 EQS 쿼리가 3,206회 결과 없이 대체 이동으로 넘어갔다. Blue가 움직이지 않는 상태라 정상인지 판단할 수 없다. `--selftest`와 보정 단계의 `decisions.csv`에서 실패율을 확인한다.
   - 첫 실행 시 엔진의 PythonScriptPlugin이 `Intermediate/PipInstall`에 torch 2.5.1+cu124 등을 설치한다(4.8GB, 1회).
2. **C++ 빌드.** UE 5.6은 `E:\UE\UE_5.6`에 있다. Binaries와 Intermediate가 없으므로 첫 빌드는 전체 빌드다.
   ```
   E:\UE\UE_5.6\Engine\Build\BatchFiles\Build.bat DEEditor Win64 Development -Project="E:\Github\dynamic-eqs\DE.uproject" -WaitMutex
   ```
   **완료(2026-12-19).** `Result: Succeeded`, DE 모듈 전체 컴파일, 프로젝트 소스의 오류·경고 0건. 경고 63건은 모두 엔진 헤더의 C4996(폐기 예고)이며 MSVC 14.50을 쓴 탓이다(UE 5.6 권장은 14.38.33130). 로그는 `Saved/Logs/claude_build.log`.

   빌드 전에 필요한 준비: `Plugins/Schola-2.0.1/Source/ThirdParty/gRPC/Win64/lib`는 `.gitignore`의 `lib/`·`*.lib` 규칙 때문에 저장소에 없다. 새 체크아웃에서는 [Schola 공식 저장소](https://github.com/GPUOpen-LibrariesAndSDKs/Schola)의 `v2.0.1` 태그(커밋 `f7e9e575`)에서 같은 경로의 `.lib` 102개를 받아 넣는다. 이 저장소의 `Win64/include`는 그 태그와 일치함을 확인했다. 없으면 컴파일 전에 `RulesError`로 실패한다.

   평가 계약(info 키 이름, 옵션 키 이름)을 바꾸면 [run_eval.py](../../experiments/project1_fixed_vs_dynamic/run_eval.py)와 [fake_schola.py](../../experiments/project1_fixed_vs_dynamic/tests/fake_schola.py)도 함께 바꾼다.
3. **훈련 경로 회귀 확인.** 리셋 후 거점 재할당과 소유 수 재집계는 훈련 리셋에도 적용된다. 옵션 없이 기존 방식으로 몇 에피소드를 돌려 리셋·종료가 정상인지 확인한다. `EvalMode` 옵션이 없으면 info에 평가용 키가 붙지 않아야 한다.
4. **Python 실행 환경.** **완료(2026-12-20).** 저장소 루트의 `.venv`(git 제외)에 Python 3.10 환경을 만들었다. 체크포인트는 Python 3.10·ray 2.52.1로 저장된 cloudpickle이라 3.11 이상에서는 열리지 않는다(`TypeError: code() argument 13 must be str, not int`). 이 환경에서 세 역할 모두 Self+Cross(각 268,111 파라미터)로 누락·잉여 키 없이 로드되고 오프라인 테스트 33건이 통과한다. 재현 명령:
   ```
   uv venv --python 3.10 .venv
   uv pip install --python .venv "ray[rllib]==2.52.1" torch numpy gymnasium scipy pytest ./Plugins/Schola-2.0.1/Resources/python
   ```
   설치된 버전은 ray 2.52.1, torch 2.14.1+cpu, numpy 2.2.6, gymnasium 1.1.1, schola 2.0.1이다. 평가 명령은 모두 `.venv\Scripts\python.exe`로 실행한다.
5. **엔진 계약 검증.** 8개 환경으로 맵을 띄우고 `python run_eval.py --selftest`를 실행한다. 같은 시드 설정을 두 번 보내 초기 상태를 대조하고, 한 배치를 끝까지 돌려 모든 경기가 엔진의 종료 조건으로 끝나는지 본다. 실패하면 모델 비교에 들어가지 않는다. 이어서 중립화 후 3초 이상 방치한 경기에서 `cp_count_mismatch`가 0건인지 확인한다.
6. **남은 신뢰성 작업(P0).** 통과 후 착수한다.
   - 7개 축 전달 테스트(§2): 한 축씩 −1/0/+1로 바꿔 요청 파라미터와 후보 점수 변화를 기록한다.
   - 리셋 중 선행 행동 차단 검증(§3-5): `SetDifficultyTier`가 리셋 중 이동을 유발하지 않는지 본다.
   - Cover 컨텍스트 격리(§3-7): 다른 경기장의 엄폐물이 섞이는지 검사한다.
   - 난수 스트림 분리(§3-6): 파일럿의 H 반복 변동이 크면 수행한다. 작으면 한계로 기록하고 넘어간다.
7. **실험 실행(P1).** 보정 24경기 → `make_mean.py` → 파일럿 96경기 → 분석 기준 동결 → 본실험 432경기 → `analyze.py`. 명령은 [실험 README](../../experiments/project1_fixed_vs_dynamic/README.md)에 있다. 파일럿에서 H 반복 변동을 보고 본실험 진행 여부를 정한다.
8. **기존 근거 정리와 산출물(P0·P1).** 아래 표에 맞춰 외부 한·영 포트폴리오의 관측표·학습 조건·결론을 교정한다. 외부 사이트 소스는 이 저장소 밖에 있다. 저장소 README의 관측표는 이미 고쳤다. 실험이 끝나면 manifest, §5 표, 블록별 차이 그래프, 무효 경기 목록을 실험 폴더에 연결한다.
9. **범위 확장(P2).** §6의 강한 고정군과 상태 무관 재생, 배포 비용 측정.

### 알려진 위험

- **미검증 가정.** 평가기는 엔진이 내보내는 info 키와 형식을 [fake_schola.py](../../experiments/project1_fixed_vs_dynamic/tests/fake_schola.py)가 흉내 낸 대로 가정한다. 실제 엔진 출력과 다르면 `--selftest`에서 드러난다. 그때는 엔진과 가짜 프로토콜 중 틀린 쪽을 고치고 오프라인 테스트를 다시 돌린다.
- **리셋 시드·옵션의 슬롯 순서.** Schola가 `seeds[slot]`을 커넥터 순서로 적용한다는 전제로 변환했다. `--selftest`의 `SeedEffective` 대조로 확인된다.
- **수정 전후 데이터.** 점수 누수와 리셋 재할당 수정은 훈련에도 영향을 준다. 이 커밋 이전의 학습 곡선·평가 수치와 이후 수치를 한 표에 합치지 않는다.
- **같은 시드 ≠ 같은 궤적.** 전투 난수가 전역 스트림을 쓴다. 초기 상태만 일치한다.

### 기존 결과와 수정할 표현

| 항목 | 근거와 공개 범위 |
|---|---|
| 입력 | [README](../../README.md)의 218과 [policy.py](../../DE_Training/training/policy.py)·[train.py](../../DE_Training/training/train.py)의 차이를 해소한다. 아군에 hp_delta가 있어 7 + 8×9 + 8×8 + 8×7 + 24 + 3 = **226**이다. 중앙 critic 추가 71을 포함하면 297이다. 슬롯 범위와 그림도 함께 수정한다. |
| 상대와 규모 | train.py의 현 승격 기준 55%·65%와 Scripted Tier 3을 기준으로 명시한다. 과거 25%·40%, self-play, 혼합 설정과 구분한다. EC2 한 대에서 UE 4개를 띄운 기록과 다중 노드 확장 설계도 구분한다. |
| [기존 Attention 비교](../../experiments/project1_unreal_evaluation/outputs/results_step2_unreal_evaluation.en.md) | Cross-only → Self+Cross 각각 24경기. 팀 스텝별 최근접 거점 고유 수/5는 0.3184 → 0.4542, 다섯 명 모두 한 거점에 가장 가까운 비율은 46.47% → 16.01%, 승리는 3 → 7경기다. 최근접 거점 분산과 실제 소유 시간을 구분한다. 훈련 중 약 70% 승률은 별도 조건이다. 이 수치로 고정 대비 동적 개선을 주장하지 않는다. |
| 실행 안정성 | [Schola PR #2](https://github.com/GPUOpen-LibrariesAndSDKs/Schola/pull/2)의 비동기 사망·리셋 회귀 사례와 본 프로젝트의 2.0.1 적용 범위를 명시한다. PR 리베이스 기준 2.1.1과 로컬 코드를 대조한다. |

주 지표는 거점·킬을 포함하는 게임의 실제 승리 규칙에 맞춰 **종료 점수 차**로 정한다. 거점 소유 시간 차는 메커니즘을 확인할 핵심 보조 지표다. §5의 D−M이 주 비교이며 D−H는 보조 비교다. M은 역할별 평균에 한정된다. 이 실험 하나로 가능한 모든 고정 정책에 대한 우위를 말할 수 없다.

## 1. 비교 대상

같은 5대5 거점전에서 Blue가 상황에 따라 EQS 가중치를 바꿀 때, 역할마다 하나의 벡터를 모든 스텝에 보내는 두 방식보다 경기 종료 점수 차가 커지는지 측정한다. 기존 Attention A/B는 두 동적 모델의 구조 비교이므로 분리한다.

| 조건 | 매 스텝 보내는 값 | 비교 목적 |
|---|---|---|
| H · manual | 개발자가 작성한 역할별 기본값 | D−H로 기존 수동 프리셋과의 실용적 차이를 본다. |
| M · mean | D를 따로 실행해 얻은 역할별 평균 벡터 | **주 비교 D−M**으로 동일 정책에서 상태별 출력 변화를 없앴을 때 손실을 측정한다. |
| D · dynamic | 기존 Self+Cross 정책의 결정론적 출력 | 학습 완료 모델을 고정한다. 세 조건 모두 같은 아군과 적 코드를 쓴다. |

### H의 실제 값

[GetBaseWeights](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Components/DEScriptedAIComponent.cpp#L194-L234)의 값과 [Actuator 대입 순서](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Schola/Actuators/DETacticalParameterActuator.cpp)를 대조했다.

| 역할 | 적 거점 | 아군 거점 | 엄폐 | 적 가시성 | 아군 근접 | 교전 거리 | 할당 거점 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Strike | 0.60 | 0.10 | 0.40 | 0.55 | 0.20 | 0.40 | −0.15 |
| Vanguard | 0.70 | 0.00 | 0.10 | 0.55 | 0.20 | −0.50 | −0.20 |
| Support | 0.00 | 0.00 | 0.50 | −0.20 | 0.70 | 0.30 | −0.10 |

[Scripted AI](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Components/DEScriptedAIComponent.cpp#L45-L101)에는 상태·티어·노이즈 수정, Support의 직접 추종과 별도 Tick이 있다. [ADEAgent](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Characters/DEAgent.cpp#L673-L754)는 bIsScriptedAI일 때만 150cm 재경로 억제를 한다. H에서는 상수만 가져오고 세 조건의 Blue는 모두 bIsScriptedAI=false로 둔다. 특히 Support의 기본값은 별도 추종 동작을 전제로 설계되므로 H를 수동 최적값이라고 해석하지 않는다.

### D와 M 고정

- D는 DE_Training/training_results/20260328_032546/best로 고정한다. [기존 로더](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/experiments/project1_attention_probe/ckpt_loader.py#L67-L110)에서 3역할 모두 Self+Cross인지 확인하고 추론용 키가 누락되면 중지한다. 모델 해시를 저장한다. [forward](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/DE_Training/training/policy.py#L416-L444)에 226개 관측을 넣는다. sample_action, 재학습, 최신 체크포인트 자동 선택은 끈다.
- M은 본실험과 시드가 겹치지 않는 24경기를 D로 먼저 돌린다. 각 경기·역할 안에서 실제 EQS 요청에 사용한 벡터를 평균한 후 경기별 평균 24개를 같은 비중으로 평균한다. 좌표는 clamp 이후, scale 이전이다. 쿼리 실패는 요청이 실행됐으므로 포함하며 사망으로 건너뛴 요청과 dummy만 제외한다. 역할별 유효 표본 수·표준편차·7개 평균을 mean.json에 저장하고 해시를 고정한다. 특정 역할의 유효 요청이 없는 경기는 원인을 조사한다. 기존 CSV에는 7개 가중치가 없다.
- H·M에서도 D를 계산한 뒤 전송 직전 값만 교체한다. Python 연산 부담을 맞추고 같은 상태에서 모델이 제안한 벡터와 실제 보낸 값을 함께 기록할 수 있다. 별도 비용 실험에서는 고정군의 모델 호출을 제거한다.

## 2. 구현 경계

평가기는 저장소 루트 기준 `experiments/project1_fixed_vs_dynamic/run_eval.py`에 만들고 이 문서와 같은 폴더의 명세와 배정표를 입력으로 사용한다. [기존 run_unreal_eval.py](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/experiments/project1_unreal_evaluation/run_unreal_eval.py#L142-L153)의 compute_actions와 실행 루프를 재사용한다. 훈련 코드는 유지한다.

```python
# 제안하는 평가 흐름. 기존 CLI만으로는 실행할 수 없다.
for batch in schedule.by_batch():
    obs, info = reset_with_manifest(batch)
    validate_initial_state(batch, obs, info)
    while not all_eight_finished():
        actions = {}
        for aid, o in active_agent_observations(obs):
            role = verified_role(o[223:226], aid)
            proposed = forward_eval(policies[role], o[:226])
            sent = choose(batch.arm, proposed, manual[role], load_mean(role) if batch.arm == "mean" else None)
            actions[aid] = validate_vector(sent)
            log_before_step(aid, role, proposed, sent)
        obs, reward, term, trunc, info = env.step(actions)
        record_new_terminal_snapshots_first(info, term, trunc)
        record_active_step_metrics(obs, info)
```

- [env_wrapper.py](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/DE_Training/training/env_wrapper.py#L376-L483)는 잘못된 벡터를 0으로 대체하거나 관측을 패딩할 수 있다. 평가에서는 원본 길이 226, 역할 one-hot·registry·UE Class 일치, NumPy float32 (7,), finite 및 범위 [−1,1]를 검사한다. 미등록 역할을 Strike로 묵시 처리하지 않는다.
- [TakeAction](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Schola/Actuators/DETacticalParameterActuator.cpp#L37-L83) → UpdateTacticalWeights → PerformTacticalAction → [ApplyWeightsToRequest](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Plugins/DynamicEQS/Source/DynamicEQS/Private/EQS/DynamicEQSExecutor.cpp#L20-L35) → RunInstantQuery(SingleResult) → MoveTo 경로를 유지한다. 고정군도 매 스텝 재전송한다. 바뀔 때만 보내면 쿼리·경로 재발행 주기까지 달라진다.
- TacticalPositioning.uasset에 일곱 이름이 있는 것을 확인했다. 실제 바인딩과 영향은 별도 검증한다. 고정 장면에서 한 축씩 −1/0/+1로 바꾸고 나머지 6축은 동일하게 둔다. 각 역할의 공격·방어·부상 아군 상황에서 요청 파라미터, 스케일, 후보 점수 변화와 선택 위치를 기록한다. 최종 위치가 같아도 점수가 달라질 수 있으므로 디버그용 AllMatching 또는 EQS 디버거를 쓴다. 본경기는 SingleResult를 유지한다.

## 3. 비교가 무효가 될 수 있는 코드 문제

### 시드·역할·리셋

1. [reset(seed=...)](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/DE_Training/training/env_wrapper.py#L484-L535)은 인자 없이 send_reset_msg()를 호출한다. [gRPC.py](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Plugins/Schola-2.0.1/Resources/python/schola/core/protocols/protobuf/gRPC.py#L109-L131)는 seeds·options 리스트를 지원하고 [HandleReset](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Plugins/Schola-2.0.1/Source/ScholaTraining/Private/GymConnectors/AbstractGymConnector.cpp#L294-L326)은 이를 리셋 전에 적용한다. 평가 분기에서 이 경로를 사용한다.
2. CSV는 UE EnvironmentId 기준이다. 전송은 seeds[slot] = row_by_env[env._slot_to_ue5[slot]].seed_sent로 한다. 옵션도 같은 순서로 만든다. [엔진 적용값](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Schola/DEScholaEnvironment.cpp#L399-L410)은 seed_sent + 1337 × EnvironmentId다. CSV의 seed_ue와 대조한다. reset은 step과 달리 반환 리스트의 재정렬이 보이지 않는다. slot과 env ID가 뒤집힌 테스트에서 agent ID를 확인하고, slot 기준이면 _reindex_step_lists를 한 번 적용한다.
3. [SetEnvironmentOptions_Implementation](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Public/Schola/DEScholaEnvironment.h#L56-L57)은 비어 있다. 평가 전용 EvalMode, PairId, RolePhase, OpponentTier를 파싱한다. [역할 순환](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Team/DESquadManager.cpp#L87-L167)의 EpisodeCount 대신 평가 시 양측 고정 슬롯 i에 [Strike,Vanguard,Support][(i+phase)%3]을 적용한다. 세 조합은 2/2/1, 1/2/2, 2/1/2다. 일반 훈련 동작은 바꾸지 않는다.
4. [ResetEnvironment](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Team/DEMatchManager.cpp#L736-L749)는 ResetTeams 다음에 ResetCapturePoint를 부른다. 초기 거점 재할당이 이 경로에 명시되지 않았다. 리셋 완료 후 첫 관측 전에 양 팀 [AssignBasesToAgents](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Team/DEMatchManager.cpp#L842-L941)와 초기 소유 수 재집계를 실행하고 [Blackboard](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/AI/EQS/DEEQSContext.cpp#L295-L328)와 AssignedBaseIndex가 같은지 검증한다. 이후 재할당은 같은 규칙에 따라 자연스럽게 달라지도록 둔다.
5. Red만 bIsScriptedAI=true, 5명 모두 Tier 3으로 고정한다. 저장된 scripted_ai_config.json 값은 1이다. 이번 Tier 3은 실험 설계상 선택이며 과거 설정을 추정한 값이 아니다. SetDifficultyTier는 이동을 유발하므로 리셋 중 선행 행동을 차단한다. 상태를 Patrol로 복원하고 추종 대상·타이머·경로·활성 능력·잔여 투사체를 확인한다.
6. Tier 3에도 [틱 간격](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Components/DEScriptedAIComponent.cpp#L35-L38), [탄 분산](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/GAS/Abilities/DEGA_Attack.cpp#L218-L226), [피해량](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/GAS/Abilities/DEGA_Attack.cpp#L404-L407), EQS 실패 시 대체 이동에 전역 난수가 남는다. 평가 모드에서는 환경·팀·슬롯·이벤트 종류별 난수 스트림을 분리하고 발사 순번을 기록한다. 틱 위상과 시뮬레이션 시간 증가량도 검증한다. 같은 시드가 완전히 동일한 궤적을 보장하지 않는다.
7. 같은 pair_id에서 양측 슬롯별 역할·스폰 위치·회전·HP·초기 할당·거점 소유·점수·상대 티어·상대 틱 간격을 비교한다. 초기 허용 오차는 위치 1cm, 회전 0.1°로 제안한다. 나머지 필드는 같아야 한다. [Cover 컨텍스트](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/AI/EQS/DEEQSContext.cpp#L426-L455)는 월드 전체 태그를 검색하므로 다른 병렬 경기장의 엄폐물이 섞이는지도 검사한다.

### 점수와 종료 판정

- [DECapturePoint.cpp](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Actors/DECapturePoint.cpp#L163-L180)에서 소유 거점이 중립으로 돌아갈 때 CurrentOwner=-1로 바뀐다. 이 분기에는 완전 점령 때의 델리게이트 호출이 보이지 않는다. 반면 [초당 점수](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Team/DEMatchManager.cpp#L159-L181)는 캐시된 CapturePointCount를 쓴다. 한 팀이 점령한 뒤 중립화하고 3초 이상 방치하는 테스트에서 실제 소유 수와 지급 점수를 대조한다. 불일치 시 양측 모두 동일하게 점수 지급 직전 5개 CP 소유자를 재집계한다. 중립화에 점령 보너스를 주지 않는다. 수정 전후 데이터는 합치지 않는다.
- [DETrainer::GetInfo](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Schola/Trainers/DETrainer.cpp#L897-L966)는 TeamScore0/1, MatchEnded, WinnerTeamID, IsAlive, Class 등을 내보낸다. WinnerTeamID는 경기 중에도 존재하고 [GetFinalWinnerTeamID](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Public/Team/DEMatchManager.h#L187)는 현재 선두 팀을 반환할 수 있다. [래퍼](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/DE_Training/training/env_wrapper.py#L622-L664)의 키 존재 검사로 끝내면 조기 종료 위험이 있다. 평가 시 MatchEnded=true와 엔진 종료 스냅샷으로 확정한다. 중간 term만 오면 원인 확인 후 무효로 기록한다.
- [MatchConditionTimerTick](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Team/DEMatchManager.cpp#L182-L219)에서 종료 순간에 reason, 점수, 시뮬레이션 시간, 승자를 고정하고 5명의 info 중 한 번만 소비한다. 제한 시간 도달에 따른 정상 판정은 포함하고 Python 강제 절단·통신 실패와 구분한다. [기존 루프](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/experiments/project1_unreal_evaluation/run_unreal_eval.py#L225-L296)는 완료 환경을 스텝 로그에서 건너뛴다. 새 완료 이벤트를 먼저 저장한 후 dummy를 제외한다.
- [관측 생성](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Private/Schola/Observers/DETacticalObserver.cpp#L465-L498)에서 거점 토큰 진행도는 0, 전략 가치는 0.5로 채워진다. 소유 시간을 계산할 때 실제 CP 소유자를 사용한다. 생존 판정은 IsAlive를 우선한다. 기존 HP>5% 필터는 살아 있는 저체력 대원도 제외한다. 5명 쏠림은 실제 5명 모두 생존한 팀 스텝만 분모에 넣는다.

## 4. 실행 순서와 예산

| 단계 | 배정 | 경기 수 | 통과 조건 |
|---|---|---:|---|
| 단위·통합 확인 | 배정표 외 | 별도 | 7축 전달·역할·시드·종료·중립화·재리셋 검증. 올바른 액션을 보내지 못한 경우 즉시 중단 |
| 평균 산출 | D × 3조합 × 8환경 | 24 | 평균 파일 생성, 각 역할의 출력 표준편차 및 포화 비율 확인 |
| 파일럿 | H, H 반복, M, D × 3조합 × 8환경 | 96 | 24개 쌍의 초기 상태 일치, H 재실행 변동과 각 조건의 점수 분포 확인 |
| 본실험 | 3조건 × 3조합 × 6순서 × 8환경 | 432 | 조건별 144경기, 같은 초기 조건의 완전한 세 경기 묶음 144개 |
| 합계 | 69번 전체 리셋 | **552** | 보정·파일럿은 본실험 분석에서 제외 |

[기존 측정](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/experiments/project1_unreal_evaluation/outputs/results_step2_unreal_evaluation.en.md#L10-L20)은 24경기 702.8초다. 단순 환산으로 본실험 약 3시간 31분, 전체 약 4시간 29분이다. 실제 측정 전 예상치다. 엔진 변경·빌드·느린 환경 대기·로깅·재실행 시간을 별도 확보한다.

### 경기 배정표 사용법

- CSV는 UTF-8 BOM을 포함한다. Python에서는 `open(path, encoding="utf-8-sig", newline="")`으로 열어 첫 열 이름이 `stage`인지 확인한다. 각 batch의 8개 환경 ID와 단일 조건, pair_id별 동일 시드·역할, 단계 간 시드 중복 0건, 본실험의 조합별 6순열을 실행 전 검사한다.
- [설계 명세](design.json)와 [경기 배정표](schedule.csv)를 읽는다. mean=null은 보정 전 상태다. D 보정 중에는 mean을 로드하지 않는다. M 실행 전에는 별도 mean.json의 3×7 유한값, 범위, 역할·축 순서, 체크포인트와 보정 시드 해시를 검증한다. 원래 명세는 보존한다.
- batch별로 8개 행을 모아 전체 환경을 한 번 리셋한다. 8경기가 모두 끝나야 다음 batch로 넘어간다. manual_repeat은 manual과 완전히 같은 값이다. 한 block은 같은 8개 환경을 조건별로 반복하는 단위다. pair_id는 같은 초기 조건을 식별한다. 본실험 각 block에서 세 조건 순서를 바꿨다. 역할 조합별 6개 순열을 모두 사용한다.
- 경기별 초기 상태가 다르거나 프로토콜이 깨진 경우 이유와 원자료를 보존하고 해당 block 전체를 같은 설정으로 다시 수행한다. 낮은 점수, 높은 EQS 실패율, 실제 경기 무승부는 제외 이유가 아니다.
- H 반복 결과로 평균 절대 점수차, 승패 일치율, 첫 궤적 분기 시점을 보고한다. 시작 조건 불일치, 조기 종료, 점수 오류가 있으면 진행을 멈춘다. D와 M의 예상 차이가 H 반복 변동에 묻히면 독립 블록을 늘리거나 난수와 타이머 통제를 보강한다. 본실험을 본 뒤 유리한 경기만 추가하지 않는다. 144는 순서·역할 균형을 위한 초기 예산으로 검정력을 보장하지 않는다.

## 5. 기록과 판단 기준

**주 지표**는 종료 시 Blue 점수 차 S = TeamScore1 − TeamScore0다. 각 pair_id에서 Δ = S(D) − S(M)을 계산한다. 보조 비교는 S(D) − S(H)다. 점수가 클수록 유리하다. [기본 설정](https://github.com/yoosunghong/Dynamic-EQS/blob/04d7d8923b6736afa71441a8af3f79c123bb6392/Source/DE/Public/Team/DEMatchManager.h#L296-L320)은 킬 5점, 점령 20점, 거점당 초당 1점, 선취 500점, 제한 300초다. 에디터에서 덮어쓸 수 있으므로 런타임 값을 저장한다. 보상은 역할마다 다르고 훈련 때 최적화된 값이라 보조로만 쓴다.

| 파일 | 필수 항목 |
|---|---|
| manifest.json | 소스·빌드·맵·체크포인트·mean 파일 해시, EQS 이름과 scale, 양측 팀/티어, 점수 규칙, 시간 설정 |
| initial.jsonl | pair_id, batch, env/slot, raw/effective seed, 양측 초기 상태, 거점 ID·위치·초기 소유자, 역할과 할당 |
| episodes.csv | arm, pair_id, block, 종료 이유, 승자, 점수 2개, 킬·점령·유지 점수 각각, 경기 시간, 유효 여부, 실패 사유 |
| decisions.csv | env·스텝·고정 슬롯·역할·생존, 제안/전송/수신 가중치, 쿼리 성공 여부, 대체 이동, 목적지, MoveTo 반환, 할당/최근접 거점, 재할당 |
| ownership.csv | 경기 시각과 CP별 소유자, 캐시된 팀별 CP 수, 실제 지급점수. 1초 간격과 소유 변경 순간에 기록 |

**진단 지표**는 거점 소유 시간 차(각 팀의 거점 수 × 유지 초 합산 차이), 경기 시간으로 나눈 평균 보유 거점 수 차, 승무패, 5명 쏠림, 역할별 이동 실패, EQS 실패·대체 이동 비율이다. MoveTo 요청 수락과 실제 도착은 분리한다. 분산 증가만으로 승리나 협동이 좋아졌다고 단정하지 않는다.

**분석**은 경기별 차이를 먼저 계산하고 한 block의 8개 차이를 평균한다. 각 역할 조합에서 6개 block을 복원 추출해 세 조합의 평균에 같은 가중치를 준다. 이를 10,000회 반복해 차이의 95% 백분위 구간을 구한다. 블록은 총 18개뿐이므로 각 블록의 원값, 역할별 결과, H 반복 변동도 공개한다. 프레임 수나 팀 스텝 수를 표본 수로 쓰지 않는다. 동일 프로세스에서 연속 실행한 블록 간 잔여 상관이 있을 수 있다.

| 결과 | 포트폴리오에 쓸 수 있는 해석 |
|---|---|
| D−M과 D−H가 모두 양수이고 불확실성 구간도 0보다 높음 | 지정된 맵·상대·체크포인트에서 두 고정 방식보다 점수 차가 개선됐다. 증가분과 구간을 제시한다. |
| D와 M이 비슷하고 둘 다 H보다 높음 | 학습으로 좋은 역할별 상수를 얻었을 가능성이 있다. 추론 없는 M의 비용과 성능을 후속 평가한다. 동등성은 별도 검정이 필요하다. |
| D가 M보다 높고 H보다 낮음 | 평균으로 대체하면 손실이 생기지만 기존 수동 기본값을 넘지 못했다. 역할별 실패를 분석한다. |
| 분산만 개선되거나 구간이 넓음 | 이동 패턴 변화까지만 보고한다. 승리 기여나 통계적 우위를 주장하지 않는다. |

## 6. 더 강한 검증이 필요한 경우

- **좋은 고정값과의 비교**. H·M 및 둘 사이의 보간값 3개를 별도 개발용 경기에서 평가해 하나를 고정한 뒤 새로운 평가 시드에서 D와 비교한다. 같은 예산으로 역할별 수동 재튜닝도 가능하다. 본실험을 튜닝 데이터로 쓰지 않는다.
- **출력 크기와 상황 대응 분리**. M이 상쇄로 거의 0이 되면 D의 역할별 출력 크기 분포를 보존한 시간 순서 교란군을 추가한다. 별도 경기에 기록한 같은 역할의 벡터를 현재 상태와 무관하게 재생한다. D−M만으로 특정 가중치가 인과적으로 기여했다고 주장하지 않는다.
- **일반화**. 다른 거점·엄폐 배치, 반대 진영, 다른 상대 티어, 독립 학습 시드로 확장한다. 체크포인트마다 M을 별도로 보정한다. 신규 맵에서도 고정값과 D를 재튜닝하지 않는다.
- **시연 자료**. 세 조건의 동일 시드 시작 장면, 가중치 7개와 선택 위치, 경기 점수 차의 블록별 그림, D가 실패한 대표 장면을 준비한다. 영상은 사전에 정한 중앙값 근처 사례를 사용하고 선정법을 밝힌다.
