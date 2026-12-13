#!/bin/bash
# after the opening-clips run: the 14 clips the owner asked to redo (2026-12-12), old videos kept in clips/_orig
cd D:/VideoFactory/tools/flow_web
while powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -like '*gen_many*' }) { exit 0 } else { exit 1 }"; do sleep 20; done
L=D:/VideoFactory/flow_tap5
for k in s001 s003 s038 s040 s058 s060 s064 s141 s158; do [ -f $L/clips/$k.mp4 ] && mv $L/clips/$k.mp4 $L/clips/_orig/${k}_truoc_redo12.mp4; done
echo "BẮT ĐẦU 14 clip"
../dreamina_web/venv/Scripts/python.exe -X utf8 gen_many.py https://flow.google.com/project/bf13e4ef-ba82-4842-b789-8ff433a95364 D:/VideoFactory/flow_tap5 --budget 396 --parallel 2 --redo s016,s001,s003,s038,s040,s058,s060,s064,s141,s158 s056 s066 s079 s081 s171
