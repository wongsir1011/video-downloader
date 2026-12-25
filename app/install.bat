@echo off
echo This installs Python 3.12, yt-dlp, FFmpeg and Deno using winget.
echo.
where winget >nul 2>nul || (echo winget not found. Install "App Installer" from Microsoft Store first. & pause & exit /b 1)
where pythonw >nul 2>nul || winget install --id Python.Python.3.12 -e --source winget
where yt-dlp >nul 2>nul || winget install --id yt-dlp.yt-dlp -e --source winget
echo.
echo Finished. Check for errors above, close this window, then open start.bat.
pause
