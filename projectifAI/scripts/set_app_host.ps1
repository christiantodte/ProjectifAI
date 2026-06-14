param(
    [Parameter(Mandatory = $true)]
    [string]$BaseUrl
)

$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$openApiPath = Join-Path $root "appPackage/openapi.yaml"
$pluginPath = Join-Path $root "appPackage/projectifai-plugin.json"
$manifestPath = Join-Path $root "appPackage/manifest.json"

$normalized = $BaseUrl.TrimEnd("/")
$hostName = ([Uri]$normalized).Host

$openApi = Get-Content -LiteralPath $openApiPath -Raw
$openApi = $openApi -replace "https://projectifai\.example\.com", $normalized
$openApi = $openApi -replace "http://127\.0\.0\.1:8787", $normalized
Set-Content -LiteralPath $openApiPath -Value $openApi -Encoding UTF8

$plugin = Get-Content -LiteralPath $pluginPath -Raw | ConvertFrom-Json
$plugin.runtimes[0].spec.url = "$normalized/openapi.yaml"
$plugin | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $pluginPath -Encoding UTF8

$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$domains = @($manifest.validDomains | Where-Object { $_ -notin @("projectifai.example.com", "127.0.0.1", "localhost") })
$manifest.validDomains = @($domains + $hostName | Select-Object -Unique)
$manifest | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $manifestPath -Encoding UTF8

Write-Output "Configured app host: $normalized"

