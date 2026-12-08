@echo off
REM ======================================================================
REM  Crea SSPP.exe para otros computadores (no necesitan Python)
REM  Resultado: carpeta dist\SSPP (dentro esta SSPP.exe) y SSPP-portable.zip
REM  Uso:  crear_exe.bat          (normal)
REM        crear_exe.bat sinpausa (lo usa crear_instalador.bat)
REM ======================================================================
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Primero ejecuta "ejecutar.bat" una vez para preparar Python.
  if not "%1"=="sinpausa" pause
  exit /b 1
)
echo [1/4] Revisando librerias y PyInstaller...
".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt pyinstaller
echo [2/4] Creando SSPP.exe (tarda 1 a 3 minutos)...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --name SSPP ^
  --icon "sspp\recursos\sspp.ico" ^
  --add-data "sspp\recursos;sspp\recursos" ^
  --collect-data docx --collect-all pypdfium2 --collect-all pypdfium2_raw ^
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtQuick --exclude-module PySide6.QtPdf ^
  --exclude-module tkinter --log-level WARN lanzador.py
if errorlevel 1 (
  echo Hubo un error creando el .exe. Mandale una captura a Claude.
  if not "%1"=="sinpausa" pause
  exit /b 1
)
echo [3/4] Quitando archivos que SSPP no usa...
if exist "dist\SSPP\_internal\PySide6\translations" rmdir /s /q "dist\SSPP\_internal\PySide6\translations"
if exist "dist\SSPP\_internal\PySide6\opengl32sw.dll" del /q "dist\SSPP\_internal\PySide6\opengl32sw.dll"
echo [4/4] Comprimiendo SSPP-portable.zip...
if exist "SSPP-portable.zip" del /q "SSPP-portable.zip"
powershell -NoProfile -Command "Compress-Archive -Path 'dist\SSPP' -DestinationPath 'SSPP-portable.zip'"
echo.
echo Listo. Programa: dist\SSPP\SSPP.exe
if not "%1"=="sinpausa" pause
