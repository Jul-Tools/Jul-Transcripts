@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
rem Reuse the dependency/model folders from the original transcribir.py when available.
if not exist "%~dp0.venv\Scripts\python.exe" if exist "%~dp0.dependencias-transcripcion\faster_whisper" set "PYTHONPATH=%~dp0.dependencias-transcripcion;%PYTHONPATH%"
if not exist "%~dp0.venv\Scripts\python.exe" if exist "%~dp0..\.dependencias-transcripcion\faster_whisper" set "PYTHONPATH=%~dp0..\.dependencias-transcripcion;%PYTHONPATH%"
if not defined HF_HOME if exist "%~dp0.modelos-transcripcion" set "HF_HOME=%~dp0.modelos-transcripcion"
if not defined HF_HOME if exist "%~dp0..\.modelos-transcripcion" set "HF_HOME=%~dp0..\.modelos-transcripcion"
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" bootstrap.py
) else (
    where python >nul 2>&1
    if errorlevel 1 (
        py -3 bootstrap.py
    ) else (
        python bootstrap.py
    )
)
if errorlevel 1 (
    echo.
    echo Jul-Transcripts could not start. Check Python and run Setup.cmd if needed.
    pause
    exit /b 1
)
