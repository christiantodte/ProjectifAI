$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "refresh_path.ps1") | Out-Null

Write-Output "Starting Azure device-code login. This avoids Windows native broker / USB-key prompts."
az login --use-device-code

