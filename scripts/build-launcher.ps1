# Compiles scripts/launcher/SignalCopilotLauncher.cs into SignalCopilot.exe in the repo root
# Uses the built-in Windows .NET Framework 4.x C# compiler (no external SDK required).
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$SrcCs = Join-Path $PSScriptRoot "launcher\SignalCopilotLauncher.cs"
$OutExe = Join-Path $Root "SignalCopilot.exe"
$CscExe = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"

if (-not (Test-Path $CscExe)) {
    Write-Error "No se encontró el compilador C# de Windows en $CscExe"
}

if (-not (Test-Path $SrcCs)) {
    Write-Error "No se encontró el archivo fuente en $SrcCs"
}

Write-Host "Compilando SignalCopilot.exe..." -ForegroundColor Cyan
& $CscExe /nologo /optimize+ /target:exe /out:"$OutExe" "$SrcCs"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Falló la compilación de SignalCopilot.exe (código $LASTEXITCODE)"
}

$Info = Get-Item $OutExe
Write-Host ("OK: {0} ({1:N0} bytes)" -f $Info.FullName, $Info.Length) -ForegroundColor Green
