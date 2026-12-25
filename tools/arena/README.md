# Skyreach 5v5

[UE 5.6 레벨](../../Content/Game/Maps/Training/Skyreach_5v5.umap) · [배치](skyreach_layout.py) · [모델](skyreach_model.py) · [암벽](skyreach_geology.py) · [표면 텍스처](skyreach_maps.py) · [재질](skyreach_import.py) · [생성 및 검사](skyreach.py)

코트당 144 × 96 m로, Crosscourt에 비해 가로·세로는 각각 20%, 면적은 44% 넓다. 8개 코트에 각각 5개 거점, 엄폐물 36개, 2 m 높이의 전망대에 오르는 경사로 4개와 관통 통로 2개가 있다. 경기 규칙과 팀 구성은 Crosscourt와 같다. 실험과 프로젝트의 기본 맵 설정은 그대로 두었다.

UE 5.6에서 아래 명령으로 새 레벨을 연다. 아웃라이너에서 `Views` 폴더의 `Skyreach Plaza` 카메라를 우클릭해 Pilot으로 보면 중앙 광장의 기준 구도가 나온다. G 키로 에디터 아이콘을 숨길 수 있다.

```powershell
& E:\UE\UE_5.6\Engine\Binaries\Win64\UnrealEditor.exe "$PWD\DE.uproject" /Game/Game/Maps/Training/Skyreach_5v5
```

### 검사와 렌더링

첫 명령은 저장된 레벨의 충돌과 재질, 팀 연결, 스폰에서 거점까지의 경로 80개, 경사로 32개, 통로 16개, 코트 간 경로 분리를 검사한다. 두 번째 명령은 경기를 시작하지 않고 `Saved/Skyreach`에 광장(`Plaza.png`), 조감도(`Overview.png`), B2 옆 바위(`Outcrop.png`), 폭포(`Waterfall.png`)를 저장한다.

두 번째 명령에 `-SkyreachPrint`를 추가하면 광장은 3344×1880 해상도의 `Plaza2x.png`로 저장하고 기존 `Plaza.png`는 유지한다. 맵에는 낮은 오후 햇빛, 하늘빛, 안개, 전용 구름 재질과 접촉 그림자 설정을 저장했다. [캡처 스크립트](skyreach_capture.py)는 해당 에디터 프로세스에서만 그림자 맵과 구름, 주변광 차폐 품질을 높인다. 일반 뷰포트에서는 엔진 품질 설정에 따라 그림자가 덜 선명할 수 있다.

B2 쪽 바위 세 덩이는 단순화한 충돌 상자를 쓰며, 외곽 산과 물줄기는 장식이다. 엄폐물은 모델과 충돌이 같은 좌표표를 쓴다. Skyreach의 경기 결과나 실시간 성능은 검증하지 않았다.

```powershell
$ue = 'E:\UE\UE_5.6\Engine\Binaries\Win64\UnrealEditor-Cmd.exe'
& $ue "$PWD\DE.uproject" -run=pythonscript "-script=$PWD/tools/arena/skyreach.py" -unattended -nullrhi -nosound -nop4 -stdout
& $ue "$PWD\DE.uproject" /Game/Game/Maps/Training/Skyreach_5v5 "-ExecutePythonScript=$PWD/tools/arena/skyreach_capture.py" -RenderOffscreen -unattended -nosound -nop4 -stdout
```

### 다시 제작할 때

아래 명령은 Skyreach 전용 메시·재질과 레벨을 덮어쓴다. 에디터에서 해당 레벨을 닫고 실행한다. 중간 파일인 TGA와 FBX는 `Saved/Skyreach`에 생성된다. 암석, 도장 금속, 포장면은 각각 별도의 마스크와 노멀맵을 쓴다. 폭포는 속도가 다른 두 층의 물줄기와 물보라를 한 텍스처에서 읽는다. 거점 소유색 재질은 기존 Crosscourt와 공유한다.

```powershell
.venv\Scripts\python.exe tools/arena/skyreach_maps.py
& 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' --background --factory-startup --python-exit-code 1 --python tools/arena/skyreach_model.py
& $ue "$PWD\DE.uproject" -run=pythonscript "-script=$PWD/tools/arena/skyreach.py" -GenerateSkyreach -ImportSkyreach -unattended -nullrhi -nosound -nop4 -stdout
```

# Crosscourt 5v5 · Foundry

[UE 5.6 레벨](../../Content/Game/Maps/Training/Crosscourt_5v5.umap) · [좌표](layout.py) · [생성 및 검사](crosscourt.py)

![Crosscourt 평면도](crosscourt.svg)

## 경기장

- 한 코트는 120 × 80 m다. X축을 따라 Red가 서쪽에서 동쪽으로, Blue가 동쪽에서 서쪽으로 진입한다. 중앙 기준 X와 Y를 각각 반전해도 동선과 충돌 형상이 같다.
- A·E는 각 진영의 전진 거점이다. B·D는 측면 진입로에 있고 C는 중앙에 있다. 다섯 곳 모두 중립으로 시작하며 점령 반경은 5 m다. 금색 원은 점령 범위다. 중앙 원에는 거점 액터가 소유 팀의 색을 전달하는 `TeamColor` 머티리얼을 연결했다.
- 각 스폰 중심은 중앙에서 51 m 떨어져 있다. 초기 범위는 5 × 13 m, 리셋·부활 시 축별 ±2 m가 더해져 최대 9 × 17 m다. 스폰 앞 차폐벽을 돌아 중앙 또는 양옆으로 진입한다.
- 5명씩 두 팀, Red 스크립트와 Blue Schola 정책, 300초 제한, 600점 선취다. 8개 코트가 동일한 한 레벨에 있다. 중앙 좌표는 코트마다 X 180 m, Y 140 m 간격이다.
- 보이는 바닥·엄폐물·외곽 시설은 `Crosscourt/Industrial`의 메시 세 개로 구성된다. 경로 탐색과 탄환 판정에는 기존과 같은 위치·크기의 보이지 않는 Cube를 쓴다. 장식과 입자는 충돌하지 않는다. 엄폐물은 `Cover`, `ScopedCover`, `CoverEnv_<번호>` 태그를 함께 쓴다. 기존 맵의 일반 `Cover` 처리 방식은 그대로다.

