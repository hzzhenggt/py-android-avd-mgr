@echo off
setlocal
cd /d "%~dp0"
set "MANAGER_PYTHON="
if defined PY_ANDROID_AVD_PYTHON set "MANAGER_PYTHON=%PY_ANDROID_AVD_PYTHON%"
if not defined MANAGER_PYTHON if exist "%~dp0.venv\Scripts\python.exe" set "MANAGER_PYTHON=%~dp0.venv\Scripts\python.exe"
if not defined MANAGER_PYTHON for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set "MANAGER_PYTHON=%%P"
if not defined MANAGER_PYTHON for /f "delims=" %%P in ('python -c "import sys; print(sys.executable)" 2^>nul') do set "MANAGER_PYTHON=%%P"
if not defined MANAGER_PYTHON (
  echo Python was not found. Install Python 3.10+ with Tkinter first.
  pause
  exit /b 1
)
"%MANAGER_PYTHON%" -c "import sys, tkinter; assert sys.version_info >= (3, 10), 'Python 3.10+ required'; from app_config import load_settings; load_settings()"
if errorlevel 1 (
  echo Startup check failed. See the error above and docs\DEPLOYMENT.md.
  pause
  exit /b 1
)
for %%P in ("%MANAGER_PYTHON%") do set "MANAGER_PYTHONW=%%~dpPpythonw.exe"
if exist "%MANAGER_PYTHONW%" (
  start "" "%MANAGER_PYTHONW%" "%~dp0emulator_manager.py"
) else (
  "%MANAGER_PYTHON%" "%~dp0emulator_manager.py"
  if errorlevel 1 pause
)
