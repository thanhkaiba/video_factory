@echo off
setlocal
cd /d "%~dp0"
title Video Factory - nang cap (thay moi code)
set "URL=https://github.com/thanhkaiba/Tu_dong_gui_tin_nhan_facebook_v2/archive/refs/heads/claude/ai-video-generation-system-mai7kt.zip"

echo.
echo  NANG CAP Video Factory: thay TOAN BO code bang ban moi nhat.
echo  Khac update.bat o cho: cac file code cu khong con trong ban moi se bi XOA (sach hon).
echo.
echo  Giu nguyen 100%%: data (kenh, video, cai dat, dang nhap YouTube, han dung thu/license)
echo                   va tools (ComfyUI, model, giong doc da tai).
echo  Hay dong cua so run.bat truoc khi nang cap.
echo.
if not defined VF_NO_PAUSE pause

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $here=(Get-Location).Path; $t=Join-Path $env:TEMP ('vf_upgrade_'+[guid]::NewGuid().ToString('N')); New-Item -ItemType Directory $t | Out-Null; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Write-Host ' Dang tai ban moi...'; Invoke-WebRequest -UseBasicParsing $env:URL -OutFile (Join-Path $t 'u.zip'); Add-Type -AssemblyName System.IO.Compression.FileSystem; [System.IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $t 'u.zip'), (Join-Path $t 'x')); $t2=Join-Path $t 'x'; $src=Join-Path (Get-ChildItem -LiteralPath $t2 -Directory | Select-Object -First 1).FullName 'video_factory'; if(-not (Test-Path -LiteralPath (Join-Path $src 'run.bat'))){ throw 'Khong thay thu muc video_factory trong ban tai ve.' }; New-Item -ItemType Directory -Force (Join-Path $here 'data') | Out-Null; if(Test-Path -LiteralPath (Join-Path $here 'languages.json')){ Copy-Item -LiteralPath (Join-Path $here 'languages.json') -Destination (Join-Path $here 'data\languages.truoc-cap-nhat.json') -Force }; Write-Host ' Dang thay code (xoa code cu, giu data va tools)...'; robocopy $src $here /MIR /XD data tools .venv /XF upgrade.bat /NFL /NDL /NJH /NJS /NP | Out-Null; if($LASTEXITCODE -ge 8){ throw ('Chep file loi, ma ' + $LASTEXITCODE) }; Remove-Item -LiteralPath $t -Recurse -Force; exit 0"
if errorlevel 1 (
  echo.
  echo  [!] Nang cap that bai. Kiem tra mang va dam bao da dong run.bat, roi thu lai.
  if not defined VF_NO_PAUSE pause
  exit /b 1
)
echo.
echo  Xong. Bam dup run.bat de chay ban moi ^(lan dau co the cai lai thu vien^).
echo  Kenh, video, cai dat va model van con nguyen. Neu ban da sua languages.json,
echo  ban cu duoc luu tai data\languages.truoc-cap-nhat.json.
if not defined VF_NO_PAUSE pause
exit /b 0
