@echo off
REM Dong goi app thanh 1 file chay Video Factory.exe (an bot source code Python).
REM Chi lam tren may Windows da co Python. Sau khi xong, ban se co thu muc dist\VideoFactory.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === Cai PyInstaller (neu chua co) ===
py -3.12 -m pip install --upgrade pyinstaller 2>nul || python -m pip install --upgrade pyinstaller
echo === Dong goi ===
py -3.12 -m PyInstaller --noconfirm --clean --name VideoFactory --onedir ^
  --add-data "app/static;app/static" ^
  --add-data "workflows;workflows" ^
  --add-data "engine_workers;engine_workers" ^
  --add-data "languages.json;." ^
  --collect-all fastapi --collect-all uvicorn --collect-all anthropic ^
  --hidden-import app.main ^
  launch.py || python -m PyInstaller --noconfirm --clean --name VideoFactory --onedir --add-data "app/static;app/static" --add-data "workflows;workflows" --add-data "engine_workers;engine_workers" --add-data "languages.json;." --collect-all fastapi --collect-all uvicorn --collect-all anthropic --hidden-import app.main launch.py
echo.
echo === Xong. App o trong: dist\VideoFactory\VideoFactory.exe ===
echo Chep ca thu muc dist\VideoFactory cho nguoi dung. Data se nam trong dist\VideoFactory\data va dist\VideoFactory\tools
echo.
echo De ban .exe co san model: chep thu muc "tools" (va "data" neu muon giu kenh)
echo tu ban Python cu vao dist\VideoFactory, de canh VideoFactory.exe.
echo Hoac chay .exe roi bam "Bat dau" de tai model moi. Gui ca thu muc dist\VideoFactory.
pause