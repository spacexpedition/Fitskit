# Builds the one-file Windows installer: fitskit-setup-VERSION.exe
#   .\packaging\build_installer.ps1 [-Out "D:\FIST\windows installer"] [-SkipBuild]
# Steps: PyInstaller build (build_windows.ps1) -> user manual -> Inno Setup.
# Needs Inno Setup 6 (free): winget install JRSoftware.InnoSetup
param([string]$Out = (Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) "windows installer"),
      [switch]$SkipBuild)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not [IO.Path]::IsPathRooted($Out)) { $Out = [IO.Path]::GetFullPath((Join-Path (Get-Location) $Out)) }
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)." } }

if (-not $SkipBuild) { & .\packaging\build_windows.ps1; Check "The program build" }
$version = (python -c "import fitskit; print(fitskit.__version__)").Trim(); Check "reading the version"

Write-Host "Building the user manual..."
python tools\build_manual.py; Check "The user manual"

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found. Install it with:  winget install JRSoftware.InnoSetup" }

New-Item -ItemType Directory -Force -Path $Out | Out-Null
& $iscc "/DAppVersion=$version" "/O$Out" packaging\installer\fitskit.iss; Check "Inno Setup"
$setup = Join-Path $Out "fitskit-setup-$version.exe"
Copy-Item docs\fitskit-user-manual.pdf $Out -ErrorAction SilentlyContinue
Write-Host ("Built {0} ({1:N0} MB)" -f $setup, ((Get-Item $setup).Length / 1MB))
