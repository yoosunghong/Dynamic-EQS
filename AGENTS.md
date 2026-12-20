# 에이전트 작업규약

이 저장소에서 일하는 모든 코딩 에이전트(Claude Code, Codex 등)에 적용한다. 하위 폴더의 `CLAUDE.md`보다 이 문서가 우선한다.

## 1. 지금 최우선 작업

**[docs/improvement/README.md](docs/improvement/README.md)의 개선 작업을 다른 모든 작업보다 먼저 수행한다.** 고정 EQS 가중치와 동적 가중치를 비교하는 실험을 신뢰할 수 있게 만들고 실행하는 일이다.

- 세션을 시작하면 그 문서의 "구현 상태" 표와 "다음 세션 인수인계 → 작업 순서"를 먼저 읽는다. 완료되지 않은 가장 앞 단계가 지금 할 일이다.
- 현재 위치(2026-12-21): 본실험 432경기와 분석이 끝났다. 산출물 연결과 리셋 선행 행동 검증도 끝났다. 남은 것은 외부 포트폴리오 교정과 §6이다. 외부 포트폴리오는 나중에 한 번에 고치기로 했으므로(사용자 결정), 그때까지 반영할 내용을 [docs/improvement/portfolio-pending.ko.md](docs/improvement/portfolio-pending.ko.md)에 모은다. `runs/r1`에 경기를 추가하거나 동결한 분석 기준을 바꾸지 않는다.
- 원래 학습하던 PC는 더 이상 쓸 수 없다. 이 PC에서 새로 시작했고, 평가 맵은 Crosscourt_5v5다(2026-12-20 사용자 결정). 그 문서의 "평가 맵을 Crosscourt_5v5로 변경"을 먼저 읽는다.
- 사용자가 다른 작업을 요청하면, 개선 작업이 끝나지 않았다는 점과 현재 단계를 한 줄로 알린 뒤 사용자의 지시를 따른다. 사용자의 명시적 지시가 이 규칙보다 우선한다.
- 사용자가 작업을 특정하지 않고 "계속", "다음 작업"이라고 하면 개선 작업의 다음 단계를 진행한다.
- 새 기능, 리팩터링, 재학습, 아키텍처 변경은 개선 작업의 P0·P1 단계가 끝날 때까지 시작하지 않는다. 개선 작업을 막는 버그 수정은 예외다.
- 작업 순서를 건너뛰지 않는다. 빌드와 `--selftest`가 통과하기 전에는 보정·파일럿·본실험을 실행하지 않는다.

이 절은 개선 작업의 P0·P1이 모두 끝나면 사용자 확인을 받아 삭제하거나 다음 우선순위로 교체한다.

## 2. 개선 작업을 할 때 지킬 것

- **결과를 만들어 내지 않는다.** 실행하지 않은 경기의 수치, 통과하지 않은 테스트, 컴파일하지 않은 코드를 완료로 적지 않는다. 문서에는 "미빌드", "미실행"을 그대로 남긴다.
- **단계를 끝낼 때마다 문서를 갱신한다.** [docs/improvement/README.md](docs/improvement/README.md)의 상태 표와 작업 순서, 필요하면 [실험 README](experiments/project1_fixed_vs_dynamic/README.md)를 같은 커밋에서 고친다.
- **훈련 기본 동작을 보존한다.** 평가 전용 동작은 `EvalMode` 옵션과 `strict_eval` 뒤에 둔다. 훈련 경로에 영향을 주는 수정은 문서에 명시하고, 수정 전후 데이터를 한 표에 합치지 않는다.
- **평가 계약을 한쪽만 바꾸지 않는다.** 엔진 info 키나 리셋 옵션 키를 바꾸면 [run_eval.py](experiments/project1_fixed_vs_dynamic/run_eval.py), [fake_schola.py](experiments/project1_fixed_vs_dynamic/tests/fake_schola.py), 테스트를 함께 바꾼다.
- **명세를 실험 도중 바꾸지 않는다.** [design.json](docs/improvement/design.json)과 [schedule.csv](docs/improvement/schedule.csv)는 고정이다. 본실험을 본 뒤 분석 기준을 바꾸거나 유리한 경기만 추가하지 않는다. 낮은 점수, EQS 실패, 무승부는 경기 제외 사유가 아니다.
- **무효 경기는 지우지 않는다.** 사유와 원자료를 보존하고 해당 block 전체를 같은 설정으로 다시 돌린다.

