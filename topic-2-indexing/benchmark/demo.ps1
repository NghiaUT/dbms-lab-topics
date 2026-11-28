param(
    [Parameter(Position=0, Mandatory=$true)]
    [ValidateSet('up','reset','1','2','3','4','5','6','7')]
    [string]$E,
    [ValidateSet('both','mysql','mongodb')]
    [string]$Engine = 'both',
    [switch]$Step,
    [string]$Rows = '5'
)
$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Project Python is missing. Follow benchmark/README.md installation steps.'
}
if ($E -in @('up','reset')) {
    & $pythonPath -u (Join-Path $PSScriptRoot 'bench.py') $E
} else {
    $demoArgs = @('-u', (Join-Path $PSScriptRoot 'demo.py'), $E, '--db', $Engine, '--rows', $Rows)
    if ($Step) { $demoArgs += '--step' }
    & $pythonPath @demoArgs
}
exit $LASTEXITCODE
