param(
    [string]$PackagePath = "dist/projectifAI-m365-appPackage.zip",
    [ValidateSet("Personal", "Shared")]
    [string]$Scope = "Personal"
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "refresh_path.ps1") | Out-Null

$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$package = Resolve-Path (Join-Path $root $PackagePath)

Write-Output "Sideloading package: $package"
Write-Output "Scope: $Scope"
Write-Output "If ATK opens a login prompt that asks for a USB security key, cancel and use the manual Teams upload fallback."

atk install --file-path $package --scope $Scope

