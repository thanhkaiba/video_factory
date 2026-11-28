@echo off
setlocal
cd /d "%~dp0"
title Video Factory - cap nhat
set "URL=https://github.com/thanhkaiba/Tu_dong_gui_tin_nhan_facebook_v2/archive/refs/heads/claude/ai-video-generation-system-mai7kt.zip"

echo.
echo  Cap nhat Video Factory len ban moi nhat.
echo  Giu nguyen: data (kenh, video, cai dat, dang nhap YouTube) va tools (ComfyUI, model, giong doc).
echo  Hay dong cua so run.bat truoc khi cap nhat.
echo.
if not defined VF_NO_PAUSE pause

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $here=(Get-Location).Path; $t=Join-Path $env:TEMP ('vf_update_'+[guid]::NewGuid().ToString('N')); New-Item -ItemType Directory $t | Out-Null; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Write-Host ' Dang tai ban moi...'; Invoke-WebRequest -UseBasicParsing $env:URL -OutFile (Join-Path $t 'u.zip'); Add-Type -AssemblyName System.IO.Compression.FileSystem; [System.IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $t 'u.zip'), (Join-Path $t 'x')); $t2=Join-Path $t 'x'; $src=Join-Path (Get-ChildItem -LiteralPath $t2 -Directory | Select-Object -First 1).FullName 'video_factory'; if(-not (Test-Path -LiteralPath (Join-Path $src 'run.bat'))){ throw 'Khong thay thu muc video_factory trong ban tai ve.' }; New-Item -ItemType Directory -Force (Join-Path $here 'data') | Out-Null; if(Test-Path -LiteralPath (Join-Path $here 'languages.json')){ Copy-Item -LiteralPath (Join-Path $here 'languages.json') -Destination (Join-Path $here 'data\languages.truoc-cap-nhat.json') -Force }; Write-Host ' Dang chep file...'; robocopy $src $here /E /XD data tools .venv __pycache__ /XF update.bat /NFL /NDL /NJH /NJS /NP | Out-Null; if($LASTEXITCODE -ge 8){ throw ('Chep file loi, ma ' + $LASTEXITCODE) }; Remove-Item -LiteralPath $t -Recurse -Force; exit 0"
if errorlevel 1 (
  echo.
  echo  [!] Cap nhat that bai. Kiem tra mang va dam bao da dong run.bat, roi thu lai.
  if not defined VF_NO_PAUSE pause
  exit /b 1
)
echo.
echo  Xong. Bam dup run.bat de chay ban moi ^(lan dau co the cai them thu vien^).
echo  Neu ban da sua languages.json, ban cu duoc luu tai data\languages.truoc-cap-nhat.json.
if not defined VF_NO_PAUSE pause
exit /b 0
