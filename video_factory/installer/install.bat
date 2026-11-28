@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title Video Factory - cai dat

if not exist "VideoFactory.exe" (
  echo  [!] Khong thay VideoFactory.exe trong thu muc nay.
  echo      Hay dat install.bat cung thu muc voi VideoFactory.exe.
  pause
  exit /b 1
)

REM Da co du lieu + model roi thi mo thang app, khong hoi nua.
if exist "data\factory.db" if exist "tools" goto run

echo.
echo  ====== CAI DAT VIDEO FACTORY ======
echo.
echo  Neu ban DA TUNG cai ban cu (ban Python hoac mot ban exe khac), nhap duong dan
echo  thu muc do de tu chep lai KENH, CAI DAT va MODEL (khoi phai tai lai vai GB).
echo  Keo tha thu muc vao cua so nay la co duong dan. De TRONG roi Enter = bat dau moi.
echo.
set /p "OLD=Duong dan thu muc app cu: "

if not defined OLD goto run
set "OLD=!OLD:"=!"
if not exist "!OLD!\" (
  echo  [!] Khong thay thu muc: !OLD!   -- bat dau moi.
  timeout /t 3 >nul
  goto run
)
if not exist "!OLD!\data\" if not exist "!OLD!\tools\" (
  echo  [!] Thu muc do khong co "data" hay "tools" ben trong. Kiem tra lai.
  echo      Chon dung thu muc goc chua run.bat / VideoFactory.exe.
  pause
  goto run
)

if exist "!OLD!\data\" (
  echo  Dang chep du lieu ^(kenh, cai dat, ban quyen^)...
  robocopy "!OLD!\data" "data" /E /NFL /NDL /NJH /NJS /NP >nul
)
if exist "!OLD!\tools\" (
  echo  Dang chep model/giong doc ^(co the lau neu model nang^)...
  robocopy "!OLD!\tools" "tools" /E /NFL /NDL /NJH /NJS /NP >nul
)
if exist "!OLD!\languages.json" copy /Y "!OLD!\languages.json" "languages.json" >nul
echo  Chep xong.
echo.

:run
echo  Dang mo Video Factory...
start "" "VideoFactory.exe"
exit /b 0
