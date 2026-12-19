@echo off
echo Starting NyayamGPT...

start "NyayamGPT Backend" powershell -NoExit -Command "cd 'D:\NyayamGPT\backend'; .\venv\Scripts\Activate.ps1; python -m uvicorn app.main:app --reload --port 8000"

start "NyayamGPT Frontend" powershell -NoExit -Command "cd 'D:\NyayamGPT\frontend'; npm run dev"

echo Waiting 8 seconds for servers to start...
timeout /t 8 /nobreak >nul
start http://localhost:3000
echo Done! Do NOT close the Backend and Frontend windows while using the app.
pause