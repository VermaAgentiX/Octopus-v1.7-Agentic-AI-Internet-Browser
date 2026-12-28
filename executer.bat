@echo off
cd /d "%~dp0"

if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
) else if exist "modules\Scripts\activate.bat" (
    call "modules\Scripts\activate.bat"
)

python main.py %*
cmd /k
