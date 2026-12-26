"""Create the point-effect materials and import the HUD textures into /Game/Game/UI/Spectator.

UnrealEditor-Cmd DE.uproject -run=pythonscript -script=<this> -EnablePlugins=PythonScriptPlugin -unattended -nullrhi
Delete the two M_*.uasset files there first. Touches only that folder; opens and saves no level.
"""
from pathlib import Path

import unreal as u

SRC = Path(u.Paths.project_saved_dir()).resolve() / "Spectator"
DST = "/Game/Game/UI/Spectator"
MEL = u.MaterialEditingLibrary
EAL = u.EditorAssetLibrary
tools = u.AssetToolsHelpers.get_asset_tools()

RING = r"""
// Floor laser around a capture point. Lengths are in cm; the plane is 1100 cm wide.
float2 p = (UV - 0.5) * 1100.0;
float r = length(p);
float turn = frac(atan2(-p.y, -p.x) / 6.2831853 + 1.0);
float aa = max(fwidth(r), 1.0);

// Progress runs round the edge like a gauge, so colour fills it instead of tinting it.
float edge = 0.004;
float full = step(0.999, Progress);
float filled = max(full, (1.0 - smoothstep(Progress - edge, Progress + edge, turn)) * step(0.001, Progress));
float3 hue = lerp(float3(0.78, 0.86, 1.0) * 0.75, TeamColor.rgb * 3.2, filled);

float core = exp(-pow((r - 486.0) / max(7.0, aa), 2.0));
float halo = exp(-abs(r - 486.0) / 20.0) * 0.32;
float rail = exp(-pow((r - 452.0) / max(1.8, aa), 2.0)) * 0.35;
float notch = step(0.35, frac(turn * 60.0)) * smoothstep(462.0, 464.0, r) * (1.0 - smoothstep(470.0, 472.0, r)) * (0.16 + 0.5 * filled);
float sweep = 0.86 + 0.14 * sin((turn * 5.0 - Time * 0.35) * 6.2831853);
float alarm = lerp(1.0, 0.55 + 0.45 * sin(Time * 11.0), Contested);
float3 light = hue * (core * 2.2 + halo + rail + notch) * sweep * alarm;

// Bright head at the leading edge while the point is changing hands.
float gap = abs(turn - Progress);
gap = min(gap, 1.0 - gap) * 6.2831853 * 486.0;
float moving = step(0.001, Progress) * (1.0 - full);
light += lerp(TeamColor.rgb, float3(1, 1, 1), 0.6) * 6.0 * moving * exp(-(gap * gap + pow(r - 486.0, 2.0)) / 260.0);

// Centre plate: team colour once owned, with the point letter.
float plate = 1.0 - smoothstep(196.0 - aa, 196.0 + aa, r);
light += TeamColor.rgb * plate * Owned * (0.55 + 0.45 * smoothstep(60.0, 196.0, r));
light += lerp(float3(0.8, 0.88, 1.0), TeamColor.rgb * 2.0, Owned) * exp(-pow((r - 200.0) / max(3.0, aa), 2.0)) * 0.9;
float2 q = float2(0.5 - p.y / 270.0, 0.5 + p.x / 270.0);
float inside = step(0.0, q.x) * step(q.x, 1.0) * step(0.0, q.y) * step(q.y, 1.0);
float glyph = Texture2DSampleLevel(Letters, LettersSampler, float2((saturate(q.x) + Letter) / 5.0, saturate(q.y)), 1).r * inside;
light += lerp(float3(0.62, 0.70, 0.84), lerp(TeamColor.rgb, float3(1, 1, 1), 0.45) * 1.5, Owned) * glyph;

// The floor is close to white: darken a groove under the laser and the plate so the light has contrast.
float groove = smoothstep(440.0, 452.0, r) * (1.0 - smoothstep(508.0, 520.0, r));
return float4(light + plate * float3(0.085, 0.10, 0.135), max(groove * 0.82, plate));
"""

BEAM = r"""
// Light column: hot core, soft body, fading with height. H runs 0 (floor) to 1 (top).
float facing = abs(dot(normalize(N.xy + 1e-4), normalize(V.xy + 1e-4)));
float side = 1.0 - smoothstep(0.5, 0.9, abs(N.z));
float H = saturate(Height);
float core = pow(facing, 26.0) * 1.7;
float body = pow(facing, 3.0) * 0.30;
float fade = pow(1.0 - H, 1.6);
float flow = 0.86 + 0.14 * sin(H * 70.0 - Time * 5.0) * sin(H * 23.0 - Time * 2.1);
float alarm = lerp(1.0, 0.6 + 0.4 * sin(Time * 11.0), Contested);
float solid = saturate(core * 0.55 + body * 1.1) * fade * side;
// Someone standing in the light, or a camera close to it, must still be readable.
fade *= lerp(0.04, 1.0, Behind * Behind) * lerp(0.3, 1.0, saturate((Distance - 250.0) / 1100.0));
solid *= lerp(0.04, 1.0, Behind * Behind) * lerp(0.3, 1.0, saturate((Distance - 250.0) / 1100.0));
return float4(BeamColor.rgb * (core * 1.5 + body * flow * 1.5) * fade * side * alarm, solid * 0.8);
"""


