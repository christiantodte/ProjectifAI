$ErrorActionPreference = "Continue"

. (Join-Path $PSScriptRoot "refresh_path.ps1") | Out-Null

$commands = @(
    @{ Name = "python"; Args = @("--version") },
    @{ Name = "node"; Args = @("--version") },
    @{ Name = "npm"; Args = @("--version") },
    @{ Name = "az"; Args = @("--version") },
    @{ Name = "azd"; Args = @("version") },
    @{ Name = "devtunnel"; Args = @("--version") },
    @{ Name = "atk"; Args = @("--version") }
)

$results = foreach ($cmd in $commands) {
    $found = Get-Command $cmd.Name -ErrorAction SilentlyContinue
    if ($found) {
        $output = & $cmd.Name @($cmd.Args) 2>&1 | Select-Object -First 3
        [pscustomobject]@{
            tool = $cmd.Name
            ok = $true
            path = $found.Source
            version = ($output -join " ").Trim()
        }
    } else {
        [pscustomobject]@{
            tool = $cmd.Name
            ok = $false
            path = ""
            version = ""
        }
    }
}

$results | ConvertTo-Json -Depth 4

