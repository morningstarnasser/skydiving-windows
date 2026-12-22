@echo off
rem Startet Iris ohne Konsolenfenster. Fehlende Pakete werden einmalig installiert.
cd /d "%~dp0"
python -c "import PySide6, PIL, numpy, sounddevice, speech_recognition, win32com, mem0" 2>nul || python -m pip install --quiet -r requirements.txt
start "" pythonw iris_pc.py %*
