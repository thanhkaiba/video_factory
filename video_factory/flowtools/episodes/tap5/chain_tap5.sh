#!/bin/bash
# Flow work for Tập 5 in order on the one Flow page: new crowd plates, Cường's undershirt look, the still pictures.
cd D:/VideoFactory/tools/flow_web
PY=../dreamina_web/venv/Scripts/python.exe
OUT=D:/VideoFactory/flow_tap5
URL=https://flow.google.com/project/bf13e4ef-ba82-4842-b789-8ff433a95364
echo "== CROWD batch2"; $PY -X utf8 crowd_plates.py $OUT $(cat $OUT/crowd/batch2.txt)
echo "== CUONG AO MAY O"
cp D:/VideoFactory/data/cast/1/cuong_ao_trang_body.jpg $OUT/fixed/src_cuong_ao_may_o.jpg
$PY -X utf8 edit_image.py $URL $OUT/fixed/src_cuong_ao_may_o.jpg "Change only his clothes: instead of the long-sleeved shirt he wears a thin white sleeveless cotton undershirt (ao may o) with a scooped neck, worn thin and yellowed, showing his thick bare arms, its hem tucked into the same dark brown trousers; no wristwatch; the same black rubber tyre sandals. Keep his face, hair, moustache, age, body, pose, the background and the hand-drawn style exactly the same." --out $OUT/fixed/cuong_ao_may_o_body.png
echo "== STILLS"; $PY -X utf8 still_pictures.py $OUT s013 s024 s025 s026 s028 s033 s046 s047 s048 s066 s069 s076 s082 s099 s101 s106 s107 s109 s113 s117 s118 s120 s129 s145 s170
echo "== CHAIN DONE"
