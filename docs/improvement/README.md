# Dynamic EQS 실험 계획 · 역할별 고정값으로도 같은 성과를 낼 수 있는가

[실험 명세](design.json) · [경기 배정표](schedule.csv) · [r2 명세](design_r2.json) · [r2 배정표](schedule_r2.csv) · [포트폴리오 점검](portfolio-review.ko.md) · [Attention 비교 집계](eqs_metrics.csv)

2026.12.19 | [검토한 소스 04d7d89](https://github.com/yoosunghong/Dynamic-EQS/tree/04d7d8923b6736afa71441a8af3f79c123bb6392) | UE 5.6 · Schola 2.0.1 · Crosscourt_5v5(2026-12-20 변경, 원래 Training_Basic2)

코드와 에셋 이름을 점검하고 경기 배정표를 오프라인 검증했다. 아래 §1~§6은 실험 전에 쓴 계획이고, 구현과 실행 결과는 "구현 상태"와 "다음 세션 인수인계"에 있다(2026-12-20 기준 본실험까지 실행). JSON과 CSV는 평가기가 읽는 명세다.

## 구현 상태 (2026-12-21 갱신)

아래 계획 중 코드로 옮긴 부분이다. **평가 맵은 2026-12-20에 Crosscourt_5v5로 바꿨다(사용자 결정). 보정 24경기, 파일럿 96경기, 본실험 432경기를 마쳤다(552경기 모두 유효). 본실험 주 비교 D−M은 +65.9점, 95% 구간 [+19.5, +115.0]이다.** 구현은 `feature-fixed-vs-dynamic-eval` 브랜치에 있다.

| 항목 | 상태 |
|---|---|
| README 관측 차원 218 → 226 | 반영 |
| 중립화 후 점수 누수(§3) | 수정. 점수 지급 직전과 중립화 시점에 실제 소유자 재집계. 빌드 후 `--selftest`와 `cp_count_mismatch` 검사로 확인 필요 |
| 리셋 후 소유 수 재집계·거점 재할당(§3-4) | 수정. 훈련 리셋에도 적용되므로 수정 전후 데이터를 합치지 않는다 |
| 리셋 시드·옵션 전달, 슬롯→환경 ID 변환(§3-1, 2) | 반영. 오프라인 테스트 통과 |
| EvalMode·PairId·RolePhase·OpponentTier 파싱(§3-3) | 반영. `--selftest`의 리셋 대조 통과(8개 환경, 리셋 2회) |
| 종료 스냅샷, 점수 출처별 집계, 평가용 info(§3, §5) | 반영. Crosscourt `--selftest`에서 8경기가 `MatchEnded`로 끝나 평가기에 도달 |
| 리셋 시 방향·속도 초기화 | 수정. `ResetTeams()`가 위치만 옮겨 같은 시드에서 Red의 yaw가 달랐다. 스폰 영역의 회전으로 맞추고 이동을 멈춘다. 훈련 리셋에도 적용된다 |
| 엄격 평가 모드: 패딩·0 대체 금지, MatchEnded만 종료로 인정(§2, §3) | 반영. 오프라인 테스트 통과 |
| 평가기·평균 산출·분석(§2, §4, §5) | [experiments/project1_fixed_vs_dynamic](../../experiments/project1_fixed_vs_dynamic/README.md). 오프라인 테스트 36건 통과(r2 추가 뒤 47건) |
| 평가 맵 [Crosscourt · Foundry](../../tools/arena/README.md) | **실험 맵으로 채택(2026-12-20).** 120 × 80 m 대칭 코트 8개, 각 5거점·엄폐물 24개, 300초·600점. 메시 312개 해석, 내비메시 경로 80개 확인, `--selftest` 통과. 체크포인트가 학습한 맵이 아니다. 실시간 렌더링은 미검증 |
| Cover 컨텍스트 격리(§3-7) | 확인(Crosscourt). 8개 환경 각각 자기 코트의 엄폐물 24개만 받는다. 환경별 좌표 범위가 서로 겹치지 않는다 |
| 리셋 중 선행 행동 차단 검증(§3-5) | 확인(2026-12-21, 코드 대조와 `runs/r1/initial.jsonl`). `SetDifficultyTier`가 요청한 이동은 뒤따르는 리셋이 취소한다. 같은 `pair_id`의 초기 상태는 168개 묶음 모두 조건 간 일치했다. 스크립트 AI의 상태 머신·틱 위상·잔여 투사체는 리셋이 되돌리지 않는다. 엔진을 고치지 않고 한계로 기록한다([작업 순서 6번](#작업-순서)) |
| 난수 스트림 분리(§3-6) | 미착수. 이번 실험에 넣지 않기로 했다(사용자 결정, 2026-12-20). 한계로 기록한다 |
| 훈련 경로 회귀(작업 순서 3번) | 확인(Crosscourt). 옵션 없는 리셋에서 평가용 info 키가 붙지 않고, 한 에피소드가 `MatchEnded`로 끝난 뒤 다시 리셋된다. RLlib 학습 자체는 돌리지 않았다 |
| 7축 전달 테스트(§2) | 완료. 7개 축 모두 요청 파라미터로 전달되고 후보 점수를 바꾼다. 단 `CombatRange`와 `EnemyVisibility`는 적을 인지했을 때만 작동하고, `EnemyVisibility`는 그때도 거의 작동하지 않는다([작업 순서 6번](#작업-순서)) |
| 보정 24경기(§4) | 완료(2026-12-20, `runs/r1`). 24경기 모두 유효, 전부 600점 선취로 종료. M군 평균 벡터 산출 |
| 파일럿 96경기(§4) | 완료(2026-12-20, `runs/r1`). 96경기 모두 유효. **H 반복의 평균 절대 점수차 183.6점, 승패 일치 87.5%. D−M 쌍 차이 평균 +32.8점이 이 변동에 묻힌다** |
| 본실험 432경기(§4) | 완료(2026-12-20, `runs/r1`). 432경기 모두 유효. **D−M +65.9점 [+19.5, +115.0], D−H +438.9점 [+399.2, +481.2]**(블록 18개, 제외 0) |
| 블록별 차이 그래프 | 완료(`runs/r1/block_differences.svg`) |
| 외부 포트폴리오 교정 | **완료(2026-12-24).** [yoosunghong.github.io](https://github.com/yoosunghong/yoosunghong.github.io) 저장소에서 한·영 본문과 그림을 교정하고(커밋 `f1ba1f7`), 수작업 고정값 대비 성과를 앞에 두도록 요약을 고쳤으며(`bbc106e`), 이력서 PDF를 교체했다(`f547b9f`). 공개 사이트(yoosung.dev)에서 확인했다. 그 저장소의 `main`에 푸시하면 사이트가 배포되므로 사용자가 요청할 때만 한다. D − M을 적을 때는 r1과 r2를 같은 자리에 적는다 |
| §6 강한 고정군(r2) | **완료.** r2 완료(2026-12-21, 커밋 `31cb3cd5`). 528경기 모두 유효, 무효 block 없음. 개발 단계(240경기) 후보별 Blue 점수 차 평균: f000 −303.6, f025 −278.0, f050 −170.1, f075 −53.5, f100 +136.8 → 규칙대로 **f100(= M)** 선택. 평가 단계(288경기): D +110.1(98승 46패), 선택된 고정값 +86.9(90승 54패). **주 비교 D − 고정 = +23.3, 95% 구간 [−11.3, +55.7], 블록 18개.** 구간이 0을 포함하므로 사전 지정한 읽는 법에 따라 "이 실험은 동적 정책과 선택된 고정값을 구분하지 못한다"로 읽는다. 선택된 고정값이 M이어서 이 비교는 r1의 D − M(+65.9 [+19.5, +115.0])을 새 시드로 다시 한 것과 같고, r1의 구간 하한을 재현하지 못했다. 두 실험을 합친 추정은 사전 지정하지 않았으므로 내지 않는다. 후보가 H–M 직선 위 5점뿐이라 M보다 좋은 고정값은 찾지 못했다. 결과: [analysis.md](../../experiments/project1_fixed_vs_dynamic/runs/r2/analysis.md). [design_r2.json](design_r2.json), [schedule_r2.csv](schedule_r2.csv), `run_r2.py`·`select_fixed.py`·`analyze_r2.py`. 오프라인 테스트 47건 통과(기존 36 + r2 11). 엔진 코드는 r1과 같다. 내용은 [작업 순서 9번](#작업-순서) |
| §6 배포 비용 | 측정(2026-12-21, 오프라인). 정책 추론 1회 1.5~1.8 ms(역할별 268,111 파라미터, CPU 1스레드), 한 팀 5명 한 스텝에 약 8.2 ms. 고정값은 추론이 없다. [inference_cost.json](../../experiments/project1_fixed_vs_dynamic/diagnostics/inference_cost.json). 내용은 [작업 순서 10번](#작업-순서) |
| §6 시연 자료 | 일부 작성(2026-12-21). r2 블록별 그림, 사전 규칙으로 고른 중앙값 경기의 가중치 그림, D가 가장 크게 진 경기의 식별자. **영상, 시작 장면, 선택 위치 그림은 미작성** |
| §6 상태 무관 재생(출력 크기와 상황 대응 분리) | **미실행.** 추가 조건(M이 거의 0)이 성립하지 않는다. 새 실험이므로 범위 합의가 먼저다. 작업 순서 10번 |
| §6 일반화 | **미실행.** 다른 상대 티어·역할 배치는 리셋 옵션으로 가능하나 새 명세와 경기가 필요하다. 다른 맵·독립 학습 시드는 이 PC에서 할 수 없다. 작업 순서 10번 |
| 역할 캐릭터 교체 | 구현(2026-12-25). 세 역할의 모델·애니메이션·무기·팀 색을 바꿨다. 전투 수치는 그대로지만 총구 위치가 달라졌으므로 이후 경기를 r1·r2와 합치지 않는다. 빌드와 Crosscourt `--selftest` 통과. [tools/characters](../../tools/characters/README.md) |
| **공격·회복 능력이 스폰 직후 사라지는 버그** | **수정(2026-12-25).** 에디터 빌드에서 `ADEMatchManager::SpawnAgent`가 스폰 뒤에 부르던 `SetActorLabel`이 능력 두 개를 지워 아무도 쏘거나 회복하지 않았다. 이름표를 스폰 인자(`InitialActorLabel`)로 넘기도록 바꿨다. 게임 화면에서 사격·피격을 확인했고, Crosscourt `--selftest` 8경기가 통과하며 킬 193건이 기록됐다. **훈련·평가 경로에 모두 영향을 준다.** r1·r2 1,080경기의 킬 점수가 모두 0이므로 **두 실험은 교전 없는 거점 점령 경기였을 가능성이 크다**(당시 실행을 다시 돌려 확인하지는 않았다). 수정 뒤 경기는 교전이 있어 r1·r2와 합치지 않는다 |
| 관전 화면과 점령지 이펙트 | 구현(2026-12-26). NPC 선택 홀로그램, 프로필 목록과 3인칭 HUD, 두 경기장 비교 화면, 점령지 빛기둥·진행도 링을 넣었다. 점령·점수 규칙과 평가 계약은 바꾸지 않았고, 화면을 그리지 않는 실행에서는 HUD를 만들지 않는다. 빌드, Crosscourt `--selftest`, 오프라인 테스트 47개, 입력 테스트 `DE.Spectator.Input` 통과. 빛기둥이 그 안에 선 NPC를 가리던 문제를 고친 뒤 네 검사를 다시 통과했다. 이 화면을 녹화해 포트폴리오 페이지의 Skyreach 이미지·GIF를 교체했고, 유튜브용 영상을 만들었다(업로드 전). 실행, 조작, 녹화 방법은 [tools/spectator](../../tools/spectator/README.md) |
| 내려받는 비교 데모 | 구현(2026-12-26, 브랜치 `feature/portable-demo`). 에디터와 Python 없이 실행하는 Windows 패키지다. 정책을 ONNX로 게임 안에서 돌리고(PyTorch와 최대 차이 2.4e-07), 좌우 분할 비교, 8개 환경 동시 화면, EQS 후보 점수, 고정 가중치 직접 조절, r1·r2 결과 화면을 넣었다. 데모 동작은 `DEDemo` 타깃이나 `-DEDemo`에서만 켜지고 학습·평가 경로와 평가 계약은 그대로다. 비교 화면의 메모리 누수도 고쳤다. **데모 점수는 실험 수치가 아니며 r1·r2와 합치지 않는다. ** 포트폴리오에서 [`demos` 릴리스](https://github.com/yoosunghong/yoosunghong.github.io/releases/tag/demos)로 내려받게 한다. 에셋 라이선스 확인은 남아 있다. [tools/demo](../../tools/demo/README.md) |
| 데모 이동 안정화 | 구현(2026-12-30, 브랜치 `feature/movement-stabilization`). 1 m 왕복으로 끊기던 이동을 `DEDemo`에서만 고쳤다. 학습과 평가 경로에서는 꺼져 있고 EQS 에셋은 그대로다. 단위 테스트 `DE.Movement.Stable`과 Crosscourt `--selftest` 8경기, 오프라인 테스트 47개 통과. 측정값과 남은 문제는 [tools/demo](../../tools/demo/README.md#이동-안정화-2026-12-30) |
| 데모 전투 판단 | 구현(2026-12-30, 브랜치 `feature/movement-stabilization`). 시야 높이 통일, 동료가 본 적 공유, 쏠 수 있는 자리 선호, 상체 조준을 `DEDemo`에서만 켰다. 학습과 평가 경로에서는 꺼져 있다. 단위 테스트 `DE.Combat.Sense`, Crosscourt `--selftest` 8경기, 오프라인 테스트 47개 통과. 동적 Vanguard는 나아졌고 Red Vanguard와 동적 Strike는 그대로다. 측정값은 [tools/demo](../../tools/demo/README.md#전투-판단-2026-12-30) |
| 데모 효과음 | 구현(2026-12-30, 브랜치 `feature/demo-sound`). ElevenLabs로 만든 UI·경기 효과음 28개를 `DEDemo`에서만 낸다. 학습·평가와 함께 쓰는 전투 코드는 바꾸지 않았다. 단위 테스트 `DE.Demo.Sound`, Crosscourt `--selftest` 8경기, 오프라인 테스트 47개 통과. 패키지 exe 순회 완주(입력 35개 중 34개, 기존 간헐 실패 1개). [tools/demo](../../tools/demo/README.md#효과음-2026-12-30), 만드는 방법은 [tools/sfx](../../tools/sfx/README.md) |

## 다음 세션 인수인계

### 지금 상태 (2026-12-21)

작업 순서 1~7번이 끝났다. 552경기(보정 24, 파일럿 96, 본실험 432)를 `experiments/project1_fixed_vs_dynamic/runs/r1`에서 모두 유효하게 치렀고 분석까지 마쳤다. 이어서 두 번째 실험 r2(528경기, `runs/r2`)도 모두 유효하게 치르고 분석했다. 브랜치 `feature-fixed-vs-dynamic-eval`은 2026-12-21에 PR로 `main`에 병합했다. 다음 작업은 `main`에서 새 브랜치를 만들어 한다.

- **결과.** D−M +65.9점 [+19.5, +115.0], D−H +438.9점 [+399.2, +481.2]. 표는 [analysis.md](../../experiments/project1_fixed_vs_dynamic/runs/r1/analysis.md), 그래프는 [block_differences.svg](../../experiments/project1_fixed_vs_dynamic/runs/r1/block_differences.svg), 해석과 범위는 작업 순서 7번의 "본실험 결과"에 있다.
- **r2 결과.** 개발 단계에서 고른 고정값은 M(f100)이었다. 새 시드에서 D − 고정 = **+23.3점 [−11.3, +55.7]**로 구간이 0을 포함한다. 같은 비교(D − M)인데 r1의 구간 하한을 재현하지 못했다. **두 결과를 항상 함께 적고, "동적이 평균 고정값보다 낫다"고 단정하지 않는다.** 합친 추정은 사전 지정하지 않았으므로 내지 않는다. 표는 [r2 analysis.md](../../experiments/project1_fixed_vs_dynamic/runs/r2/analysis.md), 그림은 [block_differences.svg](../../experiments/project1_fixed_vs_dynamic/runs/r2/block_differences.svg).
- **`runs/r2`도 닫혔다.** 66개 배치를 모두 치렀고 `selected.json`이 확정됐다. 경기를 추가하거나 `analyze_r2.py`의 기준을 바꾸지 않는다.
- **`runs/r1`은 닫혔다.** 배정표의 69개 배치를 모두 치렀다. 경기를 더 추가하거나 다시 돌리지 않는다. 새 실험(§6 등)은 새 실행 폴더와 새 명세로 한다.
- **분석 기준은 동결했다.** `analyze.py`의 지표·제외 규칙·부트스트랩 설정을 바꾸지 않는다. 추가 분석(역할 배치별 구간 등)을 하면 "사후 분석"이라고 표시하고 주 결과와 섞지 않는다.
- **커밋되지 않은 원자료.** `runs/r1`과 `runs/r2`의 `decisions.csv`(각 약 550 MB), `initial.jsonl`, `ownership.csv`는 git에 없고 이 PC에만 있다. 지우지 않는다. 백업 여부는 사용자가 정한다.

### 다음 할 일

실험 작업은 모두 닫혔다. 외부 포트폴리오 교정도 끝났다. 남은 것은 아래의 선택 사항뿐이다. 1~2번은 새 실험이므로 사용자와 범위를 먼저 정한다(시작 전 합의 없이 경기를 돌리지 않는다).

1. **(선택) 고정 대 동적 결론을 더 확실히 하기.** r1은 구간이 0 위, r2는 0을 포함한다. 확인하려면 새 시드·새 실행 폴더(`runs/r3`)·사전 명세로 블록 수를 늘린 D 대 M 실험을 한다. r2의 블록 평균 표준편차로 필요한 블록 수를 먼저 계산해 명세에 적는다. r1·r2에 경기를 추가하지 않는다.
2. **(선택) §6의 미실행 항목.** 상태 무관 재생, 일반화(상대 티어 등), M 너머의 고정값 탐색(t > 1이나 H–M 직선 밖). 각각 작업 순서 10번에 지금 상태와 필요한 것을 적었다.
3. **(선택) 시연 영상.** 헤드리스(`-nullrhi`) 실행으로는 만들 수 없다. 렌더링을 켠 실행이 필요하고, 사례는 [examples.json](../../experiments/project1_fixed_vs_dynamic/runs/r2/examples.json)의 규칙으로 고른 쌍을 쓴다.

[AGENTS.md](../../AGENTS.md) §1은 2026-12-21에 교체했다(사용자 지시). 더 이상 "개선 작업 최우선"이 아니다.

### 다시 실행하거나 검증할 때

- 실행 방법(헤드리스 엔진 → 평가기)은 아래 "평가 맵 변경"의 "실행"과 [실험 README](../../experiments/project1_fixed_vs_dynamic/README.md)에 있다. 엔진은 띄운 프로세스 ID로만 종료하고, 다른 프로젝트의 UE·Unity 프로세스는 건드리지 않는다.
- 속도 기준: 8경기 한 배치에 약 4분, 432경기에 약 4시간 10분이었다. 그동안 CPU를 많이 쓰는 프로그램을 닫는다.
- 실행 폴더는 `Source`, `Plugins/DynamicEQS/Source`, `Content/Game`, `Config`, `DE_Training/training`, `run_eval.py`, `spec.py`의 git 객체 id에 묶인다. 이 경로를 고치면 `--out`을 새 폴더로 줘야 한다. `analyze.py`, `plot_blocks.py`, 문서는 묶이지 않는다.
- r2 재현: `analyze_r2.py --run runs/r2` → `plot_r2.py --run runs/r2`(가중치 그림은 git에 없는 `decisions.csv`가 있어야 그려진다). 추론 비용: `diagnostics/inference_cost.py`.
- 분석 재현: `analyze.py --run runs/r1` → `plot_blocks.py --run runs/r1`. 오프라인 테스트는 47건 통과 상태다(r1 36 + r2 11).
- 커밋 방식은 [AGENTS.md](../../AGENTS.md) §4를 따른다(2026-12-25에 대형 에셋을 지운 뒤로는 일반 `git commit`을 쓴다). `runs/`는 `.gitignore` 대상이라 결과 파일은 `git add -f`로 넣는다. 푸시는 `GIT_NO_LAZY_FETCH=1 git push`로 된다(원격이 `Dynamic-EQS`로 이름이 바뀌었다는 안내가 나오지만 주소는 그대로 둔다. 사용자 결정).

아래 "평가 맵 변경"도 먼저 읽는다.

### 평가 맵을 Crosscourt_5v5로 변경 (2026-12-20 결정)

사용자 결정으로 실험 맵을 Training_Basic2에서 [Crosscourt_5v5](../../tools/arena/README.md)로 바꿨다. Training_Basic2는 `Content/ModularSciFi`가 없어 이 PC에서 돌릴 수 없고, 그 복구 작업(아래 "이 PC에서 새로 시작"의 0번)은 하지 않는다.

- **명세 변경.** [design.json](design.json)의 `map`만 `/Game/Game/Maps/Training/Crosscourt_5v5`로 바꿨다. 군, 경기 수, 시드, 배정표, 분석 기준은 그대로다. 변경 시점에 보정·파일럿·본실험 경기는 한 건도 없었으므로 결과를 본 뒤의 변경이 아니다. manifest의 `design_sha256`은 이 변경 이후 값으로 기록된다.
- **결론의 범위.** 체크포인트는 Training_Basic2에서 학습했다. Crosscourt는 크기·엄폐물 배치·동선이 다르므로 이 실험은 "학습하지 않은 맵에서의 H·M·D 비교"다. 세 군이 같은 맵·같은 시드로 겨루므로 군 사이 비교는 성립하지만, 학습 환경에서의 성능이나 기존 학습 로그의 수치와는 비교하지 않는다. 문서와 산출물에 이 한정을 적는다. 재학습 여부는 파일럿 결과를 보고 사용자가 정한다.
- **규칙.** 맵의 `BP_MatchManager` 8개는 `MaxMatchDuration=300`, `WinScoreThreshold=600`이다. 제한시간을 따로 고칠 필요가 없다.
- **실행.** `DefaultEngine.ini`의 시작 맵은 Training_Basic2 그대로이므로 맵 경로를 명시해 띄운다.
  ```
  UnrealEditor-Cmd.exe E:/Github/dynamic-eqs/DE.uproject /Game/Game/Maps/Training/Crosscourt_5v5 -game -nullrhi -nosound -notexturestreaming -nopause -unattended -nosplash -abslog=<로그>
  ```
  로그에 `Running Server on`이 나온 뒤 `experiments/project1_fixed_vs_dynamic`에서 `..\..\.venv\Scripts\python.exe -u run_eval.py --selftest`를 실행한다. Git Bash에서는 `/Game/...`이 경로로 바뀌지 않게 `MSYS_NO_PATHCONV=1`을 붙인다.
- **`--selftest` 통과(2026-12-20).** 슬롯→환경 대응, 리셋 2회의 초기 상태 대조, 8경기 진행. 8경기 모두 `ScoreThreshold`로 끝났고 무효 종료는 0건이다. Red:Blue 점수는 477:601, 301:600, 602:547, 485:602, 601:412, 600:244, 590:601, 397:621, 경기 시간은 177~282초다. 낙하 감지는 걸리지 않았다. Training_Basic2에서 종료 신호가 평가기에 닿지 않았던 문제는 재현되지 않았다(바닥이 없어 전원 낙하한 탓으로 본다. 직접 확인한 것은 아니다).
- **통과시키려고 고친 평가기 문제 두 가지.** 맵과 무관하다.
  - 정책 추론을 torch 스레드 1개로 고정했다. 기본 스레드 풀에서는 다른 프로그램과 CPU를 나눠 쓸 때 스텝 사이가 5~27초씩 벌어져 Schola가 시간 초과(`Gym Connector Timed out`)로 연결을 끊었다. 300스텝 추론이 1스레드 34초, 기본 6스레드 80초 초과였다.
  - 출력을 파일로 돌리면 cp949로 인코딩되어 래퍼의 로그 한 줄(`—` 포함)에서 `UnicodeEncodeError`로 죽었다. `main()`에서 stdout·stderr를 UTF-8로 바꾼다.
- **gRPC 호출 제한시간(2026-12-20 추가).** 평가기는 리셋·스텝 호출마다 제한시간을 건다(`--rpc-timeout`, 기본 120초). 엔진이 그 안에 답하지 않으면 `EngineTimeout`으로 멈춘다. 래퍼의 `rpc_timeout` 옵션이며 기본값은 없음이라 훈련 경로는 그대로다. 실제 엔진에 0.001초로 걸어 gRPC의 `DEADLINE_EXCEEDED`가 `EngineTimeout`으로 바뀌는 것을 확인했고, 기본값으로 `--selftest`를 다시 돌려 통과했다.
- **같은 시드라도 경기 결과는 같지 않다.** 같은 설정의 `--selftest`를 두 번 돌렸을 때 초기 상태는 일치했지만 최종 점수는 달랐다(두 번째 실행 Red:Blue 600:310, 487:602, 600:448, 402:600, 392:601, 606:371, 463:602, 603:508). 시드는 초기 배치만 고정한다. 반복 변동의 크기는 파일럿의 H 반복으로 재고, 크면 6번의 난수 스트림 분리를 한다.
- **남은 위험.** CPU를 많이 쓰는 다른 프로그램이 돌면 Schola 시간 초과가 다시 날 수 있다. 본실험 중에는 닫아 둔다. 이 경우 평가기는 이제 무한 대기하지 않고 제한시간 뒤 멈춘다.
- **Cover 격리.** Crosscourt의 엄폐물은 `ScopedCover`·`CoverEnv_<번호>` 태그로 질의 소유자의 환경만 쓰도록 걸러진다(`DEEQSContext.cpp`). 실제 EQS 결과로 격리를 확인하는 일은 6번에 남아 있다.

### 이 PC에서 새로 시작 (2026-12-20 결정, Training_Basic2 기준 · 보류)

**평가 맵을 Crosscourt_5v5로 바꾸면서 이 절의 0번과 "그다음 순서"는 하지 않는다.** Training_Basic2를 다시 쓰기로 할 때를 위해 남긴다. "이 PC의 상태" 표와 UBT 주의 사항은 유효하다.

원래 학습하던 PC에는 더 이상 접근할 수 없다. 이 PC(`E:\Github\dynamic-eqs`)가 유일한 작업 환경이고, 여기 없는 것은 다시 구하거나 다시 만들어야 한다.

| 구분 | 이 PC의 상태 |
|---|---|
| 엔진·빌드 | UE 5.6(`E:\UE\UE_5.6`), `DEEditor Win64 Development` 빌드 성공. Schola gRPC lib 설치됨 |
| Python | `.venv`(3.10, ray 2.52.1). 체크포인트 `DE_Training/training_results/20260328_032546/best`의 세 역할 정책 로드 확인 |
| 평가기 | 오프라인 테스트 36건 통과. `--selftest`는 Crosscourt_5v5에서 통과 |
| 맵 파일 | `Training_Basic2.umap` 원본 그대로. 액터 배치(StaticMeshActor 674개의 위치·회전·스케일)와 저장된 내비메시(타일 11,520개)가 들어 있다 |
| **맵 지오메트리** | **없음.** `Content/ModularSciFi`의 메시가 없어 바닥·벽·장애물의 형상과 충돌이 없다 |
| 원래 학습 환경 | 복구 불가. 학습 로그와 체크포인트는 저장소에 있는 것만 남았다 |

**0. 지오메트리 확보. 다음 세션의 첫 작업이다.** 아래 순서로 시도하고, 앞의 방법이 되면 뒤는 하지 않는다.

- **0-a. 백업 확인(사용자).** 클라우드 드라이브, 외장 디스크, 다른 클론이나 압축본에 `Content/ModularSciFi` 폴더가 남아 있는지 본다. 있으면 `E:\Github\dynamic-eqs\Content\ModularSciFi`로 복사하면 끝이다. 원본과 완전히 같아지는 유일한 방법이다.
- **0-b. 에셋 팩 재다운로드(사용자, Epic 계정).** 폴더 이름으로 보아 Fab(구 마켓플레이스)의 모듈형 SF 환경 팩이다. Epic 계정 라이브러리에서 UE 5.6 프로젝트에 추가한다. **주의: 이것만으로는 부족할 가능성이 높다.** 맵이 참조하는 메시 4종 중 `SM_Barrel`(과 머티리얼 `MI_Containers`)은 팩 원본으로 보이지만, `SM_Modular_Merged`, `SM_Modular_Interior_WallPart_Merged`, `SM_Modular_Interior_WallPart_2_Merged`는 이름상 에디터의 Merge Actors로 직접 만든 결과물로 보인다(추정, 미확인). 그렇다면 팩을 받아도 바닥과 벽은 여전히 없다. 받은 뒤 아래 "확인 방법"으로 메시가 채워졌는지 센다.
- **0-c. 지오메트리 재구성.** a·b로 해결되지 않으면 맵에 남은 정보로 충돌 형상을 다시 만든다.
  - 근거 자료: 액터 674개의 변환값과 메시 종류, 그리고 저장된 내비메시. 내비메시는 원래 지오메트리에서 구운 것이므로 보행 가능 영역(바닥 범위, 벽·장애물이 차지한 자리)을 그대로 담고 있다. 메시의 치수는 남아 있지 않다.
  - 방법: 누락된 4개 경로(`/Game/ModularSciFi/StaticMeshes/...`)에 같은 이름의 대체 스태틱 메시를 만들어 넣는다. 맵 파일을 고치지 않고 참조가 다시 연결된다. 바닥은 평평하다(스폰 높이 Z=-60, 액터 Z=-205). 벽과 통의 크기는 내비메시의 빈 자리와 액터 간격(바닥 타일 간격은 X 약 2,470~4,690, Y 2,000)에서 역산한다.
  - 검증: 대체 메시로 내비메시를 다시 구워 저장된 내비메시와 보행 영역을 비교한다. 차이를 수치로 기록한다.
  - **한계: 재구성한 맵은 체크포인트가 학습한 환경과 같다고 보장할 수 없다.** 시야 차단(엄폐 판정)과 좁은 통로가 달라질 수 있다. 이 경로로 가면 실험 결론은 "재구성 맵에서의 H·M·D 비교"로 한정하고 문서와 manifest에 그렇게 적는다. 세 군이 같은 맵에서 겨루므로 군 간 비교 자체는 성립하지만, D가 학습 때의 성능을 낸다고 가정할 수 없다. 재구성 맵에서 재학습할지는 파일럿의 D 성능을 본 뒤 사용자가 정한다(작업규약상 재학습은 P0·P1 이후가 원칙).

**확인 방법.** 지오메트리를 넣은 뒤 경기를 돌리기 전에 맵의 메시가 채워졌는지 센다. 에디터 Python(`UnrealEditor-Cmd.exe DE.uproject -run=pythonscript -script=<파일> -unattended -nullrhi`)으로 맵을 열어 StaticMeshActor 중 `static_mesh`가 None인 수를 출력한다. 0이어야 한다. **이 스크립트에서 맵을 저장하지 않는다.**

**그다음 순서.**

1. 맵 백업 후 `BP_MatchManager` 인스턴스 8개의 `MaxMatchDuration`을 600 → 300으로 바꿔 저장한다(사용자 결정). `WinScoreThreshold`는 600 그대로다. 저장 전후로 메시 참조 수가 같은지 확인한다.
2. 헤드리스로 맵을 띄우고 `--selftest`를 돌린다(작업 순서 5번). 낙하 감지가 걸리지 않아야 하고, 8경기가 엔진의 종료 조건으로 끝나야 한다. 지난 실행에서 종료 신호가 평가기에 닿지 않았던 문제를 여기서 다시 본다.
3. 통과하면 작업 순서 3번(훈련 경로 회귀 확인), 6번, 7번으로 간다.

**이 PC에서 주의할 것.** 다른 Unreal 프로젝트(`E:\Github\pcsp`)의 빌드가 동시에 돌면 UBT 공용 로그가 잠겨 빌드가 `IOException`으로 실패한다. 빌드 명령에 `-Log=E:\Github\dynamic-eqs\Saved\Logs\ubt.txt`를 붙인다. 다른 프로젝트의 프로세스는 종료하지 않는다.

### 작업 순서

아래 1·5번의 Training_Basic2 관련 기록은 맵을 바꾸기 전의 것이다. 현재 평가 맵은 Crosscourt_5v5이고 실행 방법과 통과 기록은 위 "평가 맵을 Crosscourt_5v5로 변경"에 있다.

1. **체크아웃 복원 확인.** **정정(2026-12-20): 맵을 돌리려면 `Content/ModularSciFi`가 필요하다.** 이 작업 사본은 부분 클론이고 sparse-checkout으로 추적 파일 4,041개가 디스크에 없다. 모두 `Content` 아래 `.uasset`이며 Paragon 캐릭터·오디오·FX가 대부분이다. 이 파일들은 받을 필요가 없다(2026-12-25에 저장소에서 지웠다. 남는 에셋 1,991개를 검사해 참조가 0건임을 확인했다). 문제는 추적되지 않는 폴더다.
   - **`Content/ModularSciFi`가 없다.** `.gitignore`에 올라 있어 저장소에 들어 있지 않고, 이 PC의 어느 드라이브에도 없다. Training_Basic2의 StaticMeshActor 674개(바닥 `SM_Modular_Merged`, 벽 `SM_Modular_Interior_WallPart_*_Merged`, `SM_Barrel`)가 전부 이 팩의 메시를 쓴다. 팩이 없으면 맵은 오류 없이 로드되지만 바닥 충돌이 없어 에이전트가 낙하하고, 내비메시 투영이 실패해 EQS 질의가 100% 빈 결과로 끝난다. 원래 학습하던 PC에는 더 이상 접근할 수 없다. 확보 방법은 위 "이 PC에서 새로 시작"을 따른다.
   - 이전 기록의 "빠진 파일을 참조하지 않는다"는 틀렸다. 추적 파일 중 빠진 것만 대조했고, 저장소에 없는 폴더를 가리키는 참조는 검사하지 않았다. 추적 파일 4,041개에 대한 결론(디스크의 패키지 1,951개·`Config`·`Source`·DynamicEQS 플러그인이 참조하지 않음)은 그대로다. 로드 로그에는 `BP_CapturePoint`가 의존하는 `/Game/Game/Effects/Env/NS_CapturePointLaser`가 없다는 경고도 있다(시각 효과, 저장소에 없음).
   - **이 작업 사본에서 맵을 저장하지 않는다.** 메시가 없는 상태로 맵을 열어 저장하면 메시 참조 674개가 파일에서 지워진다. 실제로 제한시간을 바꾸려고 에디터 Python으로 저장했다가 참조가 모두 사라졌고, 백업으로 되돌렸다(커밋되지 않음).
   - 엔진 로드: `UnrealEditor-Cmd.exe DE.uproject /Game/Game/Maps/Training/Training_Basic2 -game -nullrhi -nosound -unattended`로 맵이 14.5초에 로드됐다. 게임 모드 `BP_TrainingGameMode_C`, 환경 8개(EnvID 0~7), 환경당 정책 에이전트 5명 등록, Schola 서버 `127.0.0.1:50051` 기동. 내비메시는 맵에 저장되어 있어 `-game`에서도 타일 11,520개가 로드된다. Git Bash에서 실행할 때는 `MSYS_NO_PATHCONV=1`을 붙여야 `/Game/...` 경로가 깨지지 않는다.
   - 체크아웃과 무관하게 원래 있던 경고: `DEGameMode` 생성자가 찾는 `BP_ThirdPersonCharacter`의 부모 클래스 `GameAI_ProjectCharacter`가 없음(맵은 `BP_TrainingGameMode_C`를 쓰므로 영향 없음), 저장소에 없는 `BP_FollowerAgent` 참조, 애님 블루프린트 `ABP_AssaultAgent`의 0 나누기.
   - **맵의 실제 규칙은 `MaxMatchDuration=600`, `WinScoreThreshold=600`이다.** 맵에 놓인 `BP_MatchManager` 8개가 인스턴스별로 덮어쓴 값이다(블루프린트 기본값은 300초, 500점). §5에 적힌 기본값과 다르다. 제한시간을 300초로 낮추기로 했으나 위 사유로 되돌린 상태다. `ModularSciFi`를 넣은 뒤 다시 바꾼다. 평가기는 런타임 값을 기록한다.
   - Python이 연결되지 않은 약 54초 동안 Red 스크립트 에이전트의 EQS 쿼리가 3,206회 결과 없이 대체 이동으로 넘어갔던 것은 바닥이 없어 낙하했기 때문이다.
   - 첫 실행 시 엔진의 PythonScriptPlugin이 `Intermediate/PipInstall`에 torch 2.5.1+cu124 등을 설치한다(4.8GB, 1회).
2. **C++ 빌드.** UE 5.6은 `E:\UE\UE_5.6`에 있다. Binaries와 Intermediate가 없으므로 첫 빌드는 전체 빌드다.
   ```
   E:\UE\UE_5.6\Engine\Build\BatchFiles\Build.bat DEEditor Win64 Development -Project="E:\Github\dynamic-eqs\DE.uproject" -WaitMutex
   ```
   **완료(2026-12-19).** `Result: Succeeded`, DE 모듈 전체 컴파일, 프로젝트 소스의 오류·경고 0건. 경고 63건은 모두 엔진 헤더의 C4996(폐기 예고)이며 MSVC 14.50을 쓴 탓이다(UE 5.6 권장은 14.38.33130). 로그는 `Saved/Logs/claude_build.log`.

   빌드 전에 필요한 준비: `Plugins/Schola-2.0.1/Source/ThirdParty/gRPC/Win64/lib`는 `.gitignore`의 `lib/`·`*.lib` 규칙 때문에 저장소에 없다. 새 체크아웃에서는 [Schola 공식 저장소](https://github.com/GPUOpen-LibrariesAndSDKs/Schola)의 `v2.0.1` 태그(커밋 `f7e9e575`)에서 같은 경로의 `.lib` 102개를 받아 넣는다. 이 저장소의 `Win64/include`는 그 태그와 일치함을 확인했다. 없으면 컴파일 전에 `RulesError`로 실패한다.

   평가 계약(info 키 이름, 옵션 키 이름)을 바꾸면 [run_eval.py](../../experiments/project1_fixed_vs_dynamic/run_eval.py)와 [fake_schola.py](../../experiments/project1_fixed_vs_dynamic/tests/fake_schola.py)도 함께 바꾼다.
3. **훈련 경로 회귀 확인.** 리셋 후 거점 재할당과 소유 수 재집계는 훈련 리셋에도 적용된다. 옵션 없이 기존 방식으로 몇 에피소드를 돌려 리셋·종료가 정상인지 확인한다. `EvalMode` 옵션이 없으면 info에 평가용 키가 붙지 않아야 한다.

   **확인(2026-12-20, Crosscourt_5v5).** 기본(비엄격) 래퍼로 옵션 없이 리셋하고 체크포인트 정책으로 진행했다. 리셋 직후와 977스텝 내내 info에 평가용 키(`EvalMode`, `PairId`, `Pos`, `EQSQueries` 등)가 없었고(키 18개), 에이전트 40명·관측 297차원이 유지됐다. 8개 환경이 모두 끝나 에피소드가 종료된 뒤 두 번째 리셋과 150스텝도 정상이었다. RLlib 학습 루프는 돌리지 않았다.
4. **Python 실행 환경.** **완료(2026-12-20).** 저장소 루트의 `.venv`(git 제외)에 Python 3.10 환경을 만들었다. 체크포인트는 Python 3.10·ray 2.52.1로 저장된 cloudpickle이라 3.11 이상에서는 열리지 않는다(`TypeError: code() argument 13 must be str, not int`). 이 환경에서 세 역할 모두 Self+Cross(각 268,111 파라미터)로 누락·잉여 키 없이 로드되고 오프라인 테스트 33건이 통과한다. 재현 명령:
   ```
   uv venv --python 3.10 .venv
   uv pip install --python .venv "ray[rllib]==2.52.1" torch numpy gymnasium scipy pytest ./Plugins/Schola-2.0.1/Resources/python
   ```
   설치된 버전은 ray 2.52.1, torch 2.14.1+cpu, numpy 2.2.6, gymnasium 1.1.1, schola 2.0.1이다. 평가 명령은 모두 `.venv\Scripts\python.exe`로 실행한다.
5. **엔진 계약 검증.** 8개 환경으로 맵을 띄우고 `python run_eval.py --selftest`를 실행한다. 같은 시드 설정을 두 번 보내 초기 상태를 대조하고, 한 배치를 끝까지 돌려 모든 경기가 엔진의 종료 조건으로 끝나는지 본다. 실패하면 모델 비교에 들어가지 않는다. 이어서 중립화 후 3초 이상 방치한 경기에서 `cp_count_mismatch`가 0건인지 확인한다.

   **통과(2026-12-20, Crosscourt_5v5).** 기록은 위 "평가 맵을 Crosscourt_5v5로 변경"에 있다. 아래는 Training_Basic2에서의 이전 시도다.

   Training_Basic2에서는 미통과(2026-12-20). `Content/ModularSciFi`가 없어 막혔다. 실행한 내용은 다음과 같다. 헤드리스 실행 명령은 1번 항목에 있다.
   - 통과: 접속, 슬롯→환경 ID 대응(0~7 일치), 리셋 2회의 초기 상태 검증(EvalMode, 시드, 역할 배치, 상대 등급, 로스터).
   - 발견해 고친 것: 같은 설정으로 두 번 리셋했을 때 Red 5명의 yaw가 최대 112° 달랐다. `ADEMatchManager::ResetTeams()`가 위치만 옮기고 회전·속도를 두었기 때문이다. 스폰 영역의 회전으로 맞추고 이동을 멈추게 했다. 다시 돌린 리셋 대조는 통과했다.
   - 실패: 경기 진행. 바닥이 없어 전원 낙하했고 EQS 질의 49,858회가 모두 실패했다. 8경기가 0:0 타임아웃으로 끝났는데(제한시간을 300초로 바꾼 맵으로 실행, 실시간 468초) 평가기는 종료 신호를 받지 못한 채 계속 스텝했고, 엔진이 응답을 멈춘 뒤 gRPC 호출에서 무한 대기했다. 이 실행의 점수와 종료 동작은 맵이 깨진 상태의 것이므로 근거로 쓰지 않는다.
   - 미해결: 경기 종료 뒤 `MatchEnded`가 평가기에 닿지 않은 원인. 바닥이 있는 맵에서 다시 확인한다. `ADETrainer::ComputeStatus()`는 에이전트가 죽어 있으면 경기 종료 여부를 보기 전에 `Running`을 돌려준다.
   - 평가기 보강: Blue 에이전트가 시작 높이보다 500uu 넘게 내려가면 `run_batch`가 즉시 `ProtocolError`로 멈춘다(바닥 없는 맵을 몇 스텝 안에 잡아낸다). gRPC 호출 제한시간은 이후 추가했다(위 "평가 맵 변경" 절).
6. **남은 신뢰성 작업(P0).** 통과 후 착수한다.
   - 7개 축 전달 테스트(§2): **완료(2026-12-20).** 엔진을 `-EQSAxisProbe`로 띄우면 환경 0의 에이전트 10명에 대해 경기 12·42·72·102·132초 시점에 축 하나만 −1 또는 +1로 두고(나머지 0) 질의를 돌려, 요청에 실린 파라미터와 전체 후보의 점수를 0 벡터 기준과 비교해 `Saved/EQSAxisProbe.csv`에 쓴다. 평소 실행에는 영향이 없다. `--selftest` 경기 중에 측정한 결과는 [eqs_axis_probe.csv](../../experiments/project1_fixed_vs_dynamic/diagnostics/eqs_axis_probe.csv)에 있고 `axis_probe_summary.py`로 요약한다(에이전트·시점 50건 기준).
     - 파라미터 이름과 값은 7개 축 모두 그대로 실렸다(배율 1.0).
     - `EnemyObjectiveProximity`, `AllyObjectiveProximity`, `CoverDensity`, `AllyProximity`, `AssignedBaseProximity`: 50건 모두 후보 점수가 바뀌었다.
     - `CombatRange`: 가장 가까운 적이 15 m 안이면 22건 중 20건, 15~30 m면 16건 중 9건, 30 m 밖이면 12건 중 0건에서 점수가 바뀌었다. 적 컨텍스트가 시야로 인지한 적만 담기 때문이다.
     - `EnemyVisibility`: −1은 50건 중 7건, +1은 50건 중 1건에서만 점수가 바뀌었다. 적을 인지한 상황에서도 대부분 후보의 점수가 같다. **이 축은 실질적으로 거의 작동하지 않는다.** 원인(Trace 테스트 설정)은 조사하지 않았다. 세 군 모두 같은 질의를 쓰므로 군 비교는 성립하지만, 이 축의 가중치 차이는 행동 차이로 이어지지 않는다고 봐야 한다.
     - 한계: 점수는 엔진이 정규화한 값이고, 축 값은 −1과 +1만 봤다. 환경 0 한 경기의 다섯 시점이다.
   - 리셋 중 선행 행동 차단 검증(§3-5): **확인(2026-12-21).** 엔진은 실행하지 않았고 코드와 `runs/r1/initial.jsonl`을 대조했다.
     - **이동은 남지 않는다.** `SetDifficultyTier`는 `ApplyWeightsToAgent` → `PerformTacticalAction`으로 EQS 조회와 `MoveTo`를 즉시 요청한다. Schola의 `HandleReset`은 한 호출 안에서 시드 → 옵션 → 리셋 순으로 실행하고 그 사이에 월드 틱이 없다. 뒤따르는 `ResetTeams`가 모든 에이전트에 `StopMovementImmediately`, 순간이동, `Controller->StopMovement`를 적용하므로 요청된 이동은 취소된다.
     - **기록 대조.** 같은 `pair_id`를 여러 조건으로 치른 168개 묶음(파일럿 24, 본실험 144) 모두에서 양 팀 10명의 역할·위치·방향·체력·할당 거점·티어가 조건 간 일치했다(위치 편차 0). 552개 리셋 모두 점수 0, 거점 중립, 체력 100%, Red 티어 3이다. 묶음 안의 조건들은 직전 경기가 서로 다르므로, 직전 경기가 초기 상태에 남지 않았다는 뜻이다.
     - **리셋이 되돌리지 않는 것(한계).** (가) 스크립트 AI의 상태 머신. `CurrentState`를 Patrol로 복원하지 않는다. 직전 경기를 Engage나 Retreat로 끝낸 Red는 첫 틱에 Approach, 다음 틱에 Patrol이 되므로 최대 두 틱(틱 간격 0.5~0.8초) 동안 가중치가 다를 수 있다. (나) 틱 위상. 틱 타이머를 리셋하지 않아 경기 시작 후 Red의 첫 판단 시점이 경기마다 다르다. 틱 간격 자체는 묶음 안에서 일치했다(에이전트별 값이 파일 전체에 3가지인데, `BeginPlay`에서 정해지므로 엔진을 단계마다 새로 띄운 결과로 본다). (다) 잔여 투사체. 리셋이 날아가던 투사체를 지우지 않고 수명 만료에 맡긴다. 리셋 직후 피격 여부는 기록에 없어 확인하지 못했다. (라) `SetDifficultyTier`의 EQS 조회가 실패하면 대체 이동이 전역 난수를 한 번 쓴다(§3-6과 같은 문제).
     - **판단.** (가)~(라)는 Red의 스텝 기록이 없어 크기를 재지 못했다. 어느 조건에나 걸리고 조건 순서를 블록마다 바꿨으므로 조건 간 편향이 아니라 반복 변동(파일럿의 H 반복 변동에 포함)으로 본다. `runs/r1`은 닫혔으므로 엔진을 고치지 않는다. 고친다면 `ResetTeams`에서 상태를 Patrol로 복원하고 투사체를 제거하는 수정이며 훈련 리셋에도 적용되므로, 새 실행 폴더로 하는 실험에서만 한다.
   - Cover 컨텍스트 격리(§3-7): **확인(2026-12-20).** 같은 `-EQSAxisProbe` 실행이 환경마다 에이전트가 받는 엄폐물 좌표 범위를 로그(`[CoverProbe]`)로 남긴다. 8개 환경 모두 24개씩이고 범위는 자기 코트 안(예: 환경 1은 X 14100~21900, 환경 4는 Y 10630~17370)이며 서로 겹치지 않는다.
   - 난수 스트림 분리(§3-6): 파일럿의 H 반복 변동이 크면 수행한다. 작으면 한계로 기록하고 넘어간다.
7. **실험 실행(P1).** 보정 24경기 → `make_mean.py` → 파일럿 96경기 → 분석 기준 동결 → 본실험 432경기 → `analyze.py`. 명령은 [실험 README](../../experiments/project1_fixed_vs_dynamic/README.md)에 있다. 파일럿에서 H 반복 변동을 보고 본실험 진행 여부를 정한다.

   **보정 완료(2026-12-20).** 실행 폴더는 `experiments/project1_fixed_vs_dynamic/runs/r1`이고 [manifest.json](../../experiments/project1_fixed_vs_dynamic/runs/r1/manifest.json), [episodes.csv](../../experiments/project1_fixed_vs_dynamic/runs/r1/episodes.csv), [mean.json](../../experiments/project1_fixed_vs_dynamic/runs/r1/mean.json)을 커밋했다. 스텝 로그(`decisions.csv` 등)는 이 PC에만 있다.
   - D군 24경기(배치 1~3, 역할 배치 0·1·2) 모두 유효, 무효 0건, 전부 `ScoreThreshold` 종료. 실행 시간 855초.
   - Blue 점수 차 평균은 배치별 +11.6, +239.5, +248.5이고 전체 +166.5(최소 −185, 최대 +455), Blue 승 18/24다. 보정은 M군 벡터를 만들기 위한 단계이며 군 비교 근거가 아니다.
   - M군 벡터(요청 수 가중 평균, 축 순서는 design.json): strike `[0.361, 0.109, −0.120, 0.083, 0.029, 0.021, 0.050]`, vanguard `[0.400, −0.149, −0.048, −0.033, −0.112, 0.095, 0.045]`, support `[0.221, 0.037, 0.073, −0.131, −0.038, 0.034, 0.034]`. 역할별 24에피소드, 요청 약 2.7만~2.8만 건.
   **파일럿 결과와 결정 사항(2026-12-20).** 배치 4~15, 96경기 모두 유효(600점 선취 93, 제한시간 3), 실행 시간 3,277초. 요약은 [analysis.json](../../experiments/project1_fixed_vs_dynamic/runs/r1/analysis.json)의 `pilot`에 있다.

   | 군 | 경기 | Blue 점수 차 평균 ± 표준편차 | Blue 승 | EQS 대체 이동 비율 |
   |---|---:|---:|---:|---:|
   | H | 24 | −232.2 ± 185.8 | 3 | 0.27% |
   | H 반복 | 24 | −327.3 ± 108.4 | 0 | 0.23% |
   | M | 24 | +58.8 ± 266.5 | 16 | 0.02% |
   | D | 24 | +91.5 ± 209.7 | 16 | 0.06% |

   - **H 반복 변동.** 같은 초기 조건·같은 벡터로 두 번 돌린 24쌍에서 평균 절대 점수차 183.6점(최대 527), 승패 일치 21/24(87.5%)다. 24쌍 모두 초기 상태는 일치했고, EQS 목표 지점은 3~4번째 스텝(약 1초)부터 달라졌다. 시드는 초기 배치만 고정하고 그 뒤 진행은 재현되지 않는다.
   - **군 차이(쌍 기준, 24쌍).** D−M +32.8점(쌍 차이의 표준편차 332.0), D−H +323.7점(299.4), M−H +291.0점(271.5). 역할 배치별 배치 평균은 M이 +9.1, +325.5, −158.4이고 D가 −10.8, +154.4, +130.9로 배치마다 크게 다르다.
   - **읽는 법.** D−M의 예상 차이(+33)는 H 반복 변동(184)과 쌍 차이의 산포(332)에 묻힌다. §4의 기준("D와 M의 예상 차이가 H 반복 변동에 묻히면 독립 블록을 늘리거나 난수와 타이머 통제를 보강한다")에 해당한다. 본실험 144쌍을 그대로 돌리면 D−M은 구간이 0을 포함할 가능성이 높다(쌍을 독립으로 봐도 표준오차 약 28점, 블록 간 변동을 넣으면 더 크다). 반면 고정값 H와의 차이(약 +300)는 변동보다 크다.
   - **H 반복이 첫 H보다 낮다**(평균 −95점, 배치 쌍별 −57, −237, +9). 반복은 항상 바로 다음 배치였다. 순서 효과인지 우연인지는 3쌍으로 가릴 수 없다. 본실험은 블록마다 군 순서를 바꾸므로 순서 효과는 상쇄되도록 설계되어 있다.
   - **전달 확인.** 파일럿 결정 33만여 건에서 보낸 벡터와 엔진이 받은 벡터가 다른 경우는 0건이다.
   - **결정이 필요한 것(본실험 전).** (가) 명세대로 432경기를 그대로 실행하고 D−M은 "차이를 가려내지 못함"이 될 수 있음을 받아들인다. (나) 난수·타이머 통제를 보강해(작업 순서 6번의 난수 스트림 분리) 반복 변동을 줄인 뒤 파일럿을 다시 한다. 엔진 코드가 바뀌므로 새 실행 폴더가 필요하고 보정도 다시 한다. (다) 독립 블록 수를 늘린다. 배정표를 새로 만들어야 하고 본실험 전에 확정해야 한다. 분석 기준은 어느 쪽이든 본실험 전에 동결한다.
   - **사용자 결정(2026-12-20): (가) 명세대로 실행.** 배정표와 design.json을 바꾸지 않고 본실험 432경기를 `runs/r1`에서 이어서 돌린다. D−M이 "차이를 가려내지 못함"으로 끝날 수 있음을 받아들인다. 난수 스트림 분리는 이 실험에 넣지 않는다.
   - **분석 기준 동결(본실험 전).** 본실험 결과는 이 커밋의 `analyze.py`(git 객체 `ed128263`), `design.json`(`2149fc40`), `schedule.csv`(`f51766da`)로만 분석한다. 주 지표는 `pair_id`로 짝지은 D−M Blue 점수 차, 블록 층화 부트스트랩 10,000회(시드 20261219)다. 본실험을 본 뒤 지표·제외 규칙·부트스트랩 설정을 바꾸지 않는다. 출력 인코딩 같은 표시 수정으로 `analyze.py`가 바뀌면 그 사실과 수치가 같음을 기록한다.
   **본실험 결과(2026-12-20).** 배치 16~69, 432경기 모두 유효(600점 선취 418, 제한시간 14), 무효 0, 재실행한 블록 없음, 실행 시간 15,028초, 커밋 `89c239af`(작업 사본 변경 없음)에서 실행. 동결한 `analyze.py`를 그대로 썼다. 표는 [analysis.md](../../experiments/project1_fixed_vs_dynamic/runs/r1/analysis.md), 수치는 [analysis.json](../../experiments/project1_fixed_vs_dynamic/runs/r1/analysis.json)의 `test`에 있다. 블록별 차이 그래프는 [block_differences.svg](../../experiments/project1_fixed_vs_dynamic/runs/r1/block_differences.svg)이고 `plot_blocks.py --run runs/r1`로 다시 만든다(analysis.json의 값만 그린다).

   | 군 | 경기 | Blue 점수 차 평균 ± 표준편차 | 승/패/무 | 점령 유지 점수 차 |
   |---|---:|---:|---:|---:|
   | H | 144 | −292.7 ± 182.4 | 9 / 135 / 0 | −231.9 |
   | M | 144 | +80.2 ± 248.2 | 96 / 48 / 0 | +68.9 |
   | D | 144 | +146.2 ± 243.6 | 101 / 43 / 0 | +128.5 |

   | 비교 | 추정값 | 95% 구간 | 사용 블록 | 제외 블록 |
   |---|---:|---:|---:|---:|
   | D−M (주) | +65.9 | [+19.5, +115.0] | 18 | 0 |
   | D−H (부) | +438.9 | [+399.2, +481.2] | 18 | 0 |

   - **읽는 법.** D−M 구간이 0을 포함하지 않는다. 파일럿을 보고 적은 예상("구간이 0을 포함할 가능성이 높다")은 틀렸다. 다만 크기는 600점 경기에서 약 66점이고 승수는 D 101승, M 96승으로 비슷하다. 블록 18개 중 5개(B7, B8, B10, B12, B13)는 M이 앞섰다. 역할 배치별 블록 평균은 배치 0이 +18.0, 배치 1이 +84.5, 배치 2가 +95.3으로, 배치 0에서는 차이가 거의 없다(배치별 구간은 사전 지정한 분석이 아니므로 계산하지 않았다).
   - **결론의 범위.** 학습하지 않은 맵(Crosscourt_5v5)에서, 스크립트 Red를 상대로, 체크포인트 하나로 얻은 결과다. M은 같은 정책의 평균 벡터다. "잘 튜닝한 고정값보다 낫다"는 주장은 §6의 강한 고정군 비교 전에는 할 수 없다. EnemyVisibility 축은 거의 작동하지 않는 상태 그대로였다.
   - **전달 확인.** 본실험 결정 1,536,340건에서 보낸 벡터와 엔진이 받은 벡터가 다른 경우는 0건이다. EQS 대체 경로 비율은 H 0.23%, M 0.02%, D 0.05%다.
   - manifest 규칙 변경(보정 뒤, 파일럿 전): 예전에는 실행 폴더가 시작 커밋 id에 묶여 있어 결과를 커밋하면 같은 폴더로 다음 단계를 이어갈 수 없었다. 이제 경기에 영향을 주는 경로(`Source`, `Plugins/DynamicEQS/Source`, `Content/Game`, `Config`, `DE_Training/training`, `run_eval.py`, `spec.py`)의 git 객체 id를 고정하고, 커밋 id는 세션마다 기록한다. 보정은 커밋 `7beaca22`에서 예전 규칙으로 실행했고, 그 뒤 위 경로에서 바뀐 것은 이 manifest 기록 방식(`run_eval.py`)뿐이다.
   - 처음 실행은 새 출력 폴더에 manifest를 쓰지 못해 경기 전에 실패했다(평가기 버그, 수정). 그 실행에서 치른 경기는 없다.
8. **기존 근거 정리와 산출물(P0·P1).** 아래 표에 맞춰 외부 한·영 포트폴리오의 관측표·학습 조건·결론을 교정한다. 외부 사이트 소스는 이 저장소 밖에 있다. 저장소 README의 관측표는 이미 고쳤다. 실험이 끝나면 manifest, §5 표, 블록별 차이 그래프, 무효 경기 목록을 실험 폴더에 연결한다.
9. **범위 확장(P2): 강한 고정군 실험 r2.** 범위는 §6의 "좋은 고정값과의 비교" 하나다(사용자 결정, 2026-12-21). 상태 무관 재생, 배포 비용, 일반화, 시연 자료는 하지 않는다. **실행 완료.** r2 완료(2026-12-21, 커밋 `31cb3cd5`). 528경기 모두 유효, 무효 block 없음. 개발 단계(240경기) 후보별 Blue 점수 차 평균: f000 −303.6, f025 −278.0, f050 −170.1, f075 −53.5, f100 +136.8 → 규칙대로 **f100(= M)** 선택. 평가 단계(288경기): D +110.1(98승 46패), 선택된 고정값 +86.9(90승 54패). **주 비교 D − 고정 = +23.3, 95% 구간 [−11.3, +55.7], 블록 18개.** 구간이 0을 포함하므로 사전 지정한 읽는 법에 따라 "이 실험은 동적 정책과 선택된 고정값을 구분하지 못한다"로 읽는다. 선택된 고정값이 M이어서 이 비교는 r1의 D − M(+65.9 [+19.5, +115.0])을 새 시드로 다시 한 것과 같고, r1의 구간 하한을 재현하지 못했다. 두 실험을 합친 추정은 사전 지정하지 않았으므로 내지 않는다. 후보가 H–M 직선 위 5점뿐이라 M보다 좋은 고정값은 찾지 못했다. 결과: [analysis.md](../../experiments/project1_fixed_vs_dynamic/runs/r2/analysis.md). 아래는 첫 경기 전에 확정한 명세다. r1의 `design.json`, `schedule.csv`, `analyze.py`, `runs/r1`은 건드리지 않는다.
   - **후보.** 역할별로 `(1 − t) × H + t × M`, t = 0, 0.25, 0.5, 0.75, 1의 다섯 개(`f000`~`f100`). `f000`은 H, `f100`은 r1의 M([mean.json](../../experiments/project1_fixed_vs_dynamic/runs/r1/mean.json), 해시를 명세에 고정)이다. M을 다시 보정하지 않는다.
   - **개발 단계 240경기.** 5후보 × 3역할 배치 × 2블록 × 8환경. 한 블록 안에서 같은 8개 초기 조건을 다섯 후보가 차례로 치른다. 한 역할 배치의 두 블록은 후보 순서가 서로 반대라 후보마다 평균 순번이 같다. D는 이 단계에 없다.
   - **선택 규칙.** 후보별 48경기의 Blue 점수 차 평균이 가장 높은 후보를 고정한다. 240경기가 모두 유효해야 하고, 동률이면 t가 큰 쪽이다. r1 경기와 r2 평가 경기는 선택에 쓰지 않는다. `select_fixed.py`가 `selected.json`을 쓰고, 평가 경기가 한 판이라도 기록되면 다시 쓸 수 없다.
   - **평가 단계 288경기.** D와 `tuned`(선택한 후보) × 18블록(역할 배치당 6) × 8환경. 역할 배치마다 D 먼저 3블록, `tuned` 먼저 3블록이다. 시드는 2,000,000대로 r1의 어느 경기와도 겹치지 않고, 개발 단계와도 겹치지 않는다.
   - **분석(동결).** 주 지표는 `pair_id`로 짝지은 D − `tuned` Blue 점수 차다. r1과 같은 절차를 그대로 쓴다: 블록 평균, 역할 배치 층화 부트스트랩 10,000회, 시드 20261219, 95% 백분위 구간. 제외 규칙도 r1과 같다. 평가 단계를 본 뒤 바꾸지 않는다.
   - **읽는 법(사전 지정).** 구간이 0보다 위면 "이 맵·상대·체크포인트에서 D가 다섯 고정 후보 중 가장 좋은 것보다 점수가 높았다". 0을 포함하면 "가려내지 못했다". 0보다 아래면 "고정값이 더 높았다". 어느 경우든 후보는 H와 M을 잇는 선 위의 다섯 점뿐이므로 "모든 고정값"에 대한 결론이 아니다. 후보를 48경기씩으로 고르므로 선택 자체가 잡음에 흔들릴 수 있다(r1의 군별 표준편차 약 245점이면 후보 평균의 표준오차가 약 35점이다).
   - **엔진.** r1과 같은 코드다. 전투 난수는 여전히 전역 스트림이고 스크립트 AI의 상태 머신·틱 위상·잔여 투사체는 리셋되지 않는다. r1과 같은 한계다.
   - **코드 변경.** `spec.choose`와 `run_eval.run_batch`에 추가 고정군을 넘기는 선택 인자(`fixed`)를, `spec.load_schedule`에 검증 함수 인자를 넣었다. 기본값은 r1 동작 그대로다. 두 파일의 git 객체 id가 바뀌므로 `runs/r1`에 이어서 실행할 수 없다(이미 닫혔다). 훈련 경로는 건드리지 않았다.
   - **실행 순서.** 코드 커밋(manifest가 HEAD의 객체 id를 기록한다) → 엔진 실행 → `run_eval.py --selftest` → `run_r2.py --stage dev --out runs/r2` → `select_fixed.py --run runs/r2` → `run_r2.py --stage test --out runs/r2` → `analyze_r2.py --run runs/r2`. r1 속도 기준으로 개발 약 2시간, 평가 약 2시간 25분이다(예상치).

10. **§6의 나머지 항목(P2).** 2026-12-21에 새 경기 없이 할 수 있는 것만 했다. 새 실험이 필요한 항목은 **미실행**이다.
   - **배포 비용. 측정 완료(오프라인).** 고정값은 역할별 상수라 결정당 추론이 없다. 동적 방식은 에이전트마다 스텝당 순전파 1회다. `diagnostics/inference_cost.py`로 평가기와 같은 방식(관측 1개, torch 1스레드, CPU)으로 쟀다: strike 1.48 ms, vanguard 1.65 ms, support 1.81 ms(2,000회 × 5회 반복의 중앙값). 한 팀 5명에 약 8.2 ms, 8개 환경 40명에 약 66 ms다. 모델은 역할별 268,111 파라미터다. 입력은 난수 226차원이고(평가기는 관측을 기록하지 않는다), 측정 중 이 PC에서 다른 프로그램(Unity)이 돌고 있었으므로 값은 상한에 가깝다. GPU, 엔진 안 추론(ONNX 등), 메모리는 재지 않았다.
   - **시연 자료. 일부 작성.** `plot_r2.py --run runs/r2`가 만든다. ① [block_differences.svg](../../experiments/project1_fixed_vs_dynamic/runs/r2/block_differences.svg): r2 블록 18개의 D − 고정. ② [example_weights.svg](../../experiments/project1_fixed_vs_dynamic/runs/r2/example_weights.svg): 중앙값 쌍 `R2B09E4`(D −61, 고정 −85, 차 +24)의 D 경기에서 역할별 한 명이 보낸 7개 가중치와 고정 벡터. ③ [examples.json](../../experiments/project1_fixed_vs_dynamic/runs/r2/examples.json): 선정 규칙과 고른 쌍. 규칙은 "144쌍의 D − 고정 차이 중 중앙값에 가장 가까운 쌍, 동률이면 pair_id가 작은 쪽"이고, D가 가장 크게 진 쌍은 `R2B11E5`(D −309, 고정 +372, 차 −681)다. **영상, 동일 시드 시작 장면, 선택 위치 그림은 만들지 않았다.** 영상은 헤드리스 실행으로 만들 수 없다.
   - **상태 무관 재생(출력 크기와 상황 대응 분리). 미실행.** §6이 정한 추가 조건은 "M이 상쇄로 거의 0이 될 때"인데 성립하지 않는다(역할별 M의 최대 절댓값이 0.36, 0.40, 0.22). 또 r2에서 D − M 자체가 구분되지 않았으므로, 그 사이에 놓일 재생군을 블록 18개로 구분하기는 어렵다. 하려면 새 명세·새 실행 폴더·기록 벡터의 출처(별도 경기)를 먼저 정한다.
   - **일반화. 미실행.** 이 PC에서 가능한 것: 다른 상대 티어(`OpponentTier` 리셋 옵션), 역할 배치(이미 3종을 층으로 썼다). 불가능한 것: 독립 학습 시드(재학습 환경 없음, 체크포인트 하나), 다른 맵(실험 맵을 새로 만들면 조건이 바뀌고 Training_Basic2는 바닥이 없다). 티어를 바꾸면 M을 그 조건에서 다시 보정할지부터 명세에 정해야 한다.
   - **M 너머의 고정값. 미실행.** r2 후보는 H–M 직선 위 t ∈ [0, 1]뿐이었고 끝점 M이 뽑혔다. t > 1이나 다른 방향의 후보는 시험하지 않았다. "잘 튜닝한 고정값보다 동적이 낫다/같다"는 어느 쪽도 주장할 수 없다.

### 알려진 위험

- **미검증 가정.** 평가기는 엔진이 내보내는 info 키와 형식을 [fake_schola.py](../../experiments/project1_fixed_vs_dynamic/tests/fake_schola.py)가 흉내 낸 대로 가정한다. 실제 엔진 출력과 다르면 `--selftest`에서 드러난다. 그때는 엔진과 가짜 프로토콜 중 틀린 쪽을 고치고 오프라인 테스트를 다시 돌린다.
- **리셋 시드·옵션의 슬롯 순서.** Schola가 `seeds[slot]`을 커넥터 순서로 적용한다는 전제로 변환했다. `--selftest`의 `SeedEffective` 대조로 확인된다.
- **수정 전후 데이터.** 점수 누수와 리셋 재할당 수정은 훈련에도 영향을 준다. 이 커밋 이전의 학습 곡선·평가 수치와 이후 수치를 한 표에 합치지 않는다.
- **맵 에셋 누락.** `Content/ModularSciFi`는 저장소에 없다. 없는 채로 실행하면 오류 없이 무의미한 경기가 나오고, 없는 채로 맵을 저장하면 맵이 망가진다. 새 작업 사본에서는 이 폴더부터 확인한다.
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
