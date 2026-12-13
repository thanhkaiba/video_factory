# Luồng làm phim trên Google Flow và Timeline

Tài liệu này cho phiên làm việc sau nắm được luồng làm phim kênh Rơm Vàng (và các kênh làm theo cách này): kịch bản → Flow → sửa lỗi bằng H3 / công cụ ảnh → timeline → xuất → đăng. Viết ngày 2026-12-13, sau khi xong Tập 5 (project 47).

## Tổng thể

1. **Kịch bản** do app viết như mọi video, nằm trong `data/projects/<id>/storyboard.json`:
   - mỗi cảnh có lời, người nói, `image_prompt`, `video_prompt`;
   - mỗi cảnh có cách dàn người (`layout`, `staged`) và nơi chốn;
   - mỗi cảnh có phác hoạ `sketch/NNN.png`.
   - Giọng thu sẵn nằm ở `audio/NNN.wav`, cảnh n ứng với file `n-1`.
2. **Gói Flow**: `python -m app.flow_pack <project> <series> --out <thư mục Flow>` ghi ra:
   - `assets.json` (Characters, Scenes);
   - `prompts/sNNN.txt`, một prompt cho mỗi clip;
   - `clips.json`: clip nào gồm những cảnh nào, lời nào, ai nói, lúc nào;
   - `stills.json`: những cảnh chỉ cần một ảnh.
   - **Không chạy lại `flow_pack` trên `D:/VideoFactory/flow_tap5`**: nó ghi đè prompt và clips.json đã chỉnh tay.
3. **Flow** làm clip, có tiếng nói và khớp môi, bằng công cụ trong `flowtools/flow_web/`, chạy với Python có Playwright, ví dụ `gen_many.py <project url> <thư mục> --budget 900 sNNN ...`.
   - Công cụ điều khiển Chrome riêng của Flow (cổng CDP 9333, hồ sơ đã đăng nhập ở `FLOW_HOME`, mặc định `D:/VideoFactory/tools/flow_web`).
4. **Sửa lỗi**:
   - Clip hỏng được vẽ lại bằng **H3 theo đúng tiếng của clip Flow** (`flowtools/h3/`). Xem mục H3 bên dưới.
   - Ảnh hỏng sửa bằng công cụ trên timeline. Xem mục Timeline.
5. **Timeline**: mọi thứ của video về một chỗ, `data/projects/<id>/timeline.json`.
   - Chủ kênh xem, duyệt, sửa ở trang `/timeline/<id>` của app.
   - Từ đó xuất video và đăng YouTube, Facebook, hoặc tải về đăng tay.

## Timeline

### Mã nguồn

| File | Việc |
|---|---|
| `app/timeline.py` | Dữ liệu: dựng từ kịch bản (`build`), phiên bản ảnh/clip (`add_version`), duyệt và ghi chú (`change`), thông số hoàn thiện (`set_finish`), các bước sửa (`edit`), hoàn tác (`undo`), thêm tiếng (`add_audio`) và lớp chồng (`add_overlay`) |
| `app/tllibrary.py` | Thư viện để thêm vào timeline, và tạo mới bằng prompt |
| `app/pipeline/tlrender.py` | Xuất video. Thay hẳn `assemble_tap5.py` + `finish_tap5.py` |
| `app/picfix.py` | Công cụ sửa ảnh |
| `app/pipeline/inpaint.py` | Xoá vật bằng LaMa (onnxruntime) |
| `app/tltasks.py` | Việc chạy nền và khoá Flow |
| `app/timeline_api.py` | API và trang |
| `app/static/timeline.html`, `timeline.js`, `timeline.css` | Giao diện |
| `tests/test_timeline.py`, `tests/test_inpaint.py` | Test, chạy được không cần pytest: `python -m tests.test_timeline` |

### Dữ liệu

- **Mỗi cảnh** (`shots[]`) gồm:
  - một clip Flow, hoặc một cảnh nếu video không đi qua Flow;
  - `lines` (lời và file giọng);
  - `prompt` (`picture`, `motion`, `flow`);
  - `sketch`, `picture.versions`, `clip.versions` (một clip có thể gồm nhiều `parts`, ví dụ các cảnh quay H3);
  - `sound` (`own`: dùng tiếng của clip; `mute`: đoạn tắt tiếng);
  - `ok` (duyệt hay lỗi) và `note`.
