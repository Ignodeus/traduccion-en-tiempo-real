@echo off
rem ============================================================================
rem  Instala el CONVERSOR de modelos de traduccion (solo una vez, con Internet).
rem  Crea .venv-conversor con PyTorch (CPU) y Transformers. Se usa unicamente para
rem  convertir los modelos OPUS-MT descargados al formato CTranslate2. La app no lo
rem  necesita para transcribir ni traducir. Puedes borrar .venv-conversor cuando
rem  tengas instalados todos los modelos de traduccion que quieras (unos 1,5 GB).
rem ============================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "VENV=%~dp0.venv-conversor"

echo.
echo  Se descargaran (unos 1 GB):
echo    - torch (CPU)  desde https://download.pytorch.org/whl/cpu   (licencia BSD-3-Clause)
echo    - transformers, ctranslate2, sentencepiece desde PyPI      (Apache-2.0 / MIT)
echo.
choice /c SN /m " Continuar (S/N)"
if errorlevel 2 exit /b 1

set "PY="
for %%V in (3.13 3.12 3.14) do (
  if not defined PY (
    py -V:%%V -c "import sys" >nul 2>&1 && set "PY=py -V:%%V"
  )
)
if not defined PY (
  echo  No se encontro Python 3.12-3.14. Ejecuta primero:  py install 3.13
  pause
  exit /b 1
)

if not exist "%VENV%\Scripts\python.exe" (
  %PY% -m venv "%VENV%" || goto error
)
"%VENV%\Scripts\python.exe" -m pip install --upgrade pip || goto error
"%VENV%\Scripts\python.exe" -m pip install torch --index-url https://download.pytorch.org/whl/cpu || goto error
"%VENV%\Scripts\python.exe" -m pip install -r requirements-conversor.txt || goto error
for %%w in (ruedas\ctranslate2-4.9.2-*.whl) do (
  "%VENV%\Scripts\python.exe" -m pip install --force-reinstall --no-deps "%%w" || goto error
)
echo.
echo  Conversor instalado. Ya puedes descargar y convertir modelos de traduccion
echo  desde la ventana "Modelos..." de la aplicacion.
pause
exit /b 0

:error
echo  Error durante la instalacion del conversor.
pause
exit /b 1
