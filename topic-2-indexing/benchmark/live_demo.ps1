param(
    [Parameter(Position=0, Mandatory=$true)]
    [ValidateSet('doctor','prepare','dataset','1','2','3','4','7','core','tight')]
    [string]$Action,
    [ValidateSet('both','mysql','mongodb')]
    [string]$Engine = 'both',
    [switch]$Raw,
    [switch]$Step
)
$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Project Python is missing. See benchmark/docs/LIVE_DEMO.md.'
}
$liveArgs = @('-u', (Join-Path $PSScriptRoot 'live_demo.py'), $Action, '--engine', $Engine)
if ($Raw) { $liveArgs += '--raw' }
if ($Step) { $liveArgs += '--step' }
& $pythonPath -X utf8 @liveArgs
exit $LASTEXITCODE
