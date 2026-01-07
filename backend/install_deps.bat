@echo off
echo Deactivating and recreating virtual environment...
call venv\Scripts\deactivate.bat 2>nul
rmdir /s /q venv
python -m venv venv
call venv\Scripts\activate.bat
echo.
echo Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Installation complete! Now run: python main.py
