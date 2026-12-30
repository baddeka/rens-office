@echo off
rem Puts a "Rens Office" shortcut on the desktop. Run once; run again if this folder moves.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$desktop = [Environment]::GetFolderPath('Desktop'); $path = Join-Path $desktop 'Rens Office.lnk'; New-Item -ItemType File -Force -Path $path | Out-Null; $link = (New-Object -ComObject Shell.Application).NameSpace($desktop).ParseName('Rens Office.lnk').GetLink; $link.Path = (Join-Path (Get-Location) 'Rens Office.bat'); $link.WorkingDirectory = (Get-Location).Path; $link.Description = 'Rens Office'; $link.Save(); Write-Host ('Shortcut created: ' + $path)"
if errorlevel 1 echo Could not create the shortcut.
pause
