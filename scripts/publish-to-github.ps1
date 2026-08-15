# Publish cross-border-tx-fingerprint to GitHub.
# Usage: .\scripts\publish-to-github.ps1

$ErrorActionPreference = "Stop"
$git = "C:\Program Files\Git\bin\git.exe"
$gh = "C:\Program Files\GitHub CLI\gh.exe"

Set-Location $PSScriptRoot\..

function Ensure-GhAuth {
    & $gh auth status 2>$null
    if ($LASTEXITCODE -eq 0) {
        return
    }

    Write-Host ""
    Write-Host "GitHub login required. Opening browser..."
    Write-Host "If prompted, approve access and paste the one-time code shown below."
    Write-Host ""

    Start-Process "https://github.com/login/device"
    & $gh auth login --hostname github.com --git-protocol https --web

    & $gh auth status
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub authentication failed. Run: gh auth login --web"
    }
}

Ensure-GhAuth

$remoteUrl = & $git remote get-url origin 2>$null
if (-not $remoteUrl) {
    Write-Host "Creating GitHub repository..."
    & $gh repo create cross-border-tx-fingerprint `
        --public `
        --source=. `
        --remote=origin `
        --description "Transaction fingerprint service with autopass for repeat corridors"
}

Write-Host "Pushing to GitHub..."
& $git push -u origin main

Write-Host ""
Write-Host "Done. Repository URL:"
& $gh repo view --json url -q .url
