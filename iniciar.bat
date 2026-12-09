@echo off
rem ============================================================================
rem  Traduccion en tiempo real - crea el entorno (solo la primera vez) e inicia la app
rem  Despues de la primera instalacion NO usa Internet.
rem ============================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "VENV=%~dp0.venv"
set "MARCA=%VENV%\instalado.txt"

if exist "%MARCA%" goto iniciar

echo.
echo  Primera instalacion
echo  -------------------
echo  Se creara un entorno de Python en la carpeta .venv y se descargaran
echo  las bibliotecas de requirements.txt desde PyPI (unos 400 MB):
echo    faster-whisper, ctranslate2, sentencepiece, SoundCard, numpy, PySide6-Essentials
echo  y sus dependencias. Necesita Internet SOLO esta vez.
echo.
choice /c SN /m " Continuar (S/N)"
if errorlevel 2 exit /b 1

rem --- Buscar un Python compatible (3.13, 3.12 o 3.14) ---------------------------
set "PY="
for %%V in (3.13 3.12 3.14) do (
  if not defined PY (
    py -V:%%V -c "import sys" >nul 2>&1 && set "PY=py -V:%%V"
  )
)
if not defined PY (
  for %%V in (3.13 3.12 3.14) do (
    if not defined PY (
      py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
    )
  )
)
if not defined PY (
  echo.
  echo  No se encontro Python 3.12, 3.13 o 3.14.
  echo  Algunas bibliotecas aun no tienen version para Python 3.15.
  echo  Instala Python 3.13 con uno de estos metodos y vuelve a ejecutar este archivo:
  echo    - En una consola:  py install 3.13
  echo    - O desde https://www.python.org/downloads/windows/
  echo.
  pause
  exit /b 1
)
echo  Usando: %PY%

if not exist "%VENV%\Scripts\python.exe" (
  %PY% -m venv "%VENV%" || goto error
)
"%VENV%\Scripts\python.exe" -m pip install --upgrade pip || goto error
"%VENV%\Scripts\python.exe" -m pip install -r requirements.txt || goto error
rem La rueda de ctranslate2 de PyPI incluye Intel MKL/libiomp5/cuDNN (no libres).
rem Si existe la rueda compilada sin ellos (herramientas\compilar_ctranslate2.bat), se usa esa.
for %%w in (ruedas\ctranslate2-4.9.2-*.whl) do (
  echo  Instalando ctranslate2 compilado sin componentes no libres: %%~nxw
  "%VENV%\Scripts\python.exe" -m pip install --force-reinstall --no-deps "%%w" || goto error
)
echo instalado > "%MARCA%"
echo.
echo  Instalacion completada.
echo  Siguiente paso (con Internet): abre la app, desactiva "Modo sin conexion"
echo  y descarga los modelos en "Modelos...". Para traducir hace falta ademas
echo  ejecutar una vez instalar_conversor.bat.
echo.

:iniciar
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
set HF_HUB_DISABLE_TELEMETRY=1
echo  Iniciando la aplicacion... (no cierres esta ventana: muestra errores si los hay)
"%VENV%\Scripts\python.exe" -m app
if errorlevel 1 (
  echo.
  echo  La aplicacion termino con un error. Revisa el mensaje de arriba.
  pause
)
exit /b 0

:error
echo.
echo  Error durante la instalacion. Comprueba la conexion a Internet y vuelve a intentarlo.
echo  Si el problema persiste, borra la carpeta .venv y ejecuta de nuevo este archivo.
pause
exit /b 1