- **Phiên bản không bao giờ bị ghi đè.**
  - File tải lên hoặc sửa nằm ở `data/projects/<id>/timeline/pics|clips/`.
  - Đổi ảnh khi đã có clip thì clip thành `stale` ("clip cũ"). Quay lại clip là việc của chủ kênh vì tốn credit.
- **Toàn video:**
  - `audio`: các khối tiếng trên dòng Nhạc (`music`) hoặc Tiếng động (`sfx`). Mỗi khối có file, `at` (đặt lúc), `cut_in` (cắt đầu file), `dur` (0 = hết file), `gain`, `duck` (còn bao nhiêu khi có lời), `fade_in`, `fade_out`. Timeline cũ có `music`/`sfx` được tự chuyển sang (`_migrate`).
  - `overlays`: lớp chồng (ảnh hoặc video) trên dòng Chồng 1 / Chồng 2, có `x`, `y`, `scale` (theo tỉ lệ khung), `opacity`, `gain` (tiếng của video chồng).
  - `fx`: hiệu ứng trên dòng Hiệu ứng: `fade_in`, `fade_out`, `dip` (qua đen), `flash` (chớp trắng), `text` (chữ giữa khung).
  - `tracks`: mỗi dòng có `lock` (khoá: không sửa được) và `hide` (ẩn hoặc tắt tiếng: không xuất). Ẩn dòng Video thì cảnh dùng ảnh.
  - Mỗi cảnh có thêm `cut_in`: cắt đầu clip (kéo mép trái khối cảnh).
  - Mỗi cảnh có `layers` (dưới lên trên): `["clip"]`, `["picture"]`, hoặc cả hai (`["picture","clip"]` video trên ảnh, `["clip","picture"]` ảnh trên video). Chưa đặt thì có clip dùng clip, không thì dùng ảnh (`T.layers`). Cảnh nằm ở dòng của thứ nó hiện; thứ có mà không dùng là khung mờ "không dùng". Lớp trên có `top` {x, y, scale, opacity}.
  - `motion`: ảnh tĩnh chuyển động kiểu gì (`push_in` mặc định, `push_out`, `pan_left`, `pan_right`, `tilt_up`, `tilt_down`, `still`; `tlrender.MOTIONS`).
  - Mỗi bước sửa lưu bản trước vào `timeline/history/undo` (giữ 200 bước), nên hoàn tác và làm lại được.
  - `finish`: logo (x, y, h theo tỉ lệ khung hình, độ rõ), phụ đề (hiện, in cứng, cỡ, vị trí), màu cả phim, độ to lời -16 LUFS, độ to cả phim -14;
  - `publish`: tiêu đề, mô tả, tag, chế độ, id YouTube và Facebook;
  - `flow`: thư mục Flow và địa chỉ project.

### Xuất (`tlrender.export`)

- Cắt từng cảnh thành 1280x720, 24 fps, có tiếng của cảnh. Cảnh nào không đổi thì dùng lại bản đã cắt.
- Lời dẫn luôn đặt lên track giọng. Lời nhân vật chỉ đặt khi cảnh không tự nói: cảnh là ảnh, phác hoạ, hoặc clip đã tắt `own`.
- Mỗi câu được nâng bằng **một mức đo sẵn** (`render.level_line`). Không dùng loudnorm cho câu ngắn, vì câu dưới 3 giây sẽ bị nhỏ.
- Các khối Nhạc và Tiếng động được đặt theo `at`, `cut_in`, `gain` và fade; khối nào có `duck` dưới 1 thì được hạ khi có lời. Tiếng của video chồng thêm theo `gain`. Rồi loudnorm -14 cho cả phim.
- Lượt mã hoá cuối: màu, lớp chồng (Chồng 1 rồi Chồng 2), hiệu ứng, phụ đề, logo.
- Dòng bị ẩn không được xuất. Cắt đầu (`cut_in`) được tính cho cả hình, tiếng clip, lời và phụ đề (`T.visible_lines`).
- Màu (eq/colorbalance), logo (overlay) và phụ đề in cứng (ASS, font Be Vietnam Pro) được làm trong một lượt mã hoá cuối.
- Phụ đề: mỗi câu được chia thành đoạn ngắn tối đa `finish.subs.chars` ký tự (42), ngắt ở dấu câu nếu được; lời thoại màu `finish.subs.talk` (vàng), lời dẫn trắng.
- Cảnh hai lớp: cắt lớp dưới và lớp trên riêng, rồi đè lớp trên theo `top`; tiếng lấy từ lớp là clip.
- `tlrender.short(vid, a, b, mode, x, hook)`: Short 1080x1920 của đoạn a–b. `crop` cắt dọc quanh `x`, `fit` giữ cả khung trên nền mờ; phụ đề to, câu ngắn; câu mở 3 giây đầu; logo giữa trên. Ra `out/short.mp4` + `short.srt`.
- Ra kèm `video.srt` và `video.fcpxml`, mở được bằng DaVinci (File > Import > Timeline) hoặc Premiere.
- `export(vid, start=a, end=b)` xuất thử đúng một đoạn. Lưu ý độ to của đoạn thử được đo trên riêng đoạn đó.
- Đã kiểm chứng trên Tập 5: dài 622.8 s, -14.3 LUFS, 684 dòng phụ đề, trùng với bản ghép tay; mất 7 phút trên máy 1660.

