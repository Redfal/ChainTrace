@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo Failed to create the Python virtual environment.
        pause
        exit /b 1
    )
)

if not exist ".env" (
    copy /Y ".env.example" ".env" >nul
    echo Created .env from .env.example. Add GROQ_API_KEY before running a live pipeline.
)

start "AI Failure Forensics Backend" cmd /k "cd /d "%~dp0" && call .venv\Scripts\activate.bat && pip install -e ".[dev]" && uvicorn backend.app.main:app --reload"
start "AI Failure Forensics Frontend" cmd /k "cd /d "%~dp0frontend" && if not exist node_modules npm install && npm run dev"

echo.
echo Backend:  http://localhost:8000
echo Frontend: http://localhost:5173
echo.
echo Two terminal windows were opened.
endlocal
