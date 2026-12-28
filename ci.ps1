# Локальная проверка — то же, что в .github/workflows/ci.yml
# powershell -File ci.ps1

$ErrorActionPreference = "Stop"

Write-Host "==> Ruff lint" -ForegroundColor Cyan
uv run --locked ruff check src tests
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Ruff format check" -ForegroundColor Cyan
uv run --locked ruff format src tests --check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Unit tests" -ForegroundColor Cyan
uv run --locked pytest -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Integration tests" -ForegroundColor Cyan
uv run --locked pytest -q -m integration
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> CLI smoke test" -ForegroundColor Cyan
uv run --locked vk-dl --help
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> All checks passed" -ForegroundColor Green
