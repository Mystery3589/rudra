# ==============================================================================
#  ⚡ Rudra Windows PowerShell Universal Installer
#  Installs Python (via winget if missing), Pipx, and Rudra CLI on Windows
# ==============================================================================

$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "  ██████╗ ██╗   ██╗██████╗ ██████╗  █████╗ " -ForegroundColor Cyan
Write-Host "  ██╔══██╗██║   ██║██╔══██╗██╔══██╗██╔══██╗" -ForegroundColor Cyan
Write-Host "  ██████╔╝██║   ██║██║  ██║██████╔╝███████║" -ForegroundColor Cyan
Write-Host "  ██╔══██╗██║   ██║██║  ██║██╔══██╗██╔══██║" -ForegroundColor Cyan
Write-Host "  ██║  ██║╚██████╔╝██████╔╝██║  ██║██║  ██║" -ForegroundColor Cyan
Write-Host "  ╚═╝  ╚═╝ ╚═════╝ ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝" -ForegroundColor Cyan
Write-Host "⚡ Rudra Windows Power Tools & OS Manager Installer" -ForegroundColor Green
Write-Host ""

# 1. Check Python
Write-Host "🔍 Checking Python environment..." -ForegroundColor Cyan
$python = Get-Command python.exe -ErrorAction SilentlyContinue

if (-not $python) {
    Write-Host "Python not found. Auto-installing Python 3.12 via Winget..." -ForegroundColor Yellow
    winget install --id Python.Python.3.12 --silent --accept-source-agreements --accept-package-agreements
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")
}

# 2. Install Pipx & Rudra
Write-Host "📦 Installing Pipx & Rudra CLI..." -ForegroundColor Cyan
python -m pip install --upgrade pip --quiet
python -m pip install --upgrade pipx --quiet
python -m pipx ensurepath

$repoUrl = "git+https://github.com/Mystery3589/rudra.git"
pipx install $repoUrl --force

# 3. Initialize Rudra Home
$rudraHome = Join-Path $env:USERPROFILE ".rudra"
New-Item -ItemType Directory -Path (Join-Path $rudraHome "plugins") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $rudraHome "projects") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $rudraHome "history") -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $rudraHome "backups") -Force | Out-Null

Write-Host ""
Write-Host "✓ Rudra installed successfully on Windows!" -ForegroundColor Green
Write-Host "─────────────────────────────────────────────────────────────" -ForegroundColor DarkGray
Write-Host "🚀 Quickstart Windows Commands:" -ForegroundColor White
Write-Host "  rudra win --help         - Windows Overlord & Debloat Suite" -ForegroundColor Cyan
Write-Host "  rudra driver doctor      - Hardware Driver Self-Healing Doctor" -ForegroundColor Cyan
Write-Host "  rudra driver auto        - Auto-Install Device Drivers" -ForegroundColor Cyan
Write-Host "  rudra win debloat        - Purge preinstalled UWP bloat" -ForegroundColor Cyan
Write-Host "  rudra win perf ultimate  - Unlock Ultimate Performance Plan" -ForegroundColor Cyan
Write-Host "─────────────────────────────────────────────────────────────" -ForegroundColor DarkGray
Write-Host "Note: Restart your terminal session to load the 'rudra' command onto PATH." -ForegroundColor Gray
Write-Host ""
