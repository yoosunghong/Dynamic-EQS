# 역할 캐릭터 (Lancer · Vanguard · Healer)

세 역할의 모델, 리깅, 애니메이션, 무기, 팀 색 재질을 만드는 스크립트다. 결과 에셋은 `Content/Game/Characters/Roles`에 있다.

| 역할 | 메시 | 무기 | 클립 |
|---|---|---|---|
| Strike(원거리 딜러) | SK_Lancer, 182 cm | SM_Lancer_Rifle | Idle, Run F/B/L/R, Hit, Attack |
| Vanguard | SK_Vanguard, 194 cm | SM_Vanguard_Cannon | 같음 |
| Support(힐러) | SK_Healer, 182 cm | SM_Healer_Staff | 같음 + Heal |

## 구조

- `UDEClassData`의 `Anims`, `WeaponMesh`, `WeaponSocket`이 외형을 정한다. `Anims.Idle`이 있으면 애님 블루프린트와 능력 데이터의 몽타주 대신 `UDERoleAnimInstance`를 쓴다. 체력, 속도, 능력 값은 그대로다.
- `UDERoleAnimInstance`: 대기와 4방향 달리기를 속도로 섞고, 공격·회복은 상체에만 덮고, 피격은 첫 프레임과의 차이로 더한다.
- Strike와 Vanguard는 발사 후 최소 1.15초 동안 조준한다. 다음 발사 가능 시점까지 0.8초 넘게 걸리면 그 시점에서 0.35초 뒤까지 조준을 유지한다. 연사하면 반동만 다시 시작하고 다리의 달리기 주기는 유지한다. 조준 중에는 피격 동작의 강도를 20%로 줄이고, 피격 동작이 끝나기 전에 다시 맞아도 처음으로 되감지 않는다. Support는 기존대로 회복만 한다.
- 거점 근처에서 한 걸음 안에 여러 번 멈췄다 움직이면 속도를 완만하게 반영해 보폭과 걸음 주기가 급변하지 않게 한다. 달리기 속도에서는 즉시 반응한다. 실제 이동 명령과 발사 간격은 바꾸지 않는다.
- 팀 색: `M_RoleCharacter`가 마스크(R 도색, G 발광, B 거칠기)로 `TeamColor`를 입힌다. 값은 팀 데이터의 `TeamColor`이며 `ADEAgent::ApplyTeamColor`가 몸과 무기에 넣는다. 블루 팀 값 (0.06, 0, 1)은 밝은 장갑에서 보라로 보여, 재질이 초록을 조금 더한다.
- 팀 색 면적: 몸 표면의 약 1/3 이하로 맞춘다(Lancer 33%, Vanguard 15%, Healer 28%). Vanguard는 어깨·팔뚝·무릎 장갑만, Healer는 안감·테두리·망토 밑단만 칠하고 나머지는 회색이다. 칠할 부위는 `paint_regions.py`, 채도 기준은 `team_textures.py`의 `ROLES`에서 바꾼다.

## 다시 만들기

원본 FBX(`DE_Lancer` 등)와 중간 파일은 저장소에 넣지 않는다. 달리기와 대기의 움직임은 저장소의 Paragon 클립(Wraith, Murdock, Muriel)을 FBX로 내보내 리타기팅했다. Blender 5.2, UE 5.6 기준이다.

```
python team_textures.py <원본 폴더> <out>
blender -b -P weapons.py       -- <out>
blender -b -P rig.py           -- <역할> <원본.fbx> <out> <역할.blend>
blender -b <역할.blend> -P paint_regions.py -- <역할> <out>   # Vanguard, Healer. 그다음 team_textures.py를 한 번 더 실행
blender -b -P sample_source.py -- <클립 폴더> <클립 이름...>
blender -b -P animate.py       -- <역할> <역할.blend> <out>/weapons.blend <클립 폴더> <역할_anim.blend>
blender -b -P export.py        -- <역할> <역할_anim.blend> <out>      # 무기는 역할 자리에 Weapons, <out>/weapons.blend
UnrealEditor-Cmd DE.uproject -run=pythonscript -script="tools/characters/import_roles.py <out>" -unattended -nullrhi
```

텍스처만 바꿨으면 `import_roles.py --textures <out>`으로 텍스처만 다시 가져온다.

`export.py`는 내보내기 전에 바닥 관통, 발 미끄러짐, 반복 이음새, 찢어진 모서리를 재서 `CHECK` 줄로 찍는다.

UE 자동화 테스트 `DE.Animation.MovingAttack`은 실제 역할 에셋을 임시 월드에서 재생한다. 정지·전진·횡이동 중 사격 유무에 따른 발 위치, 재발사 순간의 총구 이동, 반동, 대기 복귀와 연속 피격을 검사한다. Skyreach에서 관찰한 30fps 기준 4프레임 이동·5프레임 정지도 반복한다. 경기나 맵 저장은 필요 없다.

## 한계

- 최고 속도(600 cm/s)가 클립 속도(354~383 cm/s)보다 빠르다. 재생 속도를 1.45배까지만 올리므로 최고 속도에서는 발이 조금 미끄러진다.
- 힐러의 공격·회복 동작 일부 프레임에서 망토 안쪽 천이 작게 비친다.
- 첫 리셋 전에는 역할이 정해지지 않아 팀 기본 메시(Wraith)가 보인다.
- 총구 본의 위치가 이전 메시와 달라 투사체 출발점이 바뀐다. 이 변경 뒤의 경기를 `runs/r1`, `runs/r2`와 한 표에 합치지 않는다.
