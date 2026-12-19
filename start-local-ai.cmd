@echo off
setlocal
cd /d "%~dp0"
echo Qwen3 local inference is retired. Starting the model configured in .env.
call "%~dp0start.cmd"
