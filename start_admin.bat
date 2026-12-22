@echo off
powershell -NoProfile -Command "Start-Process -FilePath '%~dp0start.bat' -Verb RunAs"
