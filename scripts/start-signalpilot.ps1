# Starts SignalCopilot backend (serving the built React frontend on http://0.0.0.0:8000)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$PythonExe = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    Write-Error "Virtualenv no encontrado en $PythonExe"
}

if (-not (Test-Path (Join-Path $FrontendDir "dist\index.html"))) {
    Write-Host "Compilando frontend por primera vez..." -ForegroundColor Yellow
    Push-Location $FrontendDir
    npm run build
    Pop-Location
}

Write-Host ""
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host "  SignalCopilot — PLC Commissioning & I/O Check  " -ForegroundColor Cyan
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host "Local:   http://127.0.0.1:8000" -ForegroundColor Green

$LanIps = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    Select-Object -ExpandProperty IPAddress -Unique

foreach ($ip in $LanIps) {
    Write-Host "Wi-Fi:   http://${ip}:8000" -ForegroundColor Yellow
}
Write-Host ""

Set-Location $BackendDir
& $PythonExe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
