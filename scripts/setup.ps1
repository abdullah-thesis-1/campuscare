# CampusCare one-time setup on Windows. Run from the project root:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
Write-Host "Checking tools..." -ForegroundColor Cyan
foreach ($t in @("git", "py", "docker", "uv", "node", "allure")) {
  if (-not (Get-Command $t -ErrorAction SilentlyContinue)) { Write-Host "Missing: $t" -ForegroundColor Red; exit 1 }
}
py -3.13 --version
if (-not (Test-Path ".venv")) { py -3.13 -m venv .venv }
. .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
Write-Host "Pinning and installing dependencies..." -ForegroundColor Cyan
uv pip compile requirements/base.in -o requirements/base.txt
uv pip compile requirements/test.in -o requirements/test.txt
uv pip compile requirements/dev.in -o requirements/dev.txt
uv pip install -r requirements/test.txt -r requirements/dev.txt
python -m playwright install chromium firefox webkit
if (-not (Test-Path ".env")) { Copy-Item .env.example .env; Write-Host "Created .env - edit DJANGO_SECRET_KEY" -ForegroundColor Yellow }
pre-commit install
Write-Host "Setup complete. Next: scripts\start-infra.bat, then scripts\start-web.bat" -ForegroundColor Green
