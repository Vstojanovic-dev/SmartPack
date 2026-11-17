@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "SMARTPACK_GRPC_TARGET=127.0.0.1:50051"
set "PYTHON=%~dp0.venv\Scripts\python.exe"

if "%~1"=="--server" goto server
if "%~1"=="--app" goto app

if not exist "%PYTHON%" (
    echo Ustvarjanje Python okolja...
    py -3 -m venv ".venv"
    if errorlevel 1 goto failed
)

"%PYTHON%" -c "import grpc, grpc_tools, streamlit, pandas, requests, bs4, pydantic, httpx, google.genai; from portal.services import local_module; local_module('gRPC','client')" >nul 2>&1
if errorlevel 1 (
    echo Namescanje odvisnosti za vse vaje...
    "%PYTHON%" -m pip install -r "%~dp0requirements.txt"
    if errorlevel 1 goto failed
)

"%PYTHON%" -c "import grpc; c=grpc.insecure_channel('127.0.0.1:50051'); grpc.channel_ready_future(c).result(timeout=1); c.close()" >nul 2>&1
if not errorlevel 1 goto ready

echo Zaganjanje lokalnega gRPC streznika...
start "SmartPack - gRPC streznik" "%ComSpec%" /d /c ""%~f0" --server"
"%PYTHON%" -c "import grpc; c=grpc.insecure_channel('127.0.0.1:50051'); grpc.channel_ready_future(c).result(timeout=15); c.close()"
if errorlevel 1 goto failed

:ready
"%PYTHON%" -c "from portal.services import local_module; client=local_module('gRPC','client').PackingClient(timeout=5); client.get_categories(); client.close()" >nul 2>&1
if errorlevel 1 (
    echo Vrata 50051 zaseda druga storitev ali podatki gRPC niso dostopni.
    echo Preverite SmartPack gRPC streznik in Parser/data/packing_data.json.
    goto failed
)
echo gRPC je pripravljen. Zaganjanje skupnega SmartPack portala...
start "SmartPack - Portal" "%ComSpec%" /d /c ""%~f0" --app"
echo Za zaustavitev uporabite Ctrl+C v oknih aplikacije in streznika.
exit /b 0

:server
"%PYTHON%" "%~dp0gRPC\server.py" --demo-delay 0.15
if errorlevel 1 goto failed
exit /b 0

:app
"%PYTHON%" -m streamlit run "%~dp0app.py" --server.address 127.0.0.1 --server.headless false
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo Zagon ni uspel. Preverite zgornje sporocilo in namestitev Python.
pause
exit /b 1
