# Build Smart Titan Controls into dist\Smart Titan Controls\.
#
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
#
# Run from the repository root. Add -Installer to also compile the Inno Setup
# installer, which requires Inno Setup 6 to be installed.

[CmdletBinding()]
param(
    [switch]$Installer,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
Write-Host "Building from $root" -ForegroundColor Cyan

# --- preconditions ----------------------------------------------------------

if (-not (Test-Path "main.py")) {
    throw "Run this from the repository root (main.py not found)."
}

$pyinstaller = Get-Command pyinstaller -ErrorAction SilentlyContinue
if ($null -eq $pyinstaller) {
    throw "PyInstaller is not installed. Run: pip install pyinstaller"
}

# --- tests ------------------------------------------------------------------
# A build that ships a red test suite is worse than no build: the suite is what
# guards the architecture rules the packaged application still has to obey.

if (-not $SkipTests) {
    Write-Host "`nRunning tests…" -ForegroundColor Cyan
    python -m pytest tests/ -q
    if ($LASTEXITCODE -ne 0) { throw "Tests failed; build aborted." }
}

# --- clean ------------------------------------------------------------------

foreach ($stale in @("build", "dist")) {
    if (Test-Path $stale) {
        Write-Host "Removing $stale" -ForegroundColor DarkGray
        Remove-Item -Recurse -Force $stale
    }
}

# Compiled Python from the source tree must not end up inside the bundle.
Get-ChildItem -Path . -Filter "__pycache__" -Recurse -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notlike "*\.venv\*" } |
    ForEach-Object { Remove-Item -Recurse -Force $_.FullName }

# --- build ------------------------------------------------------------------

Write-Host "`nRunning PyInstaller…" -ForegroundColor Cyan
pyinstaller packaging\stc.spec --noconfirm --log-level WARN
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$output = Join-Path $root "dist\Smart Titan Controls"
if (-not (Test-Path (Join-Path $output "SmartTitanControls.exe"))) {
    throw "Build produced no executable."
}

# --- verify the bundle is complete ------------------------------------------
# PyInstaller happily produces a binary that cannot start. These are the three
# data trees that turn one into a working application.

foreach ($required in @("_internal\ui\Main.qml",
                        "_internal\assets\fonts\Inter-Regular.ttf",
                        "_internal\stc\db\migrations")) {
    if (-not (Test-Path (Join-Path $output $required))) {
        throw "Bundle is missing $required"
    }
}

$sizeMb = [math]::Round(((Get-ChildItem $output -Recurse -File |
    Measure-Object -Property Length -Sum).Sum / 1MB), 1)
Write-Host "`nBuilt: $output ($sizeMb MB)" -ForegroundColor Green

# --- installer --------------------------------------------------------------

if ($Installer) {
    $iscc = Get-Command iscc -ErrorAction SilentlyContinue
    if ($null -eq $iscc) {
        $candidate = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
        if (Test-Path $candidate) {
            $iscc = $candidate
        } else {
            throw "Inno Setup 6 not found. Install it, or omit -Installer."
        }
    }

    Write-Host "`nCompiling installer…" -ForegroundColor Cyan
    & $iscc "packaging\installer.iss"
    if ($LASTEXITCODE -ne 0) { throw "Installer compilation failed." }
    Write-Host "Installer written to dist\installer\" -ForegroundColor Green
}

Write-Host "`nDone." -ForegroundColor Green
