# Record spectator takes offscreen as numbered 1080p frames. See record.py for the takes.
# One session needs about 20 GB of memory: don't run two at once.
param(
    [Parameter(Mandatory)][string]$Takes,
    [int]$Port = 50051
)
$ErrorActionPreference = 'Stop'
$env:DE_TAKES = $Takes
$out = (New-Item -ItemType Directory -Force "$PSScriptRoot\..\..\Saved\Spectator\takes").FullName
$stop = "$out\stop"
Remove-Item $stop -ErrorAction SilentlyContinue
$packer = Start-Process -NoNewWindow -PassThru python -ArgumentList @("`"$PSScriptRoot\pack.py`"", "`"$out`"", "`"$stop`"")
$script = "$PSScriptRoot\record.py".Replace('\', '/')
try {
    & "$PSScriptRoot\play.ps1" -Port $Port -Name "record-$($Takes.Split(',')[0])" -EngineArgs @(
        '-RenderOffscreen', '-ForceRes', '-unattended', '-UseFixedTimeStep', '-FPS=30',
        '-EnablePlugins=PythonScriptPlugin', "-ExecCmds=`"DisableAllScreenMessages,py $script`"")
}
finally {
    New-Item -ItemType File $stop | Out-Null
    $packer.WaitForExit()
    Remove-Item $stop
}
