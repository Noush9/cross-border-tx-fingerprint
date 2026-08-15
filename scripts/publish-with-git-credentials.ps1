$ErrorActionPreference = "Stop"
$git = "C:\Program Files\Git\bin\git.exe"
$repoName = "cross-border-tx-fingerprint"
$owner = "Noush9"

Set-Location $PSScriptRoot\..

$credInput = "protocol=https`nhost=github.com`n`n"
$cred = $credInput | & $git credential fill
$token = ($cred | Where-Object { $_ -like 'password=*' }) -replace '^password=',''
$username = ($cred | Where-Object { $_ -like 'username=*' }) -replace '^username=',''

if (-not $token) {
    throw "No GitHub credentials found. Connect GitHub in Cursor or run: gh auth login --web"
}

$headers = @{
    Authorization = "Bearer $token"
    Accept        = "application/vnd.github+json"
    "X-GitHub-Api-Version" = "2022-11-28"
}

try {
    Invoke-RestMethod -Method Get -Uri "https://api.github.com/repos/$owner/$repoName" -Headers $headers | Out-Null
    Write-Host "Repository already exists."
}
catch {
    Write-Host "Creating repository..."
    $body = @{
        name        = $repoName
        description = "Transaction fingerprint service with autopass for repeat corridors"
        private     = $false
    } | ConvertTo-Json
    Invoke-RestMethod -Method Post -Uri "https://api.github.com/user/repos" -Headers $headers -Body $body -ContentType "application/json" | Out-Null
}

$prev = $ErrorActionPreference
$ErrorActionPreference = "SilentlyContinue"
$remote = & $git remote get-url origin 2>$null
$ErrorActionPreference = $prev
if (-not $remote) {
    & $git remote add origin "https://github.com/$owner/$repoName.git"
}

Write-Host "Pushing to GitHub..."
& $git push -u origin main

Write-Host ""
Write-Host "Done: https://github.com/$owner/$repoName"
