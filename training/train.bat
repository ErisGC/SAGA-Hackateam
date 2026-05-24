@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM ==========================================================================
REM  SAGA - Entrenamiento del modelo Brain (Banco Serfinanza)
REM  Para Windows con GPU NVIDIA.
REM ==========================================================================

cd /d "%~dp0"

echo.
echo ==========================================================================
echo    SAGA  ::  Entrenamiento del modelo Brain
echo    Banco Serfinanza - Mayo 2026
echo ==========================================================================
echo.

REM --- 1. Verificar Python ---
where python >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python no esta instalado o no esta en PATH.
  echo         Descarga Python 3.10 o 3.11 desde https://www.python.org/downloads/
  echo         Durante la instalacion, marca "Add Python to PATH".
  pause
  exit /b 1
)

for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [OK] Python detectado: %PYVER%

REM --- 2. Crear venv si no existe ---
if not exist ".venv\Scripts\python.exe" (
  echo.
  echo [SETUP] Creando entorno virtual aislado en .venv\ ...
  python -m venv .venv
  if errorlevel 1 (
    echo [ERROR] No se pudo crear el venv. Intenta: python -m pip install --upgrade pip virtualenv
    pause
    exit /b 1
  )
) else (
  echo [OK] Entorno virtual ya existe.
)

REM --- 3. Activar venv ---
call ".venv\Scripts\activate.bat"

REM --- 4. Actualizar pip ---
echo.
echo [SETUP] Actualizando pip...
python -m pip install --quiet --upgrade pip wheel setuptools

REM --- 5. Verificar GPU + instalar PyTorch CUDA ---
echo.
echo [SETUP] Verificando GPU y dependencias...
python "scripts\00_setup.py"
if errorlevel 1 (
  echo [ERROR] Setup fallo. Revisa los mensajes arriba.
  pause
  exit /b 1
)

REM --- 6. Generar dataset ---
echo.
echo ==========================================================================
echo    PASO 1/4 :: Generando dataset sintetico (~2000 ejemplos)
echo ==========================================================================
python "scripts\01_dataset.py"
if errorlevel 1 ( pause & exit /b 1 )

REM --- 7. Entrenar ---
echo.
echo ==========================================================================
echo    PASO 2/4 :: Fine-tuning QLoRA  (30-90 min segun GPU, no cierres)
echo ==========================================================================
python "scripts\02_train.py"
if errorlevel 1 ( pause & exit /b 1 )

REM --- 8. Validar ---
echo.
echo ==========================================================================
echo    PASO 3/4 :: Validando modelo en set de holdout
echo ==========================================================================
python "scripts\03_validate.py"
if errorlevel 1 ( pause & exit /b 1 )

REM --- 9. Empaquetar ---
echo.
echo ==========================================================================
echo    PASO 4/4 :: Empaquetando modelo en ZIP
echo ==========================================================================
python "scripts\04_package.py"
if errorlevel 1 ( pause & exit /b 1 )

REM --- Final ---
echo.
echo ==========================================================================
echo    LISTO. Envia el archivo:
echo.
echo        %CD%\output\brain-lora.zip
echo.
echo    a quien te lo pidio. SAGA lo carga automaticamente.
echo ==========================================================================
echo.

REM Abrir la carpeta output en el Explorador
start "" "%CD%\output"

pause
endlocal
