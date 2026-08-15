# Publish cross-border-tx-fingerprint to GitHub
# Run from project root after: gh auth login

$ErrorActionPreference = "Stop"
$git = "C:\Program Files\Git\bin\git.exe"
$gh = "C:\Program Files\GitHub CLI\gh.exe"

Set-Location $PSScriptRoot\..

& $gh auth status
if ($LASTEXITCODE -ne 0) {
    Write-Host "Run: gh auth login --web"
    exit 1
}

$repoExists = & $gh repo view --json name -q .name 2>$null
if (-not $repoExists) {
    & $gh repo create cross-border-tx-fingerprint --public --source=. --remote=origin --description "Transaction fingerprint service with autopass for repeat corridors"
}

& $git push -u origin main
Write-Host "Done. Repository URL:"
& $gh repo view --json url -q .url
