param(
    [string]$AppPackageDir = "appPackage",
    [string]$Output = "dist/projectifAI-m365-appPackage.zip"
)

$ErrorActionPreference = "Stop"

$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$source = Resolve-Path (Join-Path $root $AppPackageDir)
$target = Join-Path $root $Output
$targetDir = Split-Path -Parent $target

if (-not (Test-Path $targetDir)) {
    New-Item -ItemType Directory -Path $targetDir | Out-Null
}

if (Test-Path $target) {
    Remove-Item -LiteralPath $target -Force
}

$required = @("manifest.json", "declarativeAgent.json", "projectifai-plugin.json", "openapi.yaml", "color.png", "outline.png")
foreach ($file in $required) {
    $path = Join-Path $source $file
    if (-not (Test-Path $path)) {
        throw "Missing required app package file: $file"
    }
}

[System.Reflection.Assembly]::LoadWithPartialName("System.IO.Compression.FileSystem") | Out-Null
$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("projectifAI-appPackage-" + [System.Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tempDir | Out-Null
try {
    foreach ($item in Get-ChildItem -LiteralPath $source -Force) {
        $dest = Join-Path $tempDir $item.Name
        if ($item.PSIsContainer) {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Recurse -Force
        } else {
            Copy-Item -LiteralPath $item.FullName -Destination $dest -Force
        }
    }
    [System.IO.Compression.ZipFile]::CreateFromDirectory($tempDir, $target)
}
finally {
    if (Test-Path $tempDir) {
        Remove-Item -LiteralPath $tempDir -Recurse -Force
    }
}
Write-Output $target