## 재질과 파티클

- 포장면·콘크리트와 도장 금속에는 서로 다른 노멀맵을 쓰며, 마모 마스크를 바탕색과 거칠기에 적용한다. [색상과 재질 설정](finishes.py)에서 수치를 조정한다.
- 거점마다 반경 4.66~5.04 m에 황금색 불티 144개가 뜬다. 팀별 스폰 양쪽 레일에는 적색 또는 청색 입자 192개가 뜬다. 각 구역의 효과는 계속 동작한다. 거점 소유자가 바뀌면 중앙 원의 색이 바뀐다.
- `M_RisingSparks`는 입자당 두 장의 교차 평면과 가산 합성 머티리얼을 쓴다. UV0은 중심부의 발광 분포, UV1은 입자별 시작 시점과 속도다. Time과 World Position Offset으로 입자를 위로 이동하며 사라지게 한다. 별도 Niagara 시스템이나 CPU 틱은 사용하지 않는다. 에디터에서는 뷰포트 실시간 갱신을 켠다.
- `-nullrhi` 검사는 머티리얼 연결·삼각형 수·UV 채널·배치·충돌을 검증한다. 실시간 셰이더 출력과 프레임 비용은 측정하지 않는다.

## 사용

UE 5.6에서 콘텐츠 브라우저의 `/Game/Game/Maps/Training/Crosscourt_5v5`를 연다. 기존 프로젝트 시작 맵은 바꾸지 않았다. 첫 실행 시 명시적으로 새 맵을 열려면 저장소 루트에서 다음 명령을 쓴다.

```powershell
& E:\UE\UE_5.6\Engine\Binaries\Win64\UnrealEditor.exe "$PWD\DE.uproject" /Game/Game/Maps/Training/Crosscourt_5v5
```

이 레벨은 새 대결용 환경이다. 원본 지오메트리 복원이나 기존 체크포인트 성능 재현을 의미하지 않는다. 2026-12-20부터 고정 실험의 `design.json`이 이 맵을 지정한다. 체크포인트가 학습한 맵이 아니므로 기존 학습 결과와 합치지 않는다.

## 재현

프로젝트의 DEEditor를 빌드한 뒤 아래 명령으로 저장된 레벨만 검사한다. Python은 UE 5.6에 포함된 인터프리터를 쓴다. 맵을 다시 생성하려면 마지막에 `-GenerateCrosscourt`를 추가한다. 이 경우 새 빈 월드에서 시작해 Crosscourt_5v5.umap을 덮어쓴다. 수동 배치 변경이 있으면 먼저 보관한다.

```powershell
& E:\UE\UE_5.6\Engine\Binaries\Win64\UnrealEditor-Cmd.exe "$PWD\DE.uproject" -run=pythonscript "-script=$PWD\tools\arena\crosscourt.py" -unattended -nullrhi -nosound -nop4 -stdout
```

로그에서 `CROSSCOURT PASS paths=80`을 확인한다. 스폰·거점 바닥, 외벽, 스폰 정면 시야 차단, 엄폐물 좌표와 태그, 팀·환경 연결, 양쪽 스폰에서 각 거점까지의 경로, 코트 28쌍의 경로 분리를 검사한다. 경기를 시작하지 않으므로 실시간 EQS, 교전 밸런스, 경기 종료는 별도 검증 대상이다.

### 모델과 재질을 다시 제작할 때

이미 만들어진 레벨을 열 때는 Blender가 필요 없다. 원본 절차를 변경했을 때만 아래 명령으로 다시 생성한다. FBX와 TGA 중간 파일은 `Saved/CrosscourtArt`에 생긴다. `import_foundry.py`가 `Industrial` 하위의 전용 에셋을 교체한다. 재질만 수정했으면 `-MaterialsOnly`, 메시만 수정했으면 `-MeshesOnly`를 붙일 수 있다.

```powershell
$ue = 'E:\UE\UE_5.6\Engine\Binaries\Win64\UnrealEditor-Cmd.exe'
$blender = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
.venv\Scripts\python.exe tools/arena/surface_maps.py
& $blender --background --factory-startup --python-exit-code 1 --python tools/arena/foundry.py
& $ue "$PWD\DE.uproject" -run=pythonscript "-script=$PWD\tools\arena\import_foundry.py" -unattended -nullrhi -nosound -nop4 -stdout
& $ue "$PWD\DE.uproject" -run=pythonscript "-script=$PWD\tools\arena\crosscourt.py" -GenerateCrosscourt -unattended -nullrhi -nosound -nop4 -stdout
& $blender --background --factory-startup --python-exit-code 1 --python tools/arena/foundry.py -- --render
```

마지막 명령은 같은 모델로 Blender 미리보기 3장을 만든다. 조명과 입자 모양은 UE 화면과 다를 수 있다. 좌표를 수정했으면 `.venv\Scripts\python.exe tools/arena/diagram.py`로 평면도도 다시 만든다.