### Trang `/timeline/<id>`

Mở từ trang video của app, nút "🎞 Timeline".

**Khung phát:** phát tất cả cùng lúc, đúng như bản xuất: clip, hoặc ảnh với hiệu ứng đẩy nhẹ; tiếng của clip, hoặc tiếng clip Flow mà cảnh H3 được vẽ theo; lời; nhạc và tiếng động; lớp chồng; hiệu ứng; phụ đề; logo; màu. Kéo logo hoặc lớp chồng trên khung để đặt chỗ; kéo góc vàng của lớp chồng để phóng to, thu nhỏ.

**Các dòng** (trên che dưới): Chồng 2, Chồng 1, Video, Ảnh, Hiệu ứng, Lời, Tiếng động, Nhạc. Mỗi dòng có nút 👁/🔈 (ẩn, tắt tiếng) và 🔒 (khoá).
- Bấm khối để chọn; bảng bên phải đổi theo khối (cảnh, tiếng, hiệu ứng, lớp chồng).
- Kéo thân khối để dời (khối cảnh: đổi thứ tự cảnh). Kéo mép để cắt (trim). Có "Hút" vào mép khối khác và đầu phát.
- Thả file từ máy vào một dòng: ảnh/clip vào cảnh, tiếng vào Tiếng động/Nhạc, ảnh/video vào Chồng.
- Phím: Space/K phát, ←/→ cảnh trước/sau (Shift: 1 giây), S cắt đôi cảnh, Ctrl+D nhân bản, Delete xoá, Ctrl+Z/Ctrl+Y hoàn tác/làm lại, I/O đặt đoạn (X bỏ). "Xuất thử" xuất đúng đoạn I–O.
- Bộ lọc "chưa duyệt / lỗi / clip cũ / chưa có clip" làm mờ các cảnh khác.

**Thư viện** (nút "＋ Thư viện"): ba thẻ Ảnh, Video, Tiếng động & nhạc. "Thêm vào" chọn đích: dòng Chồng tại đầu phát, ảnh/clip của cảnh đang chọn, hoặc dòng Tiếng động/Nhạc.
- Nguồn có sẵn: ảnh và clip của video, thư mục Flow (`stills`, `fixed`, `clips`, `h3v2`…), phác hoạ, `data/media`, kho tiếng động đi kèm app (`sfx_pack`), tiếng của chủ kênh (`data/sfx`), tiếng đã tải, `data/music`, file đã tải lên.
- "📁 Từ máy tính" và "🌐 Tìm trên mạng" (tiếng động tự do: Freesound/Openverse/Commons qua `sfx.search`, tải về một lần vào `data/sfx/web`).
- "✨ Tạo mới bằng prompt": ảnh qua `images.generate` (máy này, máy mượn hay API là theo Thiết lập `image_backend`), tiếng động qua `sfx.make`, nhạc qua `music.generate`. Clip thì tạo trên Flow ở thẻ Prompt. Việc tạo không tự thuê máy.
- Trang chỉ đọc được file ảnh, video, tiếng trong các thư mục trên (`tllibrary.allowed`), không đọc kịch bản hay khoá.

