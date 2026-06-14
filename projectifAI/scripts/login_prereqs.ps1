param(
    [switch]$UseDeviceCode,
    [switch]$IncludeAtk
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "refresh_path.ps1") | Out-Null

Write-Output "Step 1: Azure login"
if ($UseDeviceCode) {
    Write-Output "Using Azure device-code login. This avoids the Windows native broker path."
    az login --use-device-code
} else {
    Write-Output "A browser window may open. Sign in with the Azure account/subscription used for Foundry IQ or hosting."
    az login
}

Write-Output "Step 2: Dev tunnel login"
Write-Output "A browser window may open. Sign in with the Microsoft account used for dev tunnels."
devtunnel user login

if ($IncludeAtk) {
    Write-Output "Step 3: Microsoft 365 Agents Toolkit auth"
    Write-Output "If this requests a USB security key or fails with platform_broker_error, skip ATK CLI auth and sign in through the VS Code Agents Toolkit UI instead."
    atk auth login m365

    Write-Output "Sign in to Azure for provisioning/deployment support."
    atk auth login azure

    Write-Output "Connected ATK accounts:"
    atk auth list
} else {
    Write-Output "Skipping ATK CLI auth. Use VS Code Agents Toolkit sign-in or manual app package upload for sideloading."
}

