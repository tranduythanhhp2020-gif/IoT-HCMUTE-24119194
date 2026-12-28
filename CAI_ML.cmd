@echo off
setlocal
cd /d "%~dp0"
call MOI_TRUONG.cmd
if errorlevel 1 goto fail
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto fail
exit /b 0
:fail
echo Kiem tra Python 3.12 x64, ket noi Internet va thong bao tren.
pause
exit /b 1
