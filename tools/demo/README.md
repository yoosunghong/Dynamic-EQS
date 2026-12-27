# 내려받아 실행하는 비교 데모

채용담당자나 외부인이 언리얼 에디터와 Python 없이 수동 고정 가중치와 학습된 동적 가중치를 비교해 보는 Windows 실행 파일이다. 학습된 정책은 ONNX로 게임 안에서 돌고, 네트워크 포트를 열지 않는다.

**이 데모의 경기 점수는 실험 수치가 아니다.** 실험 결과는 r1 D − M +65.9 [+19.5, +115.0]과 r2 +23.3 [−11.3, +55.7]을 함께 보며, 동적이 고정보다 낫다고 단정하지 않는다. 데모의 "실험 결과" 화면에도 같은 내용과 한계를 적었다.

## 화면

| 화면 | 내용 |
|---|---|
| 분할 비교 | 왼쪽은 수동 고정, 오른쪽은 학습된 동적 가중치. 시드·역할·상대가 같은 두 경기를 동시에 보여 주며 라벨이 항상 떠 있다. 왼쪽 막대를 끌면 고정 가중치가 바로 바뀐다 |
| 8개 환경 동시 구동 | 위 4개는 고정, 아래 4개는 동적. 같은 열이 한 쌍이고, 누르면 분할 비교로 간다 |
| 자유 관전 | 기존 [관전 화면](../spectator/README.md). NPC 선택, 3인칭, 자유카메라 |
| 실험 결과 | r1·r2의 차이와 95% 구간, 해석의 한계 |

`E`는 EQS 후보 위치와 점수를 바닥에 표시한다. `R` 다시 시작, `P` 일시정지, `F` 2배속, `N` 다음 경기 쌍, `G` 고정값 H/M 전환, `Esc` 뒤로. 메뉴에서 상대 난이도, 그래픽, 한국어/영어를 바꾼다. 받는 사람용 안내는 [PLAY.txt](PLAY.txt)이고 패키지에 `README.txt`로 들어간다.

## 만들기

```powershell
powershell -ExecutionPolicy Bypass -File tools\demo\package.ps1
```

`Saved/Demo/Package/Windows`에 실행 폴더가, `Saved/Demo/DynamicEQS-Demo-Win64.zip`에 압축 파일이 생긴다. 둘 다 git에 넣지 않는다. `DEEditor`가 먼저 빌드되어 있어야 한다. 디스크 여유 10 GB가 필요하다. `-SkipBuild`, `-SkipCook`, `-SkipZip`으로 단계를 건너뛴다. Game 타깃이 `DE`와 `DEDemo` 두 개이므로 UAT를 직접 부를 때는 `-target=`을 적는다.

정책을 다시 만들 때만 아래를 먼저 실행한다.

```powershell
.venv\Scripts\python.exe tools\demo\export_onnx.py
```

```powershell
& "E:\UE\UE_5.6\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$PWD\DE.uproject" -run=pythonscript -script="$PWD\tools\demo\import_policy.py"
```

원본은 r1·r2가 평가한 체크포인트(`design.json`의 `checkpoint`)다. 결과는 `Content/Game/AI/Policy`에 저장된다.

## 검증하기

`-DemoTour=<폴더>`를 주면 데모가 스스로 모든 버튼과 단축키를 눌러 보고, 화면마다 그림을 저장하고, 8경기가 끝나 다음 경기가 시작되는 것까지 확인한 뒤 종료한다. 결과는 `<폴더>/tour.txt`에 남는다. `-DemoEnglish`를 붙이면 영어로 시작한다. `-DemoDump=<파일>`은 게임이 추론한 관측과 출력을 저장한다.

```powershell
Saved\Demo\Package\Windows\DEDemo.exe -DemoTour="$PWD\Saved\Demo\tour" -DemoDump="$PWD\Saved\Demo\dump.bin"
```

```powershell
.venv\Scripts\python.exe tools\demo\verify_policy.py Saved\Demo\dump.bin
```

### 2026-12-26 결과

