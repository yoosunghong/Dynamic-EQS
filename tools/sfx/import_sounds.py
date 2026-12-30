"""Import Saved/Sfx/wav/*.wav as /Game/Game/Sounds/Demo/SW_*. Saves nothing else, opens no level. See README.md."""
import json

import unreal

ROOT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
SPEC = json.load(open(f"{ROOT}tools/sfx/sounds.json", encoding="utf-8"))

for name, sound in SPEC["sounds"].items():
    task = unreal.AssetImportTask()
    task.filename = f"{ROOT}Saved/Sfx/wav/SW_{name}.wav"
    task.destination_path = SPEC["folder"]
    task.destination_name = f"SW_{name}"
    task.automated = task.replace_existing = True
    task.save = False
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    wave = unreal.load_asset(f"{SPEC['folder']}/SW_{name}")
    if not isinstance(wave, unreal.SoundWave):
        unreal.log_error(f"SFX {name} FAILED")
        continue
    wave.set_editor_property("looping", bool(sound.get("loop")))
    unreal.EditorAssetLibrary.save_loaded_asset(wave, False)
    unreal.log(f"SFX {name} {wave.get_editor_property('duration'):.2f} s")
