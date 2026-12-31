param(
    [string]$MO2Root = "C:\Games\The Midnight Ride"
)
$ErrorActionPreference = "Stop"
$RepoRaw = "https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main"
$PluginsDir = Join-Path $MO2Root "plugins"

New-Item -ItemType Directory -Force -Path $PluginsDir | Out-Null
$OutFile = Join-Path $PluginsDir "mo2_cloud_sync.py"

Write-Host "Downloading MO2 plugin -> $OutFile"
curl.exe -fsSL "$RepoRaw/mo2_cloud_sync.py" -o $OutFile
Write-Host "Done. Restart MO2 and open Tools -> Simple Cloud Sync."
