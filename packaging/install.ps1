# Installs fitskit for the current user (no admin rights needed) and adds Start-menu shortcuts.
# Right-click this file and choose "Run with PowerShell", from inside the unzipped fitskit folder.
$ErrorActionPreference = "Stop"
$src = $PSScriptRoot
$dest = Join-Path $env:LOCALAPPDATA "Programs\fitskit"
if (-not (Test-Path (Join-Path $src "fitskit.exe"))) { throw "Run this from the unzipped fitskit folder (fitskit.exe not found)." }

Write-Host "Installing fitskit to $dest ..."
if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item -Path (Join-Path $src "*") -Destination $dest -Recurse -Force

# Put fitskit on this user's PATH so 'fitskit' works in any new terminal.
# Read and write the raw registry value so entries like %USERPROFILE%\... stay as they are.
$envKey = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Environment", $true)
$userPath = [string]$envKey.GetValue("Path", "", [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
if (($userPath -split ";") -notcontains $dest) {
    $newPath = ($userPath.TrimEnd(";") + ";" + $dest).TrimStart(";")
    $envKey.SetValue("Path", $newPath, [Microsoft.Win32.RegistryValueKind]::ExpandString)
    # tell Windows the environment changed (new terminals then see the new PATH)
    [Environment]::SetEnvironmentVariable("FITSKIT_PATH_REFRESH", "1", "User")
    [Environment]::SetEnvironmentVariable("FITSKIT_PATH_REFRESH", $null, "User")
}
$envKey.Close()

$menu = Join-Path ([Environment]::GetFolderPath("Programs")) "fitskit"
New-Item -ItemType Directory -Force -Path $menu | Out-Null
$shell = New-Object -ComObject WScript.Shell
$docs = [Environment]::GetFolderPath("MyDocuments")

$s = $shell.CreateShortcut((Join-Path $menu "fitskit.lnk"))
$s.TargetPath = Join-Path $dest "fitskit-gui.exe"
$s.WorkingDirectory = $docs
$s.Description = "fitskit window app: look at, calibrate and measure FITS images"
$s.Save()

$s = $shell.CreateShortcut((Join-Path $menu "fitskit tutorial.lnk"))
$s.TargetPath = Join-Path $dest "fitskit-gui.exe"
$s.Arguments = "--tutorial"
$s.WorkingDirectory = $docs
$s.Description = "Step-by-step tutorial with practice data"
$s.Save()

$s = $shell.CreateShortcut((Join-Path $menu "fitskit terminal.lnk"))
$s.TargetPath = "powershell.exe"
$s.Arguments = "-NoExit -Command `"`$env:Path = '$dest;' + `$env:Path; Write-Host 'fitskit is ready. Try: fitskit --help   or   fitskit sample practice'`""
$s.WorkingDirectory = $docs
$s.Description = "A terminal where the fitskit command works"
$s.IconLocation = (Join-Path $dest "fitskit.exe") + ",0"  # the star icon
$s.Save()

$s = $shell.CreateShortcut((Join-Path $menu "Uninstall fitskit.lnk"))
$s.TargetPath = "powershell.exe"
$s.Arguments = "-ExecutionPolicy Bypass -File `"$dest\uninstall.ps1`""
$s.Save()

Write-Host "Done. Start menu > fitskit has: fitskit, fitskit tutorial, fitskit terminal, Uninstall fitskit."
Write-Host "Checking the installation (about 30 seconds)..."
& (Join-Path $dest "fitskit.exe") selftest --no-gui