**Duyệt bằng chuột phải:** chuột phải vào khối ảnh hoặc clip của cảnh (hoặc vào khung phát) mở menu nhỏ: duyệt, đánh lỗi, bỏ đánh giá, copy prompt Flow để tự dán, mở công cụ sửa ảnh. Đánh lỗi thì viết lỗi gì (có sẵn các lỗi hay gặp để bấm), rồi "Lưu" hoặc "AI viết lại" (Ctrl+Enter).
- Lời chê lưu riêng cho ảnh và clip (`notes.picture`, `notes.clip`).
- "AI viết lại" (`app/tlfix.py`, llm vai `visual`, nhìn cả ảnh): chỉ sửa chỗ gây lỗi, viết bằng câu khẳng định, kèm một câu sửa ảnh cho Flow nếu sửa trên ảnh được, và một câu giải thích tiếng Việt. Kết quả nằm ở `fix` của cảnh, chưa đổi gì.
- Bảng bên phải hiện kết quả: copy từng prompt, "Dùng" (prompt mới thành prompt của cảnh, file `prompts/<cảnh>.txt` của Flow ghi mới, bản cũ chép vào `prompts/_orig/` và `prompt_history`), "Flow sửa ảnh" (0 credit), quay lại clip (thẻ Prompt, tốn credit, hỏi trước), vẽ ảnh mới, viết lại lần nữa.
- Phím A: duyệt rồi sang cảnh chờ; R: mở menu đánh lỗi.

**Thẻ "Cảnh":**
- Xem ảnh và clip đã duyệt hay bị lỗi, lời chê (bấm để mở menu duyệt), kết quả AI sửa.
- Xem lời (nghe từng câu), các phiên bản (bấm để đổi bản đang dùng), phác hoạ.
- Ô tải lên, công tắc "dùng tiếng của clip".

**Thẻ "Prompt":**
- Copy prompt Flow, prompt ảnh, chuyển động.
- Nút "Tạo clip trên Flow": tốn credit, chủ kênh tự đặt trần credit và xác nhận.

**Thẻ "Sửa ảnh"** (mỗi lần sửa ra một bản mới):

| Công cụ | Cách làm | Thời gian |
|---|---|---|
| Xoá vật | LaMa, chạy trên máy này, model ~200 MB tự tải về `data/models/lama/` | ~2 s mỗi vật trên CPU |
| Đổi màu vùng | Tô vùng (áo, tóc), chọn màu mới; nếp và bóng giữ nguyên | tức thì |
| Màu cả ảnh | Sáng, tương phản, đậm màu, ấm/lạnh | tức thì |
| Sửa bằng lời qua Flow | `edit_image.py`, Nano Banana, 0 credit. Có tô vùng thì chỉ lấy kết quả trong vùng đó (phần còn lại giữ điểm ảnh gốc, mặt không bị đổi). Không tô thì lấy cả ảnh, đưa về cỡ ảnh và xoá dấu sao góc phải dưới | ~1 phút |

**Nhịp:** cảnh dài hơn `finish.pace_max` (6 s) có vạch cam trên dòng và chip "cảnh dài" để lọc.

**Tiếng trên trang:** mỗi câu được chuẩn hoá độ to như bản xuất (việc nền "Chuẩn bị tiếng", lưu ở `timeline/lines`, bản xuất dùng lại). Nhạc và tiếng động theo đúng `gain`, hạ dần khi có lời như bản xuất. Riêng bước loudnorm cuối cả phim thì trang không làm được: muốn nghe đúng hẳn thì "Xuất thử". Dạng sóng hiện trên dòng Lời, Tiếng động, Nhạc (`/wave`, vẽ một lần).

**Hai bảng kéo ra:**
- "Hoàn thiện": logo, phụ đề, màu cả phim, độ to, chữ đăng bài. Âm lượng nhạc và tiếng động chỉnh ở từng khối.
- "Đăng": thumbnail (khung hình tại đầu phát hoặc ảnh tải lên, tối đa 3 dòng chữ qua `pipeline/thumbnail.compose`; "Đặt lên YouTube" cho video đã đăng), chèn chương vào mô tả (`T.chapters`: từ `chapter` của cảnh, YouTube cần ≥3 chương, mỗi chương ≥10 s), hẹn giờ công khai (`publish_at`), tải video, srt, fcpxml; đăng YouTube (riêng tư mặc định) hoặc Facebook Page; đăng thủ công bằng cách copy tiêu đề, mô tả, tag.

**Việc nặng** (xuất, Flow, đăng) chạy nền, trang tự hỏi tiến độ.
- Việc Flow giữ **khoá Flow**: mỗi lúc chỉ một Playwright trên Chrome Flow.
- Việc Flow không chạy khi đang có `gen_many.py`, `edit_image.py`… chạy ngoài app.

### Đưa một tập vào timeline

