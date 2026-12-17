<#
.SYNOPSIS
    Build the PDFHero Windows application bundle and (optionally) the installer.

.DESCRIPTION
    1. Packages the app with `flet pack` (PyInstaller, onedir) into dist\PDFHero.
    2. Compiles packaging\windows\installer.iss with Inno Setup (ISCC), producing
       dist\installer\PDFHero-<version>-windows-x64-setup.exe.

    Inno Setup 6 is required for the installer step.  Install it with
    `winget install JRSoftware.InnoSetup` or `choco install innosetup -y`.
    Pass -SkipInstaller to build only the app folder.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1
#>
param(
    [string]$Python = "python",
    [switch]$SkipInstaller,
    [switch]$SkipDeps
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

# --- Version from the package -------------------------------------------------
$InitFile = Join-Path $Root "pdfhero\__init__.py"
$Version = "1.0.0"
if (Test-Path $InitFile) {
    $content = Get-Content $InitFile -Raw
    if ($content -match '__version__\s*=\s*"([^"]+)"') { $Version = $Matches[1] }
}
$Parts = $Version.Split(".")
while ($Parts.Length -lt 4) { $Parts += "0" }
$FileVersion = ($Parts[0..3]) -join "."
Write-Host "Building PDFHero $Version (file version $FileVersion) with $Python"

# --- Dependencies ---------------------------------------------------------------
if (-not $SkipDeps) {
    Write-Step "Installing build dependencies"
    & $Python -m pip install --disable-pip-version-check -q -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
}

# --- Regenerate icons (keeps the .ico/.icns in sync with the generator) --------
Write-Step "Generating icon assets"
& $Python scripts\make_icon.py
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed" }

# --- Clean ----------------------------------------------------------------------
Write-Step "Cleaning previous build output"
foreach ($dir in @("build", "dist\PDFHero", "dist\installer")) {
    if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
}

# --- Package with flet pack -----------------------------------------------------
Write-Step "Packaging the desktop app with flet pack (PyInstaller onedir)"
$fletArgs = @(
    "-c", "from flet.cli import main; main()",
    "pack", "run.py",
    "--name", "PDFHero",
    "--onedir",
    "--icon", "pdfhero\assets\icon.ico",
    "--product-name", "PDFHero",
    "--file-description", "PDFHero - fast, private PDF viewer",
    "--product-version", $Version,
    "--file-version", $FileVersion,
    "--company-name", "PDFHero",
    "--copyright", "AGPL-3.0-or-later",
    "--add-data", "pdfhero/assets;pdfhero/assets",
    "-y"
)
& $Python @fletArgs
if ($LASTEXITCODE -ne 0) { throw "flet pack failed" }

$ExePath = Join-Path $Root "dist\PDFHero\PDFHero.exe"
if (-not (Test-Path $ExePath)) { throw "Build failed: $ExePath was not produced" }
Write-Host "App bundle ready: dist\PDFHero\PDFHero.exe"

# Documentation next to the app
Copy-Item "LICENSE" "dist\PDFHero\LICENSE.txt" -Force
if (Test-Path "README.md") { Copy-Item "README.md" "dist\PDFHero\README.md" -Force }

# --- Inno Setup installer -------------------------------------------------------
if ($SkipInstaller) {
    Write-Host "Skipping installer (-SkipInstaller)."
    exit 0
}

Write-Step "Locating Inno Setup compiler (ISCC.exe)"
$candidates = @()
$cmd = Get-Command "iscc" -ErrorAction SilentlyContinue
if ($cmd) { $candidates += $cmd.Source }
$candidates += @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles}\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
)
$Iscc = $candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $Iscc) {
    Write-Warning "Inno Setup 6 (ISCC.exe) was not found. Install it with 'winget install JRSoftware.InnoSetup' and re-run, or use -SkipInstaller."
    exit 2
}
Write-Host "Using Inno Setup: $Iscc"

Write-Step "Compiling the installer"
& $Iscc "/DMyAppVersion=$Version" (Join-Path $PSScriptRoot "installer.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed" }

$Installer = Join-Path $Root "dist\installer\PDFHero-$Version-windows-x64-setup.exe"
if (-not (Test-Path $Installer)) { throw "Installer was not produced at $Installer" }
$sizeMb = [math]::Round((Get-Item $Installer).Length / 1MB, 1)
Write-Host ""
Write-Host "Installer ready: $Installer ($sizeMb MB)" -ForegroundColor Green
