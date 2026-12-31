# Mo2RemoteSync

Universal Mod Organizer 2 (MO2) Cloud Sync plugin + SteamOS FIFO AWS bridge.

## Install

### Linux / Steam Deck
```bash
curl -fsSL https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main/install.sh | bash -s -- "/home/deck/Games/The Midnight Ride" "cloudpc"
```

### Windows (PowerShell)
```powershell
irm https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main/install.ps1 | iex
```
Or with a custom MO2 path:
```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main/install.ps1))) -MO2Root "C:\Path\To\MO2"
```