def fresh(name):
    path = f"{DST}/{name}"
    assert not EAL.does_asset_exist(path), f"delete {path} first: ADECapturePoint holds it while the editor runs"
    m = tools.create_asset(name, DST, u.Material, u.MaterialFactoryNew())
    m.set_editor_property("shading_model", u.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("blend_mode", u.BlendMode.BLEND_ALPHA_COMPOSITE)
    return m


def node(m, cls, **props):
    n = MEL.create_material_expression(m, cls)
    for k, v in props.items():
        n.set_editor_property(k, v)
    return n


def scalar(m, name, value=0.0):
    return node(m, u.MaterialExpressionScalarParameter, parameter_name=name, default_value=value), ""


def vector(m, name, value):
    return node(m, u.MaterialExpressionVectorParameter, parameter_name=name, default_value=value), ""


def custom(m, code, wires):
    inputs = []
    for name in wires:
        pin = u.CustomInput()
        pin.set_editor_property("input_name", name)
        inputs.append(pin)
    n = node(m, u.MaterialExpressionCustom, code=code, inputs=inputs,
             output_type=u.CustomMaterialOutputType.CMOT_FLOAT4)
    for name, (source, pin) in wires.items():
        assert MEL.connect_material_expressions(source, pin, n, name), name
    # Premultiplied: the light is added, the alpha hides what is behind it.
    light = node(m, u.MaterialExpressionComponentMask, r=True, g=True, b=True, a=False)
    alpha = node(m, u.MaterialExpressionComponentMask, r=False, g=False, b=False, a=True)
    for part, slot in ((light, u.MaterialProperty.MP_EMISSIVE_COLOR), (alpha, u.MaterialProperty.MP_OPACITY)):
        assert MEL.connect_material_expressions(n, "", part, "")
        assert MEL.connect_material_property(part, "", slot)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)


def texture(name, ui):
    task = u.AssetImportTask()
    for k, v in dict(filename=str(SRC / f"{name}.png"), destination_path=DST, destination_name=name,
                     automated=True, replace_existing=True, save=False).items():
        task.set_editor_property(k, v)
    tools.import_asset_tasks([task])
    t = u.load_asset(f"{DST}/{name}")
    assert t, name
    if ui:
        t.set_editor_property("compression_settings", u.TextureCompressionSettings.TC_EDITOR_ICON)
        t.set_editor_property("lod_group", u.TextureGroup.TEXTUREGROUP_UI)
    else:
        t.set_editor_property("compression_settings", u.TextureCompressionSettings.TC_MASKS)
        t.set_editor_property("srgb", False)
    EAL.save_loaded_asset(t)
    return t


letters = texture("T_PointLetters", False)
for role in ("Strike", "Vanguard", "Support"):
    for team in ("Red", "Blue"):
        texture(f"T_Portrait_{role}_{team}", True)

ring = fresh("M_PointRing")
custom(ring, RING, {
    "UV": (node(ring, u.MaterialExpressionTextureCoordinate), ""),
    "Time": (node(ring, u.MaterialExpressionTime), ""),
    "TeamColor": vector(ring, "TeamColor", u.LinearColor(1, 1, 1, 1)),
    "Progress": scalar(ring, "Progress"),
    "Owned": scalar(ring, "Owned"),
    "Contested": scalar(ring, "Contested"),
    "Letter": scalar(ring, "Letter"),
    "Letters": (node(ring, u.MaterialExpressionTextureObject, texture=letters,
                     sampler_type=u.MaterialSamplerType.SAMPLERTYPE_MASKS), ""),
})

beam = fresh("M_PointColumn")
normal = node(beam, u.MaterialExpressionPixelNormalWS)
camera = node(beam, u.MaterialExpressionCameraVectorWS)
# Height above the floor, from the bounds so it does not depend on the mesh UVs.
local = node(beam, u.MaterialExpressionBoundingBoxBased_0_1_UVW) if hasattr(u, "MaterialExpressionBoundingBoxBased_0_1_UVW") else None
if local is None:
    position = node(beam, u.MaterialExpressionLocalPosition)
    mask = node(beam, u.MaterialExpressionComponentMask, r=False, g=False, b=True, a=False)
    assert MEL.connect_material_expressions(position, "", mask, "")
    # Engine cylinder: local Z from -50 to 50.
    height = node(beam, u.MaterialExpressionAdd, const_b=50.0)
    assert MEL.connect_material_expressions(mask, "", height, "A")
    local = node(beam, u.MaterialExpressionMultiply, const_b=0.01)
    assert MEL.connect_material_expressions(height, "", local, "A")
custom(beam, BEAM, {
    "N": (normal, ""),
    "V": (camera, ""),
    "Height": (local, ""),
    # 0 where something solid is right behind the surface, 1 where it is 3 m away.
    "Behind": (node(beam, u.MaterialExpressionDepthFade, opacity_default=1.0, fade_distance_default=300.0), ""),
    "Distance": (node(beam, u.MaterialExpressionPixelDepth), ""),
    "Time": (node(beam, u.MaterialExpressionTime), ""),
    "BeamColor": vector(beam, "BeamColor", u.LinearColor(1, 1, 1, 1)),
    "Contested": scalar(beam, "Contested"),
})
u.log_warning("SPECTATOR ASSETS DONE")