| 확인 | 결과 |
|---|---|
| ONNX와 PyTorch(합성 관측, 역할마다 50개) | 최대 차이 8.2e-08 |
| 패키지 exe가 경기 중 추론한 값과 PyTorch(역할마다 2,000개) | 최대 차이 2.4e-07 |
| 패키지 exe 순회 | 입력 33개 통과, 여섯 화면과 4쌍 8경기를 끝낸 뒤 다음 경기 시작까지 완주. 한국어와 영어로 각각 확인. 그 뒤 문구 두 곳만 고쳐 다시 빌드했고, 최종 zip은 다른 폴더에 풀어 첫 화면과 분할 비교까지 확인 |
| 크기 | zip 872 MB, 푼 폴더 1,009 MB |
| 네트워크 | 열린 TCP·UDP 포트 없음 |
| 기존 기능 | `DEEditor`·`DEDemo` 빌드, Crosscourt `--selftest`, `DE.Spectator.Input`, 오프라인 pytest 47개 통과 |
| 메모리 | 커밋 최대 1.7 GB, 상주 0.8 GB |
| 프레임(RTX 3070 Ti, 1920×1080, 그래픽 "높음") | 메뉴 104, 분할 비교 86, 8개 환경 61, 관전 84. 다른 프로그램이 함께 돌던 PC에서 잰 참고값 |

다른 PC에서는 아직 실행해 보지 않았다. 최소 사양도 재지 않았다. 필요 조건은 Windows 10/11 64비트와 DirectX 11(기능 수준 11_1, 셰이더 모델 5) GPU다.

## 평가와 같은 점, 다른 점

- 관측 순서, 역할별 모델, 출력 자르기([−1, 1]), 0.3초 주기, 종료된 경기를 더 진행하지 않는 규칙은 `run_eval.py`와 같다. `ADEDemoDirector`가 Schola 커넥터의 시드 → 옵션 → 리셋 → 스텝 순서를 그대로 따른다.
- 맵은 Skyreach다. 실험은 Crosscourt에서 했다. 전투도 다르다. 실험 당시에는 공격 능력이 사라지는 결함이 있었다.
- 데모 동작은 `DEDemo` 타깃이나 `-DEDemo` 옵션에서만 켜진다. 학습과 평가의 경로는 그대로다. 에디터 빌드에서는 `-game -DEDemo`로 확인한다.

## 배포 전에 정할 것

아직 어디에도 올리지 않았다. 패키지에는 직접 만들지 않은 에셋이 구운(cooked) 상태로 들어 있다.

| 에셋 | 출처(폴더 이름과 내용 기준) | 확인할 것 |
|---|---|---|
| `ParagonWraith`, `ParagonMurdock`, `ParagonMuriel` | Epic의 Paragon 팩. 구운 데이터의 대부분을 차지한다 | 언리얼 엔진 제품 안에 넣어 배포하는 용도로 공개된 팩으로 알고 있으나, 약관 원문은 자동 접속이 막혀 확인하지 못했다 |
| `MCO_Mocap_Basics`, `MilitaryWeapDark`(효과음), `_SplineVFX` | 마켓플레이스(Fab) 팩으로 보인다 | 받은 계정의 라이선스. [Fab 요약](https://www.fab.com/eula)은 에셋을 포함한 프로젝트의 배포를 허용하고 에셋만 따로 재배포하는 것은 금지한다 |
| `Characters/Mannequins`, `ThirdPerson` | 언리얼 엔진 템플릿 | [언리얼 EULA](https://www.unrealengine.com/eula/unreal) |
| `MegaMagicVFXBundle`, `Mixed_Magic_VFX_Pack` | 마켓플레이스 팩 | 패키지에는 들어가지 않는다 |

**공개 GitHub 저장소에 위 팩의 원본 `.uasset`이 올라가 있는 것은 데모와 별개의 문제다.** Fab 요약은 협업자와의 비공개 공유만 언급한다. 저장소를 비공개로 바꾸거나 원본을 빼는 것을 검토한다.

zip은 GitHub Release의 파일당 한도(2 GiB)보다 작다. 서명하지 않은 exe라 내려받은 사람에게 SmartScreen 경고가 뜬다.
