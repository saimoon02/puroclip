@echo off
cd /d "%~dp0"
echo Iniciando PuroClip en http://127.0.0.1:8000 ...
python run.py --open
if errorlevel 1 (
    echo.
    echo [ERROR] No se pudo iniciar PuroClip. Verifica que Python 3.10+ y las dependencias esten instaladas.
    pause
)
