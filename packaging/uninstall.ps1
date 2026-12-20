# Removes fitskit, its Start-menu shortcuts and its PATH entry. Your FITS files and projects are not touched.
$dest = Join-Path $env:LOCALAPPDATA "Programs\fitskit"
$menu = Join-Path ([Environment]::GetFolderPath("Programs")) "fitskit"
if (Test-Path $menu) { Remove-Item $menu -Recurse -Force }
# Remove only fitskit's PATH entry, keeping the others exactly as written (raw registry value)
$envKey = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("Environment", $true)
$userPath = [string]$envKey.GetValue("Path", "", [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
$parts = $userPath -split ";"
if ($parts -contains $dest) {
    $kept = $parts | Where-Object { $_ -ne $dest }
    $envKey.SetValue("Path", ($kept -join ";"), [Microsoft.Win32.RegistryValueKind]::ExpandString)
    [Environment]::SetEnvironmentVariable("FITSKIT_PATH_REFRESH", "1", "User")
    [Environment]::SetEnvironmentVariable("FITSKIT_PATH_REFRESH", $null, "User")
}
$envKey.Close()
Set-Location $env:TEMP
if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
Write-Host "fitskit has been removed. (Settings in $env:USERPROFILE\.fitskit are kept; delete that folder too if you like.)"
