"""Import Saved/Demo/onnx/*.onnx as /Game/Game/AI/Policy/NNE_Policy_<Role>. Saves nothing else. See README.md."""
import unreal

ROOT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
FOLDER = "/Game/Game/AI/Policy"

for role in ("Strike", "Vanguard", "Support"):
    task = unreal.AssetImportTask()
    task.filename = f"{ROOT}Saved/Demo/onnx/{role.lower()}.onnx"
    task.destination_path = FOLDER
    task.destination_name = f"NNE_Policy_{role}"
    task.automated = task.replace_existing = task.save = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    asset = unreal.load_asset(f"{FOLDER}/NNE_Policy_{role}")
    unreal.log(f"POLICY {role} {asset.get_class().get_name() if asset else 'FAILED'}")
