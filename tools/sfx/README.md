# 데모 효과음

데모의 UI와 경기 효과음을 [ElevenLabs](https://elevenlabs.io) Sound Effects(`eleven_text_to_sound_v3`)로 만들어 `Content/Game/Sounds/Demo`에 넣는 스크립트다. 소리는 **`DEDemo`에서만** 난다. 학습, 평가, 기존 관전 화면에서는 나지 않는다.

| 파일 | 하는 일 |
|---|---|
| [sounds.json](sounds.json) | 소리 28개의 프롬프트, 길이(`keep`), 최고 음량(`peak`, dBFS), 모노 여부 |
| [generate.py](generate.py) | 생성, 앞의 빈 구간 자르기, 끝 페이드, 음량 맞추기. 결과는 `Saved/Sfx`(git 제외) |
| [import_sounds.py](import_sounds.py) | WAV를 `SW_<이름>` 에셋으로 가져오기 |

## 다시 만들기

환경 변수 `ELEVENLABS_API_KEY_MARKETING`과 ffmpeg가 필요하다. 이미 만든 소리는 다시 요청하지 않는다. 이름을 적은 것만 크레딧을 써서 새로 만든다.

```powershell
.venv\Scripts\python.exe tools\sfx\generate.py UI_Click
```

```powershell
& "E:\UE\UE_5.6\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$PWD\DE.uproject" -run=pythonscript -script="$PWD\tools\sfx\import_sounds.py" -EnablePlugins=PythonScriptPlugin -unattended -nullrhi -nosound
```

- 같은 프롬프트라도 결과가 매번 다르다. 저장소에는 고른 결과인 에셋만 있고, 원본 MP3는 `Saved/Sfx/raw`에만 있다.
- 가져올 때 로그에 `Decoder for AudioFormat 'BINKA' not found` ensure가 남고 종료 코드가 1이다. `SFX <이름> <길이>` 28줄이 찍혔으면 정상이다.
- 이름을 더하거나 바꾸면 `DEDemoSound.h`의 `EDESound`와 `DEDemoSound.cpp`의 이름 목록도 바꾼다. `DE.Demo.Sound` 테스트가 빠진 에셋을 찾는다.

## UI 소리의 기준

무겁고 짧은 타격음을 쓴다. 첫 판은 유리·신스 질감이라 가볍고 찰랑거린다는 의견을 받아 모두 바꿨다(클릭, 호버, 뒤로, 열기의 에너지 89% 이상이 3 kHz 위에 있었다). 프롬프트에 금속 스위치, 빗장, 나무 같은 재료와 `dry, no ringing, no chime`을 적는다.
