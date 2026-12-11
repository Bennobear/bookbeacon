param(
    [switch]$Fix,
    [switch]$Run
)

Set-Location $PSScriptRoot

if ($Fix) {
    Write-Host "`nFixing lint errors..." -ForegroundColor Cyan
    uv run ruff check src/ --fix
    if ($LASTEXITCODE -ne 0) { exit 1 }

    uv run ruff format src/ tests/
    if ($LASTEXITCODE -ne 0) { exit 1 }
}

Write-Host "`nChecking formatting..." -ForegroundColor Cyan
uv run ruff format --check src/ tests/
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "`nRunning Ruff..." -ForegroundColor Cyan
uv run ruff check src/
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "`nRunning Mypy..." -ForegroundColor Cyan
uv run mypy src/
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "`nRunning unit tests..." -ForegroundColor Cyan
uv run python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { exit 1 }

Write-Host "`nAll checks passed!" -ForegroundColor Green

if ($Run) {
    Write-Host "`nStarting BookOrbit RPC..." -ForegroundColor Cyan
    uv run python -m bookorbit_rpc --gui
    exit $LASTEXITCODE
}