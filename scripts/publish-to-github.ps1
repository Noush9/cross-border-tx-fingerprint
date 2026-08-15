# Publish cross-border-tx-fingerprint to GitHub.
# Usage: .\scripts\publish-to-github.ps1

$ErrorActionPreference = "Stop"
$git = "C:\Program Files\Git\bin\git.exe"
$gh = "C:\Program Files\GitHub CLI\gh.exe"

Set-Location $PSScriptRoot\..

function Test-GhAuth {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "SilentlyContinue"
    & $gh auth status 2>&1 | Out-Null
    $authenticated = $LASTEXITCODE -eq 0
    $ErrorActionPreference = $previous
    return $authenticated
}

function Ensure-GhAuth {
    if (Test-GhAuth) {
        Write-Host "GitHub CLI authenticated."
        return
    }

    Write-Host ""
    Write-Host "GitHub login required."
    Write-Host "A browser window will open. Complete login within 15 minutes."
    Write-Host ""

    Start-Process "https://github.com/login/device"

    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $gh auth login --hostname github.com --git-protocol https --web
    $ErrorActionPreference = $previous

    if (-not (Test-GhAuth)) {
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
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create GitHub repository."
    }
}

Write-Host "Pushing to GitHub..."
& $git push -u origin main
if ($LASTEXITCODE -ne 0) {
    throw "Failed to push to GitHub."
}

Write-Host ""
Write-Host "Done. Repository URL:"
& $gh repo view --json url -q .url
