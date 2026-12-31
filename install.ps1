$ErrorActionPreference = "Stop"
$RepoRaw = "https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main"

# 1. Auto-detect ModOrganizer.exe in common roots / current dir
$MO2Root = $null
if (Test-Path (Join-Path (Get-Location) "ModOrganizer.exe")) {
    $MO2Root = (Get-Location).Path
} else {
    $SearchRoots = @("C:\Games", "D:\Games", "C:\Modding", "D:\Modding", "C:\MO2", "D:\MO2")
    foreach ($root in $SearchRoots) {
        if (Test-Path $root) {
            $hit = Get-ChildItem -Path $root -Filter "ModOrganizer.exe" -Recurse -Depth 2 -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($hit) { $MO2Root = $hit.DirectoryName; break }
        }
    }
}

# 2. Prompt if not auto-detected
if (-not $MO2Root) {
    $MO2Root = (Read-Host "Enter path to your MO2 folder (containing ModOrganizer.exe)").Trim().Trim('"')
}
if (-not (Test-Path (Join-Path $MO2Root "ModOrganizer.exe"))) {
    throw "ModOrganizer.exe not found in: $MO2Root"
}

$PluginsDir = Join-Path $MO2Root "plugins"
New-Item -ItemType Directory -Force -Path $PluginsDir | Out-Null
$OutFile = Join-Path $PluginsDir "mo2_cloud_sync.py"

Write-Host "Installing MO2 plugin -> $OutFile"
curl.exe -fsSL "$RepoRaw/mo2_cloud_sync.py" -o $OutFile
Write-Host "Done. Restart MO2 and open Tools -> Simple Cloud Sync."
