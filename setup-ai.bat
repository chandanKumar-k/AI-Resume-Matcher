@echo off
setlocal
cd /d "%~dp0"
set "OLLAMA_HOST=127.0.0.1:11434"
echo Matchlens - optional local AI
echo This downloads MiniLM and Qwen 2.5 1.5B using Ollama.
echo Internet is needed for setup. There is no API key.
echo For guided chat without the model downloads, run start.bat instead.
set "PATH=%LOCALAPPDATA%\Programs\Ollama;%PATH%"
where ollama.exe >nul 2>nul
if not errorlevel 1 goto check
echo Install Ollama from the official Windows page, then open Ollama.
echo https://ollama.com/download/windows
start "" "https://ollama.com/download/windows"
echo Return here AFTER setup finishes.
pause
where ollama.exe >nul 2>nul
if errorlevel 1 goto offline
:check
ollama list >nul 2>nul
if not errorlevel 1 goto pull
echo Open the Ollama app from the Windows Start menu, then return here.
pause
ollama list >nul 2>nul
if errorlevel 1 goto offline
:pull
echo Downloading the semantic matching model...
ollama pull all-minilm:l6-v2
if errorlevel 1 goto partial
echo Downloading the chat model...
ollama pull qwen2.5:1.5b
if errorlevel 1 goto partial
echo Model setup complete. Use start.bat on future runs.
goto launch
:offline
echo Ollama is unavailable. After installing it, reopen VS Code and rerun setup-ai.bat.
goto launch
:partial
echo Download interrupted. Run setup-ai.bat again later to finish.
:launch
echo Matchlens will use available local models and guided answers.
call start.bat
exit /b %errorlevel%
