# Builds the Windows release: dist\fitskit\ (fitskit.exe + fitskit-gui.exe) and dist\fitskit-windows-VERSION.zip.
# Run from the fitskit folder with the project's venv active:  .\packaging\build_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)." } }

pip install -e ".[installer]"; Check "pip install"
$version = (python -c "import fitskit; print(fitskit.__version__)").Trim(); Check "reading the version"
if (Test-Path dist\fitskit) {
    Get-ChildItem dist\fitskit -Recurse -Force | ForEach-Object { $_.Attributes = 'Normal' }  # clear read-only flags
    Remove-Item dist\fitskit -Recurse -Force
}
# An account is required to use fitskit, so the build must carry the Firebase project key
# (see "Accounts" in RELEASING.md). Save it as packaging\auth_config.json; it is copied to
# src\fitskit\auth_config.json (also used when running from source).
if (Test-Path packaging\auth_config.json) { Copy-Item packaging\auth_config.json src\fitskit\auth_config.json -Force }
if (-not (Test-Path src\fitskit\auth_config.json)) {
    throw "No account settings: save packaging\auth_config.json first (RELEASING.md, 'Accounts')."
}
pyinstaller packaging\fitskit.spec --noconfirm --distpath dist --workpath build\pyinstaller; Check "PyInstaller"
$built = (& dist\fitskit\fitskit.exe --version).Trim()
if ($built -ne "fitskit $version") { throw "The built program says '$built', expected 'fitskit $version'." }
Copy-Item packaging\install.ps1, packaging\uninstall.ps1 dist\fitskit\
Copy-Item docs\USER_GUIDE.md dist\fitskit\
Write-Host "Self-test of the built program..."
& dist\fitskit\fitskit.exe selftest; Check "The built program's self-test"
$zip = "dist\fitskit-windows-$version.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path dist\fitskit -DestinationPath $zip
Write-Host "Built $zip"
