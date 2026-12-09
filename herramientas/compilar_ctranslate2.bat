@echo off
rem ============================================================================
rem  Compila CTranslate2 SIN Intel MKL, SIN CUDA/cuDNN y SIN libiomp5 de Intel.
rem
rem  La rueda oficial de PyPI para Windows incluye Intel MKL, libiomp5md.dll (Intel)
rem  y cudnn64_9.dll (NVIDIA), que no son software libre. Este script genera una
rem  rueda equivalente solo con componentes libres:
rem    - CTranslate2 4.9.2 (MIT)     - oneDNN 3.1.1 (Apache-2.0), igual que la oficial
rem    - CMake (BSD-3), Ninja (Apache-2.0), pybind11 (BSD-3)
rem  El paralelismo usa el OpenMP del compilador (vcomp140.dll, biblioteca de
rem  ejecucion de Visual C++ que ya forma parte del sistema, como vcruntime140.dll
rem  que usa el propio Python).
rem
rem  Requisitos: Visual Studio (o Build Tools) con "Desarrollo para el escritorio
rem  con C++", Git y conexion a Internet SOLO durante la compilacion.
rem  Resultado: ruedas\ctranslate2-4.9.2-*.whl dentro del proyecto. La carpeta
rem  compilacion\ (fuentes y objetos intermedios) se puede borrar despues.
rem  Uso: herramientas\compilar_ctranslate2.bat
rem ============================================================================
setlocal EnableExtensions
set "PROY=%~dp0.."
set "TRABAJO=%~dp0..\compilacion"
set "CT2_TAG=v4.9.2"
set "CT2_COMMIT=270f605ba80d3c4dc5a73e6a40351420b3deab25"
set "DNNL_TAG=v3.1.1"
set "DNNL_COMMIT=64f6bcbcbab628e96f33a62c3e975f8535a7bde4"

set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSWHERE%" (echo [ERROR] No se encuentra Visual Studio. & exit /b 1)
for /f "usebackq delims=" %%i in (`call "%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSDIR=%%i"
if not defined VSDIR (echo [ERROR] Falta el compilador de C++ de Visual Studio. & exit /b 1)
call "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" >nul 2>nul || (echo [ERROR] vcvars64 & exit /b 1)
where rc.exe >nul 2>nul || (
  echo [ERROR] Falta el SDK de Windows ^(rc.exe, kernel32.lib^). Abre "Visual Studio Installer",
  echo         pulsa Modificar, marca "Desarrollo para el escritorio con C++" con el SDK de Windows 11 e instala.
  exit /b 1
)

if not exist "%TRABAJO%" mkdir "%TRABAJO%"
cd /d "%TRABAJO%" || exit /b 1
set "TRABAJO=%CD%"

echo === Herramientas de compilacion (entorno aparte)
if not exist venv\Scripts\python.exe "%PROY%\.venv\Scripts\python.exe" -m venv venv || exit /b 1
venv\Scripts\python.exe -m pip install -q --upgrade pip || exit /b 1
venv\Scripts\python.exe -m pip install -q "cmake>=3.27,<4" ninja "pybind11>=2.10" setuptools wheel || exit /b 1
set "PATH=%TRABAJO%\venv\Scripts;%PATH%"

echo === Fuentes
if not exist oneDNN git clone -q --depth 1 --branch %DNNL_TAG% https://github.com/uxlfoundation/oneDNN.git oneDNN || exit /b 1
for /f %%h in ('git -C oneDNN rev-parse HEAD') do if not "%%h"=="%DNNL_COMMIT%" (echo [ERROR] oneDNN no coincide con %DNNL_COMMIT% & exit /b 1)
if not exist CTranslate2 git clone -q --depth 1 --branch %CT2_TAG% https://github.com/OpenNMT/CTranslate2.git CTranslate2 || exit /b 1
for /f %%h in ('git -C CTranslate2 rev-parse HEAD') do if not "%%h"=="%CT2_COMMIT%" (echo [ERROR] CTranslate2 no coincide con %CT2_COMMIT% & exit /b 1)
git -C CTranslate2 submodule update -q --init --depth 1 third_party/spdlog third_party/cpu_features || exit /b 1

echo === oneDNN (estatico, solo inferencia)
cmake -S oneDNN -B oneDNN\build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="%TRABAJO%\dnnl" ^
  -DONEDNN_LIBRARY_TYPE=STATIC -DONEDNN_CPU_RUNTIME=OMP -DONEDNN_GPU_RUNTIME=NONE ^
  -DONEDNN_BUILD_EXAMPLES=OFF -DONEDNN_BUILD_TESTS=OFF -DONEDNN_BUILD_GRAPH=OFF ^
  -DONEDNN_ENABLE_WORKLOAD=INFERENCE -DONEDNN_ENABLE_PRIMITIVE="CONVOLUTION;REORDER" || exit /b 1
cmake --build oneDNN\build --target install || exit /b 1

echo === CTranslate2 (sin MKL, sin CUDA, OpenMP del compilador)
cmake -S CTranslate2 -B CTranslate2\build -G Ninja -DCMAKE_BUILD_TYPE=Release ^
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_INSTALL_PREFIX="%TRABAJO%\ct2" -DCMAKE_PREFIX_PATH="%TRABAJO%\dnnl" ^
  -DWITH_MKL=OFF -DWITH_DNNL=ON -DWITH_CUDA=OFF -DWITH_CUDNN=OFF -DOPENMP_RUNTIME=COMP ^
  -DBUILD_CLI=OFF -DBUILD_TESTS=OFF || exit /b 1
cmake --build CTranslate2\build --target install || exit /b 1

echo === Rueda de Python
copy /y "%TRABAJO%\ct2\bin\ctranslate2.dll" CTranslate2\python\ctranslate2\ >nul || exit /b 1
set "CTRANSLATE2_ROOT=%TRABAJO%\ct2"
rem setuptools aun no reconoce Visual Studio 2026: usa el compilador ya preparado por vcvars64
set DISTUTILS_USE_SDK=1
set MSSdk=1
if not exist "%PROY%\ruedas" mkdir "%PROY%\ruedas"
venv\Scripts\python.exe -m pip wheel --no-deps --no-build-isolation -w "%PROY%\ruedas" CTranslate2\python || exit /b 1
echo.
echo Listo. Instala la rueda con:
echo   .venv\Scripts\python -m pip install --force-reinstall --no-deps ruedas\ctranslate2-4.9.2-*.whl
exit /b 0
