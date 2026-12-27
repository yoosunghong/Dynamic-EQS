# Open the arena with live matches and the spectator screens. See README.md.
param(
    [string]$Engine = 'E:\UE\UE_5.6',
    [string]$Map = '/Game/Game/Maps/Training/Skyreach_5v5',
    [int]$Width = 1920,
    [int]$Height = 1080,
    [int]$Tier = 3,
    [int]$Games = 0,
    [int]$Port = 50051,
    [string]$Name = 'play',
    [string[]]$EngineArgs = @()
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
$log = "$root\Saved\Spectator\$Name.log"
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    throw "Port $Port is in use. Close the other Unreal session first, or pass -Port."
}
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
Remove-Item $log -ErrorAction SilentlyContinue

$cmd = @("`"$root\DE.uproject`"", $Map, '-game') + $EngineArgs + @('-windowed', "-ResX=$Width", "-ResY=$Height", '-nosound',
    '-nosplash', "-ScholaPort=$Port", "-abslog=`"$log`"", '-ExecCmds="DisableAllScreenMessages"')
$ue = Start-Process -PassThru "$Engine\Engine\Binaries\Win64\UnrealEditor.exe" -ArgumentList $cmd
try {
    Write-Host 'Loading the arena...'
    while (!((Test-Path $log) -and (Select-String -Path $log -Pattern 'Running Server on' -SimpleMatch -Quiet))) {
        if ($ue.HasExited) { throw "Unreal closed before the arena was ready. See $log" }
        Start-Sleep 1
    }
    # Closing the game window ends the driver as well.
    $driver = Start-Process -NoNewWindow -PassThru "$root\.venv\Scripts\python.exe" -ArgumentList @(
        '-u', "`"$PSScriptRoot\play.py`"", '--port', $Port, '--tier', $Tier, '--games', $Games)
    while (!$ue.HasExited -and !$driver.HasExited) { Start-Sleep 1 }
}
finally {
    foreach ($process in $driver, $ue) {
        if ($process -and !$process.HasExited) { Stop-Process -Id $process.Id }
    }
}
