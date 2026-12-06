@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3, 11))"
  if not errorlevel 1 goto install
)
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 (
  py -3 -m venv .venv
  if not errorlevel 1 goto install
)
python -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 (
  python -m venv .venv
  if not errorlevel 1 goto install
)
echo Install Python 3.11 or newer from python.org, then try again.
pause
exit /b 1
:install
".venv\Scripts\python.exe" -m pip check >nul 2>&1
if errorlevel 1 goto dependencies
".venv\Scripts\python.exe" -c "import streamlit, pandas, openpyxl, xlrd, pytest" >nul 2>&1
if not errorlevel 1 goto launch
:dependencies
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
:launch
".venv\Scripts\python.exe" -m streamlit run app.py
if not errorlevel 1 exit /b 0
:failed
echo Startup failed. See the error above.
pause
exit /b 1
