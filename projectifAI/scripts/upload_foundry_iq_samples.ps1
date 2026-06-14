param(
    [Parameter(Mandatory = $true)]
    [string]$StorageAccount,

    [string]$Container = "projectifAI-sample-corpus",

    [string]$SourcePath = "$PSScriptRoot\..\samples\foundry_iq_blob"
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
    & "$PSScriptRoot\refresh_path.ps1"
}

if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
    throw "Azure CLI was not found. Install Azure CLI or open a fresh terminal after installation."
}

$resolvedSource = Resolve-Path -LiteralPath $SourcePath

az storage container create `
    --account-name $StorageAccount `
    --name $Container `
    --auth-mode login `
    --output none

az storage blob upload-batch `
    --account-name $StorageAccount `
    --destination $Container `
    --source $resolvedSource `
    --auth-mode login `
    --overwrite true

Write-Host "Uploaded Foundry IQ sample corpus."
Write-Host "Storage account: $StorageAccount"
Write-Host "Container: $Container"
Write-Host "Source: $resolvedSource"


