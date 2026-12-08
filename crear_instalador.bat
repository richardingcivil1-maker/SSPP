@echo off
REM ======================================================================
REM  Crea el instalador SSPP-Setup-<version>.exe (asistente como el de SIGO)
REM  Requiere Inno Setup 6 (gratuito). Instalarlo una vez con:
REM      winget install -e --id JRSoftware.InnoSetup
REM  o desde https://jrsoftware.org/isdl.php
REM ======================================================================
cd /d "%~dp0"
call crear_exe.bat sinpausa
if errorlevel 1 (
  pause
  exit /b 1
)
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if "%ISCC%"=="" (
  echo.
  echo No se encontro Inno Setup 6. Instalalo una vez con:
  echo     winget install -e --id JRSoftware.InnoSetup
  echo y vuelve a ejecutar crear_instalador.bat
  pause
  exit /b 1
)
for /f "delims=" %%v in ('".venv\Scripts\python.exe" -c "import sspp; print(sspp.__version__)"') do set "VERSION=%%v"
echo Creando instalador de SSPP %VERSION%...
"%ISCC%" /DMyAppVersion=%VERSION% "SSPP.iss"
if errorlevel 1 (
  echo Hubo un error creando el instalador. Mandale una captura a Claude.
  pause
  exit /b 1
)
echo.
echo Listo. Instalador: instalador\SSPP-Setup-%VERSION%.exe
pause
