@echo off
if exist ".venv\Scripts\python.exe" goto ready
py -3.12 -m venv .venv
if errorlevel 1 python -m venv .venv
if errorlevel 1 exit /b 1
:ready
set "PATH=%CD%\.venv\Scripts;%PATH%"
python -c "import PyQt6.QtSvg, pyqtgraph, numpy" 2>nul
if errorlevel 1 python -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
exit /b 0
