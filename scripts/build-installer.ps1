# Builds SignalCopilot.exe, release\SignalCopilot-win64.zip, and release\SignalCopilot-Setup-<version>.exe
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$ReleaseDir = Join-Path $Root "release"
$StageDir = Join-Path $ReleaseDir "stage"
$ZipPath = Join-Path $ReleaseDir "SignalCopilot-win64.zip"
$Version = (Get-Content (Join-Path $Root "frontend\package.json") -Raw | ConvertFrom-Json).version
if (-not $Version) {
    Write-Error "No se pudo leer la versión de frontend\package.json"
}
$SetupExe = Join-Path $ReleaseDir "SignalCopilot-Setup-$Version.exe"
$SetupCs = Join-Path $PSScriptRoot "installer\SignalCopilotSetup.cs"
$IconPath = Join-Path $Root "assets\signalcopilot.ico"
$CscExe = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"

if (-not (Test-Path $CscExe)) {
    Write-Error "No se encontró csc.exe en $CscExe"
}

Write-Host "1/4 Compilando SignalCopilot.exe..." -ForegroundColor Cyan
& (Join-Path $PSScriptRoot "build-launcher.ps1")

Write-Host "2/4 Compilando frontend (npm run build)..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "frontend")
npm run build
if ($LASTEXITCODE -ne 0) { Pop-Location; Write-Error "Falló npm run build" }
Pop-Location

Write-Host "3/4 Empaquetando SignalCopilot-win64.zip..." -ForegroundColor Cyan
if (Test-Path $ReleaseDir) { Remove-Item -Recurse -Force $ReleaseDir }
New-Item -ItemType Directory -Force -Path $StageDir | Out-Null

$CopyDirs = @(
    @("backend\app", "backend\app"),
    @("backend\samples", "backend\samples"),
    @("frontend\dist", "frontend\dist"),
    @("assets", "assets"),
    @("scripts", "scripts"),
    @("docs", "docs")
)
foreach ($pair in $CopyDirs) {
    $src = Join-Path $Root $pair[0]
    $dst = Join-Path $StageDir $pair[1]
    if (Test-Path $src) {
        New-Item -ItemType Directory -Force -Path $dst | Out-Null
        Copy-Item -Path (Join-Path $src "*") -Destination $dst -Recurse -Force
    }
}
# Kaizen presentation and assets are local-only: never include them in the package.
$kaizenStage = Join-Path $StageDir "docs\kaizen"
if (Test-Path $kaizenStage) { Remove-Item -Recurse -Force $kaizenStage }

# Clean any __pycache__ inside stage
Get-ChildItem -Path $StageDir -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

foreach ($f in @("backend\requirements.txt", "backend\pyproject.toml", "SignalCopilot.exe", "README.md", "CHANGELOG.md", "LICENSE", "ATTRIBUTION.md", "THIRD-PARTY-NOTICES.md")) {
    $src = Join-Path $Root $f
    $dst = Join-Path $StageDir $f
    if (Test-Path $src) {
        $parent = Split-Path -Parent $dst
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
        Copy-Item -Path $src -Destination $dst -Force
    }
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $StageDir,
    $ZipPath,
    [System.IO.Compression.CompressionLevel]::Optimal,
    $false
)
Remove-Item -Recurse -Force $StageDir

Write-Host "4/4 Compilando instalador GUI SignalCopilot-Setup-$Version.exe..." -ForegroundColor Cyan
# Keep the installer UI's displayed version in sync with frontend\package.json
$VersionCs = Join-Path $env:TEMP ("SignalCopilotSetupVersion-" + [guid]::NewGuid().ToString("N") + ".cs")
$EscapedVersion = $Version.Replace("\", "\\").Replace('"', '\"')
Set-Content -Path $VersionCs -Encoding UTF8 -Value @"
namespace SignalCopilotSetup
{
    internal static class AppVersion
    {
        public const string Value = "$EscapedVersion";
    }
}
"@
$SetupArgs = @(
    "/nologo",
    "/optimize+",
    "/target:winexe",
    "/r:System.Windows.Forms.dll",
    "/r:System.Drawing.dll",
    "/r:System.IO.Compression.FileSystem.dll",
    "/r:System.Web.Extensions.dll",
    "/r:Microsoft.CSharp.dll",
    "/out:$SetupExe"
)
if (Test-Path $IconPath) {
    $SetupArgs += "/win32icon:$IconPath"
}
# Embed the app logo for the Modern UI sidebar
$LogoPath = Join-Path $Root "assets\signalcopilot-256.png"
if (Test-Path $LogoPath) {
    $SetupArgs += "/resource:$LogoPath,SignalCopilot.logo.png"
}
# Embed the full package so SignalCopilot-Setup-<version>.exe is a single offline installer
if (Test-Path $ZipPath) {
    $SetupArgs += "/resource:$ZipPath,SignalCopilot.package.zip"
}
$SetupArgs += "/codepage:65001"
$SetupArgs += $VersionCs
$SetupArgs += $SetupCs
try {
    & $CscExe @SetupArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Falló la compilación de SignalCopilot-Setup-$Version.exe (código $LASTEXITCODE)"
    }
} finally {
    Remove-Item -Force $VersionCs -ErrorAction SilentlyContinue
}

Write-Host ""
Write-Host "Artefactos generados en release\:" -ForegroundColor Green
Get-ChildItem $ReleaseDir | ForEach-Object {
    Write-Host ("  - {0} ({1:N0} bytes)" -f $_.Name, $_.Length) -ForegroundColor Green
}
