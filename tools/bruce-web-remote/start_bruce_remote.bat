@echo off
title Bruce ESP32-S3-GEEK Local Web Remote
echo Starting Bruce Local Web Remote on http://127.0.0.1:8765 ...
start "" /b cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8765"
python "%~dp0server.py" --host 127.0.0.1 --port 8765 --serial auto
pause
