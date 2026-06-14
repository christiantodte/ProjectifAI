param(
    [int]$Port = 8787,
    [string]$TunnelId = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "refresh_path.ps1") | Out-Null

if (-not (Get-Command devtunnel -ErrorAction SilentlyContinue)) {
    throw "devtunnel CLI is not available. Run scripts/check_dependencies.ps1 first."
}

Write-Output "Starting dev tunnel for local projectifAI action host on port $Port."
Write-Output "If prompted, sign in with the Microsoft account tied to your tenant."
Write-Output "Keep this terminal open while testing the Copilot app package."

if ($TunnelId) {
    devtunnel host $TunnelId -a -p $Port
} else {
    devtunnel host -a -p $Port
}

