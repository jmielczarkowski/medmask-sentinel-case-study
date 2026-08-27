param(
    [int]$Port = 4173
)

$ErrorActionPreference = "Stop"
$projectRoot = $PSScriptRoot
$serverScript = Join-Path $projectRoot "scripts\serve_demo.py"

$candidates = @()
$bundled = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if (Test-Path -LiteralPath $bundled) { $candidates += [pscustomobject]@{ Path = $bundled; Prefix = @() } }
$python = Get-Command python -ErrorAction SilentlyContinue
if ($python) { $candidates += [pscustomobject]@{ Path = $python.Source; Prefix = @() } }
$launcher = Get-Command py -ErrorAction SilentlyContinue
if ($launcher) { $candidates += [pscustomobject]@{ Path = $launcher.Source; Prefix = @("-3") } }

$selected = $null
foreach ($candidate in $candidates) {
    & $candidate.Path @($candidate.Prefix) --version *> $null
    if ($LASTEXITCODE -eq 0) { $selected = $candidate; break }
}
if (-not $selected) {
    throw "Python 3.11+ is required. Install Python, then run this script again."
}

& $selected.Path @($selected.Prefix) $serverScript --port $Port
