$scriptDir = $PSScriptRoot
if (-not $scriptDir) { $scriptDir = "$HOME\Documents\mars_pos_bot" }

Write-Host "🔄 Bot qayta yuklanmoqda..." -ForegroundColor Cyan
& (Join-Path $scriptDir "stop_bot.ps1")
Start-Sleep -Seconds 2
& (Join-Path $scriptDir "start_bot.ps1")
