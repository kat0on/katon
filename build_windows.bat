@echo off
title Build Katon
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --windowed --onefile --name Katon --icon assets\katon.ico --add-data "assets;assets" katon.py
echo.
echo Build finished. Your app is in dist\Katon.exe
pause
