@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
echo Setting up Jul-Transcripts...
if not exist ".venv\Scripts\python.exe" (
    where python >nul 2>&1
    if errorlevel 1 (
        py -3 -m venv .venv
    ) else (
        python -m venv .venv
    )
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -e .
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import tkinter; from jul_transcripts.runtime import check_runtime; print(check_runtime())"
if errorlevel 1 goto failed
echo Setup complete. Double-click Launch.cmd to open Jul-Transcripts.
pause
exit /b 0
:failed
echo Setup failed. Check Python, network access and the error above.
pause
exit /b 1
