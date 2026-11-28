@echo off
setlocal
cd /d "%~dp0"
title Video Factory
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

if exist ".venv\Scripts\python.exe" goto :have_env

rem --- Find a Python that really runs. Windows ships a fake "python" that only points to the Microsoft Store,
rem --- so every candidate is tested by running it. VF_NO_SYSTEM_PYTHON=1 skips this (used by the tests).
set "PY="
if defined VF_NO_SYSTEM_PYTHON goto :make_env
for %%V in (3.12 3.13 3.11 3.10) do if not defined PY ( py -%%V -c "" >nul 2>nul && set "PY=py -%%V" )
if not defined PY ( py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=py -3" )
if not defined PY ( python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && set "PY=python" )

:make_env
if defined PY (
  echo Tao moi truong Python lan dau...
  %PY% -m venv .venv
)
if exist ".venv\Scripts\python.exe" goto :have_env

rem --- No usable Python on this machine: fetch a private Python 3.12 for the app (nothing is installed system-wide).
echo May chua co Python dung duoc. Dang tai Python 3.12 rieng cho chuong trinh ^(khong cai gi vao may^)...
if exist ".venv" rmdir /s /q ".venv"
if not exist "tools\uv\uv.exe" powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; New-Item -ItemType Directory -Force 'tools\uv' | Out-Null; $z=Join-Path $env:TEMP ('vf_uv_'+[guid]::NewGuid().ToString('N')+'.zip'); Invoke-WebRequest -UseBasicParsing 'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip' -OutFile $z; Add-Type -AssemblyName System.IO.Compression.FileSystem; $d=$z+'.dir'; [System.IO.Compression.ZipFile]::ExtractToDirectory($z,$d); $exe=Get-ChildItem -LiteralPath $d -Recurse -Filter uv.exe | Select-Object -First 1; Copy-Item -LiteralPath $exe.FullName -Destination 'tools\uv\uv.exe' -Force; Remove-Item -LiteralPath $z -Force; Remove-Item -LiteralPath $d -Recurse -Force"
if exist "tools\uv\uv.exe" "tools\uv\uv.exe" venv --seed --managed-python --python 3.12 .venv
if exist ".venv\Scripts\python.exe" goto :have_env

echo.
echo [!] Khong tao duoc moi truong Python.
echo     Kiem tra ket noi mang roi chay lai run.bat.
echo     Neu van loi: cai Python 3.12 tai https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^) roi chay lai.
pause
exit /b 1

:have_env
fc /b requirements.txt ".venv\requirements.installed" >nul 2>nul
if errorlevel 1 (
  echo Cai thu vien ^(lan dau mat vai phut^)...
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :fail
  copy /y requirements.txt ".venv\requirements.installed" >nul
)

where claude >nul 2>nul
if errorlevel 1 (
  echo [i] Chua thay Claude Code. Chuong trinh van chay; trang "Bat dau" co nut de cai.
  echo.
)
".venv\Scripts\python.exe" -m app
pause
exit /b 0

:fail
echo.
echo [!] Cai thu vien that bai. Kiem tra ket noi mang roi chay lai run.bat.
pause
exit /b 1