- **Tập mới:** timeline tự dựng lần đầu mở trang.
  - Video đi qua Flow: gọi `POST /api/timeline/<id>/rebuild {"flow_dir": "<thư mục Flow>"}` để mỗi clip Flow là một cảnh.
  - Bản cũ được đổi tên, không mất.
- **Tập 5:** `flowtools/episodes/tap5/import_timeline.py` dựng lại đúng bản đã đăng. Gồm:
  - các phần H3 và tiếng Flow chúng được vẽ theo;
  - đoạn lời dẫn Flow tự đọc bị tắt;
  - nhạc và tiếng chuông điện thoại.
  - Chạy với `VF_DATA_DIR=D:/VideoFactory/data`. Ảnh nằm trong thư mục tạm được chép vào `timeline/kept/`.

## H3 vẽ lại theo tiếng có sẵn (`flowtools/h3/`)

- Dùng khi clip Flow sai (người đổi bên, vật thừa…) nhưng tiếng và lời đã đúng.
- MiniMax H3 vẽ lại cảnh từ một ảnh đầu, theo đúng file tiếng đó (AddGuide audio), nên môi khớp lời.
- `h3_audio.py <ảnh> <prompt.txt> <wav> <giây> <out.mp4> 1344x768 <bước> <seed>`.
  - Trên máy thuê thì đặt `VF_COMFY` và `VF_COMFY_TOKEN`.
  - **8 bước** (turbo LoRA) là đủ; chủ kênh chọn 8–10 bước, ~4 phút mỗi clip 8 s trên RTX PRO 6000. Trên 8 bước thì bỏ turbo, ~13 phút.
- Chạy theo lô trên máy thuê:
  - `vast_up.py` thuê máy (h3 + images), ghi trạng thái vào `vast_box2.json`.
  - `H3_DIR=<flow>/h3v2 BOX_STATE=vast_box2.json box_run.py HH:MM id ...` chạy từng cảnh có `<id>.ok.png` trong `h3v2/plan.json`, xong thì trả máy (`--keep` để giữ lại).
- `stitch_h3a.py` ghép các phần H3 của một clip với tiếng clip Flow, ra file để xem.
- **Chỉ thuê khi chủ kênh bảo thuê.** Thuê hỏng thì dừng và hỏi. Không bao giờ để máy thuê chạy không: hai máy thuê chồng nhau ở Tập 5 bị chủ kênh trách.

## Luật đã chốt với chủ kênh

1. Chủ kênh duyệt **mọi** ảnh và clip. Không tự duyệt. Vẽ lại hay quay lại clip nào cũng phải hỏi trước.
2. Không đóng cửa sổ hay tab Flow; tìm tab theo `window.name`, không theo thứ tự. Mỗi lúc chỉ một Playwright nối vào Chrome Flow.
3. Tạm thời không sửa Characters trên Flow.
4. Luật sửa lỗi viết chung cho mọi tập, không viết riêng cho một tập. Sửa tận gốc, không vá ở cuối.
5. Không xoá: chuyển sang `_orig/`. Xoá video YouTube phải được xác nhận rõ.
6. Không cập nhật máy 4090 hay 5070 khi chưa được bảo. Không khởi động lại app đang chạy (`D:\VideoFactory`, cổng 8765) khi chủ kênh chưa đồng ý.

## Chưa làm / việc tiếp

- Nút "vẽ ảnh mới trên Flow từ prompt": Flow chỉ có lối sửa ảnh có sẵn (`edit_image.py`). Muốn vẽ từ đầu thì dùng ảnh nơi chốn hoặc phác hoạ làm ảnh gốc (`flowtools/episodes/tap5/still_pictures.py` làm như vậy), cần đưa thành công cụ chung.
- Đăng bị chặn khi bản xuất cũ hơn timeline (`out/video.sig`) hoặc video đã đăng mà chưa xác nhận đăng lại.
- Tiếng động tự tìm theo kịch bản (`sfx.find` / MMAudio cho cả tập) chưa nối vào timeline; mới có thêm từng cái bằng tay hoặc bằng prompt.
- Độ dài file được nhớ ở `data/timeline_lengths.json`, nên lần mở trang đầu sau khi khởi động không phải dò lại hơn 100 clip (trước đó mất 30–50 giây).
- Đăng Facebook cần kết nối Page của kênh trong Thiết lập (Meta app id/secret hoặc token).
- Bộ test đầy đủ cần pytest; máy 1660 chưa cài, nên các test mới viết để chạy thẳng được.
