@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" goto setup
if not exist ".venv\Lib\site-packages\pystray\__init__.py" goto setup
if not exist "models\chat.gguf" goto setup
if not exist ".venv\Lib\site-packages\moderngl\__init__.py" goto setup
if not exist ".venv\Lib\site-packages\kokoro_onnx\__init__.py" goto setup
if not exist "models\kokoro-v1.0.int8.onnx" goto setup
if not exist "models\michael.bin" goto setup
if not exist ".venv\Lib\site-packages\vosk\__init__.py" goto setup
if not exist "models\gtcrn_simple.onnx" goto setup
if not exist "models\vosk-model-small-en-us-0.15\am\final.mdl" goto setup
if not exist "models\sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01\tokens.txt" goto setup
if not exist "models\whisper\Release\whisper-cli.exe" goto setup
if not exist "models\ggml-small.en-q5_1.bin" goto setup
if not exist "models\ggml-silero-v6.2.0.bin" goto setup
if exist "models\runtime\llama-server.exe" goto launch
:setup
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
if errorlevel 1 (
    pause
    exit /b 1
)
:launch
start "" ".venv\Scripts\pythonw.exe" "%~dp0dex.py"
