# 관전 화면

경기를 보면서 NPC를 고르고, 3인칭으로 따라가고, 두 경기장을 나란히 비교하는 화면이다. 코드는 `Source/DE/Private/UI`, `Source/DE/Private/Player`, `DECapturePoint`에 있다.

## 실행

```powershell
powershell -ExecutionPolicy Bypass -File tools\spectator\play.ps1
```

Skyreach를 창으로 열고 경기 8개를 계속 돌린다. 짝수 경기장의 Blue는 수작업 고정값, 홀수 경기장의 Blue는 학습 정책을 쓴다. 0·1번, 2·3번처럼 이웃한 두 경기장은 시드·역할·상대 난이도가 같다. 창을 닫으면 함께 끝난다.

이 경기는 보기 위한 것이다. 아무것도 기록하지 않으며 r1·r2와 합치지 않는다. 에디터에서 Play만 누르면 정책 서버가 없어 Blue가 움직이지 않는다.

주요 옵션: `-Port`(50051을 다른 UE가 쓰고 있을 때), `-Width`, `-Height`, `-Tier`(Red 난이도 0~3), `-Games`(정한 횟수만 하고 종료), `-Map`, `-Engine`.

## 조작

| 입력 | 동작 |
|---|---|
| NPC 좌클릭 | 선택. 머리 위 홀로그램과 하단 정보창(체력, 목표, EQS 가중치) |
| 왼쪽 프로필 좌클릭 | 그 NPC의 3인칭 시점 |
| `Tab` 또는 오른쪽 위 TEAM COMPARE | 팀 비교 화면(자유카메라에서만) |
| 비교 화면의 역할 이름 / A~E | 보는 역할 변경 / 그 점령지 보기 |
| `Esc` | 한 단계 뒤로: 비교 → 3인칭 → 선택 해제 |
| 우클릭 드래그 | 시점 회전 |
| `W A S D`, 휠 | 자유카메라 이동, 속도 |
| `1` `2` `3` | 다음 NPC, 자유카메라, 같은 역할의 다음 NPC |

비교 화면은 PairId가 `Demo|manual|n`, `Demo|dynamic|n`인 두 경기장을 짝짓는다. 짝이 없으면 다른 두 경기장을 실제로 쓰는 가중치 이름과 함께 보여 준다.

## 파일

| 파일 | 내용 |
|---|---|
| `play.ps1`, `play.py` | 위 실행기 |
| `portraits.py` → `textures.py` → `import_assets.py` | `Content/Game/UI/Spectator`의 초상화·글자·점령지 머티리얼을 다시 만드는 순서. `M_*.uasset`을 먼저 지운다. 맵은 저장하지 않는다 |
| `record.ps1`, `record.py`, `pack.py` | 관전 화면을 1920×1080, 30 fps 프레임으로 녹화 |
| `film.py` | 녹화한 프레임을 자막 있는 영상으로 편집 |

## 녹화와 영상

```powershell
powershell -ExecutionPolicy Bypass -File tools\spectator\record.ps1 -Takes "capture,select,third,combat,aerial"
powershell -ExecutionPolicy Bypass -File tools\spectator\record.ps1 -Takes "compare"
python tools\spectator\film.py
```

- 화면 밖에서 렌더링하고 게임 시간을 프레임마다 1/30초로 고정한다. 프레임은 `Saved/Spectator/takes`에, 영상·자막 파일은 `Saved/Spectator/film`에 생긴다. 모두 git에 넣지 않는다.
- 비교 화면이 초당 약 0.45 GB씩 메모리를 새던 문제를 2026-12-26에 고쳤다. 그전에 기록한 "세션 하나에 약 20 GB"는 이 누수가 원인이었을 가능성이 크다. 녹화 세션의 사용량은 다시 재지 않았으므로 동시에 두 개를 돌리지 않는다.
- `capture`와 `compare`는 경기 시작부터 찍으므로 각 세션의 첫 장면이어야 한다. `compare`의 앞 약 110프레임은 정책이 연결되기 전 화면이다.
- `film.py`의 컷 번호는 2026-12-26에 찍은 프레임 기준이다. 다시 찍으면 `CUT`의 번호를 새 장면에 맞춘다.
- 시스템 Python에 Pillow와 NumPy, 그리고 ffmpeg가 필요하다. 배경음은 코드로 합성하므로 저작권이 있는 음원을 쓰지 않는다.

입력 테스트: 경기장을 `-game -RenderOffscreen`으로 열고 `-ExecCmds="Automation RunTests DE.Spectator.Input; Quit"`을 준다.
