@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM ==========================================================================
REM  SAGA - Instalador del modelo Brain (Ruben - sin GPU)
REM  Doble clic aqui DESPUES de recibir el archivo brain-lora.zip
REM ==========================================================================

cd /d "%~dp0"

echo.
echo ==========================================================================
echo    SAGA :: Instalar modelo Brain entrenado
echo    Banco Serfinanza - Mayo 2026
echo ==========================================================================
echo.

set ZIP_FILE=
set INSTALL_DIR=backend\models\brain-lora

REM Si arrastraron un ZIP encima del .bat, ese es el archivo
if NOT "%~1"=="" set ZIP_FILE=%~1

REM Si no, buscar brain-lora.zip en Descargas o aqui
if "%ZIP_FILE%"=="" (
  if exist "brain-lora.zip" set ZIP_FILE=brain-lora.zip
)
if "%ZIP_FILE%"=="" (
  if exist "%USERPROFILE%\Downloads\brain-lora.zip" set ZIP_FILE=%USERPROFILE%\Downloads\brain-lora.zip
)
if "%ZIP_FILE%"=="" (
  echo No encontre brain-lora.zip automaticamente.
  echo.
  echo Opciones:
  echo   1. Pon el archivo brain-lora.zip en esta misma carpeta y vuelve a ejecutar
  echo   2. Arrastra el archivo brain-lora.zip sobre install_brain_model.bat
  echo   3. Escribe la ruta completa:
  set /p ZIP_FILE=  Ruta del ZIP:
)

if NOT exist "%ZIP_FILE%" (
  echo [ERROR] No existe el archivo: %ZIP_FILE%
  pause
  exit /b 1
)

echo [INFO] ZIP a instalar: %ZIP_FILE%
echo.

REM Si ya existia un modelo previo, lo respaldamos
if exist "%INSTALL_DIR%" (
  echo [INFO] Ya habia un modelo instalado. Lo respaldo en brain-lora.old.
  if exist "backend\models\brain-lora.old" rmdir /s /q "backend\models\brain-lora.old"
  rename "%INSTALL_DIR%" brain-lora.old
)

REM Crear carpeta destino
if not exist "backend\models" mkdir "backend\models"

REM Descomprimir con tar (incluido en Windows 10+) o powershell Expand-Archive
echo [INFO] Descomprimiendo en %INSTALL_DIR% ...
powershell -Command "Expand-Archive -LiteralPath '%ZIP_FILE%' -DestinationPath 'backend\models\' -Force"
if errorlevel 1 (
  echo [ERROR] Fallo descomprimir el ZIP.
  pause
  exit /b 1
)

REM Verificar que quedo bien
if NOT exist "%INSTALL_DIR%\adapter_config.json" (
  echo [WARN] No encontre adapter_config.json en %INSTALL_DIR%
  echo        Quizas el ZIP tiene una capa extra de carpeta. Reorganizando...
  REM intento mover si el contenido quedo en una subcarpeta
  for /d %%D in ("backend\models\*") do (
    if exist "%%D\adapter_config.json" (
      echo        Moviendo desde %%D
      xcopy /e /y /q "%%D\*" "%INSTALL_DIR%\" >nul
      rmdir /s /q "%%D"
    )
  )
)

if NOT exist "%INSTALL_DIR%\adapter_config.json" (
  echo [ERROR] El modelo no quedo bien instalado. Contenido de %INSTALL_DIR%:
  dir /b "%INSTALL_DIR%"
  pause
  exit /b 1
)

echo.
echo [OK] Modelo Brain instalado correctamente:
dir /b "%INSTALL_DIR%"

echo.
echo [INFO] Instalando librerias de inferencia (transformers + peft)...
where python >nul 2>&1
if errorlevel 1 (
  echo [WARN] Python no esta en PATH. Saltando instalacion de deps.
  echo        Si SAGA falla al cargar el modelo, instala manualmente:
  echo          pip install torch transformers peft accelerate sentencepiece
) else (
  python -m pip install --quiet torch transformers peft accelerate sentencepiece safetensors
)

echo.
echo ==========================================================================
echo    VERIFICANDO instalacion ...
echo ==========================================================================
python "backend\scripts\verify_brain_model.py"
set VERIFY_RC=%ERRORLEVEL%

echo.
echo ==========================================================================
if "%VERIFY_RC%"=="0" (
  echo    LISTO. Reinicia SAGA y veras en el log:
  echo.
  echo    INFO ^| saga ^| Brain provider activo: hf-lora
  echo.
  echo    El modelo entrenado quedo activo y funcional.
) else (
  echo    PROBLEMAS DETECTADOS. Lee los mensajes arriba.
  echo    El sistema SI funciona con fallback (reglas o Gemini),
  echo    pero no estaras usando el modelo entrenado.
)
echo    Detalle adicional: backend\models\brain-lora\INSTALL.md
echo ==========================================================================
echo.
pause
endlocal
