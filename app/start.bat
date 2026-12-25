@echo off
where pythonw >nul 2>nul && (start "" pythonw "%~dp0downloader.py" & exit /b)
where pyw >nul 2>nul && (start "" pyw "%~dp0downloader.py" & exit /b)
echo Python not found. Please run install.bat first.
pause
