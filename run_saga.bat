@echo off
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
set PYTHONUNBUFFERED=1
set TOKENIZERS_PARALLELISM=false
set BITSANDBYTES_NOWELCOME=1
cd /d "%~dp0backend"
"C:\Users\oswal\Downloads\training\training\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 > "%~dp0saga_log.txt" 2>&1
exit /b %ERRORLEVEL%
