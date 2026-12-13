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
| `app/timeline.py` | Dữ liệu: dựng từ kịch bản (`build`), phiên bản ảnh/clip (`add_version`), duyệt và ghi chú (`change`), thông số hoàn thiện (`set_finish`) |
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
  - `music` (file, `level` 0.16, `duck` 0.45: còn 45 % khi có lời);
  - `sfx` (tiếng động, mỗi cái đặt tại một thời điểm);
  - `finish`: logo (x, y, h theo tỉ lệ khung hình, độ rõ), phụ đề (hiện, in cứng, cỡ, vị trí), màu cả phim, độ to lời -16 LUFS, độ to cả phim -14;
  - `publish`: tiêu đề, mô tả, tag, chế độ, id YouTube và Facebook;
  - `flow`: thư mục Flow và địa chỉ project.

### Xuất (`tlrender.export`)

- Cắt từng cảnh thành 1280x720, 24 fps, có tiếng của cảnh. Cảnh nào không đổi thì dùng lại bản đã cắt.
- Lời dẫn luôn đặt lên track giọng. Lời nhân vật chỉ đặt khi cảnh không tự nói: cảnh là ảnh, phác hoạ, hoặc clip đã tắt `own`.
- Mỗi câu được nâng bằng **một mức đo sẵn** (`render.level_line`). Không dùng loudnorm cho câu ngắn, vì câu dưới 3 giây sẽ bị nhỏ.
- Nhạc được hạ khi có lời. Sau đó thêm tiếng động, rồi loudnorm -14 cho cả phim.
- Màu (eq/colorbalance), logo (overlay) và phụ đề in cứng (ASS, font Be Vietnam Pro) được làm trong một lượt mã hoá cuối.
- Ra kèm `video.srt` và `video.fcpxml`, mở được bằng DaVinci (File > Import > Timeline) hoặc Premiere.
- `export(vid, start=a, end=b)` xuất thử đúng một đoạn. Lưu ý độ to của đoạn thử được đo trên riêng đoạn đó.
- Đã kiểm chứng trên Tập 5: dài 622.8 s, -14.3 LUFS, 684 dòng phụ đề, trùng với bản ghép tay; mất 7 phút trên máy 1660.

### Trang `/timeline/<id>`

Mở từ trang video của app, nút "🎞 Timeline".

**Khung phát và dải cảnh:**
- Khung phát phát tất cả cùng lúc: clip, hoặc ảnh với hiệu ứng đẩy nhẹ; tiếng của clip, hoặc tiếng clip Flow mà cảnh H3 được vẽ theo; lời; nhạc đã hạ khi có lời.
- Phụ đề, logo và màu hiện đúng chỗ bản xuất sẽ đặt. Kéo logo trên khung để đặt chỗ.
- Dải cảnh: rộng theo độ dài, có ảnh nhỏ, nhãn duyệt / lỗi / clip cũ, bộ lọc "chưa duyệt / lỗi / clip cũ / chưa có clip".
- Kéo thả ảnh hoặc clip vào một cảnh thì thành bản mới của cảnh đó.

**Thẻ "Cảnh":**
- Duyệt hoặc đánh lỗi ảnh và clip, ghi chú.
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

**Hai bảng kéo ra:**
- "Hoàn thiện": logo, phụ đề, màu cả phim, nhạc, độ to, chữ đăng bài.
- "Đăng": tải video, srt, fcpxml; đăng YouTube (riêng tư mặc định) hoặc Facebook Page; đăng thủ công bằng cách copy tiêu đề, mô tả, tag.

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
- Track tiếng động mới chỉ có dạng "file + thời điểm". Chuông điện thoại Tập 5 do `finish_tap5.py` tạo; tạo tiếng động từ kịch bản (MMAudio) chưa nối vào timeline.
- Đăng Facebook cần kết nối Page của kênh trong Thiết lập (Meta app id/secret hoặc token).
- Bộ test đầy đủ cần pytest; máy 1660 chưa cài, nên các test mới viết để chạy thẳng được.
