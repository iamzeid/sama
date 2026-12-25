@echo off
cd /d "%~dp0"
if not exist ".venv" (
    echo Creating Python virtual environment...
    python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -r requirements.txt
echo.
echo Starting LinguaSpeak at http://127.0.0.1:8000
uvicorn backend.main:app --reload --port 8000
