@echo off
REM Dong goi app thanh 1 file chay Video Factory.exe (an bot source code Python).
REM Chi lam tren may Windows da co Python. Sau khi xong, ban se co thu muc dist\VideoFactory.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === Cai thu vien cua app + PyInstaller ===
py -3.12 -m pip install -r requirements.txt pyinstaller 2>nul || python -m pip install -r requirements.txt pyinstaller
echo === Dong goi ===
py -3.12 -m PyInstaller --noconfirm --clean --name VideoFactory --onedir --noconsole --icon "app/static/icon.ico" ^
  --add-data "app/static;app/static" ^
  --add-data "workflows;workflows" ^
  --add-data "engine_workers;engine_workers" --add-data "sfx_pack;sfx_pack" ^
  --add-data "languages.json;." --add-data "providers.json;." ^
  --add-data "app/blockout_bpy.py;app" --add-data "app/cutout_bpy.py;app" --add-data "app/rig_bpy.py;app" --add-data "app/plant.py;app" ^
  --collect-all fastapi --collect-all uvicorn --collect-all anthropic --collect-all pydantic ^
  --hidden-import app.main --hidden-import app._version --hidden-import app.updater --hidden-import pystray._win32 ^
  launch.py || python -m PyInstaller --noconfirm --clean --name VideoFactory --onedir --noconsole --icon "app/static/icon.ico" --add-data "app/static;app/static" --add-data "workflows;workflows" --add-data "engine_workers;engine_workers" --add-data "sfx_pack;sfx_pack" --add-data "languages.json;." --add-data "providers.json;." --add-data "app/blockout_bpy.py;app" --add-data "app/cutout_bpy.py;app" --add-data "app/rig_bpy.py;app" --add-data "app/plant.py;app" --collect-all fastapi --collect-all uvicorn --collect-all anthropic --collect-all pydantic --hidden-import app.main --hidden-import app._version --hidden-import app.updater --hidden-import pystray._win32 launch.py
echo.
echo === Dong goi xong ===
echo App o trong: dist\VideoFactory  (chay bang VideoFactory.exe)
echo.
echo Gui ca thu muc dist\VideoFactory cho nguoi dung. Lan dau chay, app se hoi
echo duong dan ban cu de tu chep data + model sang (khoi tai lai) - ngay trong app.
echo Data va model luon nam canh exe: dist\VideoFactory\data va dist\VideoFactory\tools.
if not defined VF_NO_PAUSE pause