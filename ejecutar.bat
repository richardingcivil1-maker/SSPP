@echo off
REM ======================================================================
REM  Abre SSPP. La primera vez (y cuando cambian las librerias) instala lo
REM  necesario en la carpeta .venv
REM ======================================================================
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" goto revisar
echo Preparando SSPP por primera vez, espera 1 a 3 minutos...
REM Preferir Python 3.13 (probado con SSPP); si no esta, usar el que haya
py -3.13 -m venv .venv 2>NUL || py -m venv .venv 2>NUL || python -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo No se encontro Python. Instalalo con:  py install 3.13
  echo o desde python.org marcando "Add Python to PATH".
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --upgrade pip

:revisar
REM Instala/actualiza librerias si requirements.txt cambio desde la ultima vez
if not exist ".venv\req_instalado.txt" goto instalar
fc /b "requirements.txt" ".venv\req_instalado.txt" >NUL 2>NUL
if errorlevel 1 goto instalar
goto abrir

:instalar
echo Instalando / actualizando librerias de SSPP...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Hubo un error instalando las librerias. Revisa tu conexion a internet.
  pause
  exit /b 1
)
copy /y "requirements.txt" ".venv\req_instalado.txt" >NUL

:abrir
start "" ".venv\Scripts\pythonw.exe" -m sspp %*
