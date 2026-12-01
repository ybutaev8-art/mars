$startupDir = [Environment]::GetFolderPath("Startup")
$shortcutPath = Join-Path $startupDir "MarsPosBot.lnk"

$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($shortcutPath)
$shortcut.TargetPath = "wscript.exe"
$shortcut.Arguments = "$HOME\Documents\mars_pos_bot\start_bot_background.vbs"
$shortcut.WorkingDirectory = "$HOME\Documents\mars_pos_bot"
$shortcut.WindowStyle = 7
$shortcut.Description = "MARS POS Telegram Boti (Fon rejimida avtostart)"
$shortcut.Save()

Write-Host "Startup shortcut created successfully: $shortcutPath"
