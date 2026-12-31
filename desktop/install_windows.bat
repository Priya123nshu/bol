@echo off
title BOL - Windows Installer
cd /d "%~dp0\.."
set "BOL_DIR=%CD%"

echo ============================================
echo   Installing BOL (On-Device Voice Dictation)
echo ============================================
echo.

echo [1/4] Checking Python and Node.js...
where pythonw >nul 2>&1 || (echo ERROR: Python 3.10+ is required. Install from https://python.org & pause & exit /b 1)
where node >nul 2>&1 || (echo ERROR: Node.js 20+ is required. Install from https://nodejs.org & pause & exit /b 1)

echo [2/4] Installing pyperclip...
python -m pip install -q pyperclip

echo [3/4] Setting up auto-start background daemon...
powershell -NoProfile -Command "$pyw=(Get-Command pythonw).Source; Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'BOL' -Value ('\"' + $pyw + '\" \"%BOL_DIR%\desktop\tinyflow_daemon.py\"'); Start-Process -FilePath $pyw -ArgumentList '\"%BOL_DIR%\desktop\tinyflow_daemon.py\"' -WorkingDirectory '%BOL_DIR%'"

echo [4/4] Creating BOL shortcut on your Desktop...
powershell -NoProfile -Command "$pyw=(Get-Command pythonw).Source; $d=[Environment]::GetFolderPath('Desktop'); $ws=New-Object -ComObject WScript.Shell; $s=$ws.CreateShortcut((Join-Path $d 'BOL.lnk')); $s.TargetPath=$pyw; $s.Arguments='\"%BOL_DIR%\desktop\tinyflow_history.py\"'; $s.WorkingDirectory='%BOL_DIR%'; $s.IconLocation='%BOL_DIR%\desktop\bol.ico'; $s.Description='BOL — On-Device Voice Studio'; $s.Save()"

echo.
echo Done! BOL is now running in the background and will auto-start on login.
echo - Hold Caps Lock anywhere to speak and release to paste
echo - Double-tap Caps Lock for hands-free recording (tap once to stop)
echo - Click the floating BOL mic button on screen or press Ctrl+Shift+B to show/hide it
echo - Double-click the BOL icon on your Desktop for History, Insights, and AI Summary
echo.
pause
