# Mo2RemoteSync

Universal Mod Organizer 2 (MO2) Cloud Sync plugin + SteamOS FIFO AWS bridge.

## Requirements

- **AWS Account** with an S3 bucket (or create one from the plugin UI).
- **Credentials:**
  - **Windows:** Static IAM Access Key & Secret Key (with S3 read/write permissions) entered in the MO2 plugin UI or set via  /  environment variables.
  - **Linux / Steam Deck:** Existing AWS CLI profile in  (supports IAM Roles Anywhere  via the FIFO bridge — no static keys required).

## Install

### Linux / Steam Deck
```bash
curl -fsSL https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main/install.sh | bash -s -- "/path/to/MO2" "cloudpc"
```

### Windows (PowerShell)
```powershell
irm https://raw.githubusercontent.com/BlakeASmith/Mo2RemoteSync/main/install.ps1 | iex
```
*(Auto-detects your MO2 folder or prompts for it.)*
