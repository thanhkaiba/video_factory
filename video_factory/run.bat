@echo off
setlocal
cd /d "%~dp0"
title Video Factory
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

set "PY="
rem Prefer a Python version with wide package support; a brand-new release often has no prebuilt packages yet.
for %%V in (3.12 3.13 3.11 3.10) do if not defined PY ( py -%%V -c "" >nul 2>nul && set "PY=py -%%V" )
if not defined PY ( where py >nul 2>nul && set "PY=py -3" )
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo [!] May chua co Python. Dang thu cai Python 3.12 bang winget...
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  echo.
  echo Cai xong thi dong cua so nay va chay lai run.bat.
  echo Neu winget bao loi, tai Python tai https://www.python.org/downloads/ ^(nho tick "Add python.exe to PATH"^).
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Tao moi truong Python lan dau...
  %PY% -m venv .venv || goto :fail
)

fc /b requirements.txt ".venv\requirements.installed" >nul 2>nul
if errorlevel 1 (
  echo Cai thu vien ^(lan dau mat vai phut^)...
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :fail
  copy /y requirements.txt ".venv\requirements.installed" >nul
)

where claude >nul 2>nul
if errorlevel 1 (
  echo [i] Chua thay Claude Code. Chuong trinh van chay, nhung de AI tu phan tich may va viet kich ban
  echo     ma khong can API key, hay cai: npm install -g @anthropic-ai/claude-code  roi chay: claude
  echo.
)
".venv\Scripts\python.exe" -m app
pause
exit /b 0

:fail
echo.
echo [!] Cai dat that bai. Kiem tra ket noi mang roi chay lai run.bat.
pause
exit /b 1
