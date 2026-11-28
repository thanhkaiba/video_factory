@echo off
REM Dong goi app thanh 1 file chay Video Factory.exe (an bot source code Python).
REM Chi lam tren may Windows da co Python. Sau khi xong, ban se co thu muc dist\VideoFactory.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === Cai thu vien cua app + PyInstaller ===
py -3.12 -m pip install -r requirements.txt pyinstaller 2>nul || python -m pip install -r requirements.txt pyinstaller
echo === Dong goi ===
py -3.12 -m PyInstaller --noconfirm --clean --name VideoFactory --onedir ^
  --add-data "app/static;app/static" ^
  --add-data "workflows;workflows" ^
  --add-data "engine_workers;engine_workers" ^
  --add-data "languages.json;." --add-data "providers.json;." ^
  --collect-all fastapi --collect-all uvicorn --collect-all anthropic --collect-all pydantic ^
  --hidden-import app.main ^
  launch.py || python -m PyInstaller --noconfirm --clean --name VideoFactory --onedir --add-data "app/static;app/static" --add-data "workflows;workflows" --add-data "engine_workers;engine_workers" --add-data "languages.json;." --add-data "providers.json;." --collect-all fastapi --collect-all uvicorn --collect-all anthropic --collect-all pydantic --hidden-import app.main launch.py
echo.
echo === Dong goi xong ===
copy /Y installer\install.bat dist\VideoFactory\install.bat >nul
echo App o trong: dist\VideoFactory  (chay bang install.bat hoac VideoFactory.exe)
echo.
echo Gui ca thu muc dist\VideoFactory cho nguoi dung. Ho bam install.bat de cai:
echo install.bat se HOI thu muc app cu va tu chep data + model sang (khoi tai lai).
echo Data va model luon nam canh exe: dist\VideoFactory\data va dist\VideoFactory\tools.
if not defined VF_NO_PAUSE pause