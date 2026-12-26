# Builds the downloadable Windows demo into Saved/Demo/Package and zips it. Neither goes to git.
#
#   powershell -ExecutionPolicy Bypass -File tools\demo\package.ps1            # build, cook, stage, zip
#   powershell -ExecutionPolicy Bypass -File tools\demo\package.ps1 -SkipBuild # content only
#
# Only the Skyreach map and what it references is cooked, for D3D11 (the project's default RHI).
param(
    [string]$Engine = 'E:\UE\UE_5.6',
    [int]$Jobs = 4,
    [switch]$SkipBuild,
    [switch]$SkipCook,
    [switch]$SkipZip
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
$out = "$root\Saved\Demo\Package"
$zip = "$root\Saved\Demo\DynamicEQS-Demo-Win64.zip"
$map = '/Game/Game/Maps/Training/Skyreach_5v5'

$free = (Get-PSDrive $root.Substring(0, 1)).Free / 1GB
if (-not $SkipCook -and $free -lt 10) { throw "Only $([math]::Round($free, 1)) GB free on the project's drive; cooking needs about 10." }

# The project's own start map must stay out of the package, so the cooker sees the demo's instead.
$overrides = "-ini:Engine:[/Script/EngineSettings.GameMapsSettings]:GameDefaultMap=$map.Skyreach_5v5," +
    "[/Script/WindowsTargetPlatform.WindowsTargetSettings]:D3D12TargetedShaderFormats=PCD3D_SM5"
$run = @('BuildCookRun', "-project=$root\DE.uproject", '-target=DEDemo', '-platform=Win64', '-clientconfig=Shipping',
    '-installed', '-nocompileeditor', '-nop4', '-utf8output', '-unattended', '-stage', "-stagingdirectory=$out", '-pak', '-iostore', '-compressed',
    '-nodebuginfo', '-prereqs', "-applocaldirectory=$Engine\Engine\Binaries\ThirdParty\AppLocalDependencies",
    "-map=$map", "-additionalcookeroptions=$overrides")
$run += if ($SkipBuild) { '-skipbuild' } else { '-build', "-ubtargs=-NoHotReloadFromIDE -NoUBA -MaxParallelActions=$Jobs" }
$run += if ($SkipCook) { '-skipcook' } else { '-cook' }
& "$Engine\Engine\Build\BatchFiles\RunUAT.bat" @run
if ($LASTEXITCODE) { throw "BuildCookRun failed ($LASTEXITCODE)" }

Copy-Item "$PSScriptRoot\PLAY.txt" "$out\Windows\README.txt"
$size = (Get-ChildItem "$out\Windows" -Recurse -File | Measure-Object Length -Sum).Sum
"Folder: {0:n0} MB" -f ($size / 1MB)
if (-not $SkipZip) {
    if (Test-Path $zip) { Remove-Item $zip }
    & "$env:SystemRoot\System32\tar.exe" -a -c -f $zip -C $out --exclude '*/Saved' Windows
    if ($LASTEXITCODE) { throw "zip failed ($LASTEXITCODE)" }
    "Zip: {0:n0} MB, {1}" -f ((Get-Item $zip).Length / 1MB), $zip
}