## 3. 환경

- 엔진: UE 5.6, `E:\UE\UE_5.6`. 다른 버전(5.8, 5.9)으로 프로젝트를 열거나 변환하지 않는다.
- 빌드: `E:\UE\UE_5.6\Engine\Build\BatchFiles\Build.bat DEEditor Win64 Development -Project="E:\Github\dynamic-eqs\DE.uproject" -WaitMutex`
- 이 작업 사본은 부분 클론이며 sparse-checkout으로 대형 에셋 일부가 빠져 있다. git 명령이 원격에서 파일을 내려받느라 오래 걸릴 수 있다. 빠진 파일은 평가 맵이 참조하지 않으므로 전체 체크아웃을 받을 필요는 없다. 다만 Paragon 계열 에셋을 건드리는 작업은 이 사본에서 하지 않는다.
- 평가 맵은 `/Game/Game/Maps/Training/Crosscourt_5v5`다. 저장소 안의 메시만 쓴다. 시작 맵 설정은 Training_Basic2이므로 실행할 때 맵 경로를 명시한다. 맵을 다시 생성하거나 저장하면(`tools/arena/crosscourt.py -GenerateCrosscourt`) 실험 조건이 바뀌므로 실험 도중에는 하지 않는다.
- Training_Basic2는 `Content/ModularSciFi`(`.gitignore` 대상, 이 PC에 없음)가 없어 바닥이 없다. 이 맵으로 경기를 돌리지 않고, **에디터나 스크립트로 저장하지 않는다**(메시 참조가 파일에서 지워진다).
- 평가를 돌리는 동안 CPU를 많이 쓰는 다른 프로그램을 닫는다. 평가기가 늦으면 Schola가 시간 초과로 연결을 끊는다.
- 오프라인 테스트: `.venv\Scripts\python.exe -m pytest experiments/project1_fixed_vs_dynamic/tests -q`. Unreal 없이 돌며 Python 쪽만 검증한다. Python 코드를 고치면 반드시 실행한다.
- Python: 평가와 테스트는 저장소 루트의 `.venv`(Python 3.10, ray 2.52.1, schola 2.0.1)로 실행한다. 체크포인트는 Python 3.11 이상에서 열리지 않으므로 시스템 Python 3.12를 쓰지 않는다. 만드는 방법은 개선 문서의 작업 순서 4번에 있다.

## 4. Git

- `main`에 직접 커밋하지 않는다. 개선 작업은 `feature-fixed-vs-dynamic-eval` 브랜치에서 한다.
- 커밋과 푸시는 사용자가 요청할 때만 한다.
- 이 사본에서 `git commit`은 인덱스에 있는 누락 blob을 원격에서 전부 받으려 해 수 GB를 내려받으며 멈춘 것처럼 보인다. 전체 체크아웃을 복원하기 전에는 다음 방식으로 커밋한다.
  ```
  export GIT_NO_LAZY_FETCH=1
  TREE=$(git write-tree --missing-ok)
  COMMIT=$(git commit-tree $TREE -p HEAD -F message.txt)
  git update-ref HEAD $COMMIT
  ```
- `runs/`의 스텝 로그, 빌드 산출물(`Binaries/`, `Intermediate/`, `Saved/`)은 커밋하지 않는다. 실험 결과는 `manifest.json`, `mean.json`, `episodes.csv`, 분석 파일만 커밋한다.

## 5. 문서 지도

| 문서 | 내용 |
|---|---|
| [docs/improvement/README.md](docs/improvement/README.md) | 개선 계획, 구현 상태, 다음 작업 순서 |
| [docs/improvement/portfolio-pending.ko.md](docs/improvement/portfolio-pending.ko.md) | 외부 포트폴리오에 나중에 반영할 교정 내용과 문안(임시 문서) |
| [experiments/project1_fixed_vs_dynamic/README.md](experiments/project1_fixed_vs_dynamic/README.md) | 평가기 실행 방법과 산출물 |
| [README.md](README.md) | 프로젝트 개요, 관측·행동 공간 |
| `Source/DE/CLAUDE.md`, `DE_Training/CLAUDE.md` | v10.2 MCTS 지휘관 설계 시절의 기록. 현재 코드(MAPPO + Schola)와 클래스 이름·구조가 다르므로 작업 근거로 쓰지 않고 실제 소스를 확인한다 |
