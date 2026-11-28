# Video Factory

Xưởng làm video YouTube tự động, chạy trên máy của bạn: Claude viết kịch bản và prompt ảnh, model local sinh ảnh, giọng đọc local theo ngôn ngữ (tiếng Việt, tiếng Nhật), tự chèn phụ đề, hiệu ứng, nhạc nền, làm thumbnail và đăng lên nhiều kênh YouTube.

## Chạy

1. Chép cả thư mục `video_factory` về máy Windows.
2. Bấm đúp `run.bat`. Lần đầu nó tạo môi trường Python và cài thư viện (cần Python 3.10 trở lên; nếu máy chưa có, script thử cài bằng winget).
3. Trình duyệt mở `http://127.0.0.1:8765`.

Chưa cài gì thêm vẫn chạy thử được: ở tab **Cài đặt** đổi "Nguồn ảnh" sang *Giả lập*, tạo một kênh với engine giọng *Giả lập*, rồi tạo video. Bạn sẽ thấy cả dây chuyền chạy với ảnh và tiếng giả.

## Cài phần còn thiếu

Tab **Hệ thống** liệt kê từng thành phần và có nút cài:

| Thành phần | Cách cài | Ghi chú |
|---|---|---|
| FFmpeg | nút Cài | tải vào `tools/ffmpeg` |
| ComfyUI | nút Cài | tải mã nguồn, tạo venv riêng, cài PyTorch CUDA (vài GB) |
| Model ảnh Qwen-Image-2.1 | nút Cài | mặc định, khoảng 17 GB, nên có 20-24 GB VRAM; có thêm bản Turbo (8 bước) và bản bf16 đầy đủ |
| Model ảnh FLUX 3 Klein | nút Cài, cần token Hugging Face | 16 bước (bản Base 50 bước), khoảng 20 GB; xem mục Hugging Face bên dưới |
| Model video Wan 2.2 image-to-video | nút Cài | biến ảnh thành clip 5 giây cho các cảnh nhấn, khoảng 38 GB |
| Model ảnh Z-Image Turbo | nút Cài | cho card 12-16 GB VRAM, khoảng 21 GB |
| Model nhạc ACE-Step 1.5 XL Turbo | nút Cài | sinh nhạc nền không lời, khoảng 20 GB |
| VieNeu-TTS (tiếng Việt) | nút Cài | chạy CPU, 25 giọng có sẵn, nhân bản giọng từ mẫu 3-8 giây |
| F5-TTS Vietnamese (tiếng Việt) | nút Cài | nhân bản giọng, cần giọng mẫu và lời thoại của nó |
| AivisSpeech / VOICEVOX (tiếng Nhật) | tải ở trang chủ rồi mở ứng dụng | app tự nhận khi engine chạy ở cổng 10101 / 50021 |
| Font Việt, Nhật | nút Cài | chưa tải thì dùng font có sẵn của Windows |

Tab **Cài đặt**: nhập Anthropic API key, và nội dung `client_secret.json` của Google (OAuth client loại *Desktop app*, đã bật YouTube Data API v3).

## Quy trình

1. **Kênh**: tạo kênh, chọn ngôn ngữ, định dạng (video dài 16:9 hoặc Short 9:16), giọng đọc, phong cách ảnh, rồi bấm *Kết nối YouTube*.
2. **Video**: nhập chủ đề (mỗi dòng một video) hoặc nhờ Claude gợi ý.
3. **Duyệt kịch bản (tuỳ chọn theo kênh)**: bật "Dừng lại cho tôi duyệt kịch bản" thì video dừng sau khi Claude viết xong, trước khi tốn thời gian đọc giọng và sinh ảnh. Bạn sửa, xoá cảnh, rồi bấm *Duyệt kịch bản & chạy tiếp*. Tắt tuỳ chọn thì kịch bản tự chạy tiếp.
4. **Duyệt video**: xem video, sửa từng cảnh (lời, cách đọc, prompt ảnh), đổi nhạc, sửa thumbnail, tiêu đề, mô tả. Bấm *Dựng lại* thì chỉ phần đã sửa được làm lại.
5. **Đăng**: *Duyệt & đăng YouTube*. Có thể hẹn giờ công khai theo kênh hoặc theo từng video.

Mặc định video phải được bạn duyệt trước khi đăng, và luôn được khai báo là nội dung AI. YouTube từ chối kiếm tiền và có thể xoá kênh với nội dung AI làm hàng loạt theo cùng một khuôn, nên hãy xem lại từng video và cho mỗi kênh một định dạng riêng.

## Tiêu đề, từ khoá, mô tả

Luồng viết kịch bản lo luôn phần này cho luồng đăng video. Cùng lúc với kịch bản, Claude viết:

- Tiêu đề chính và 3 phương án khác (bấm *Dùng* ở màn hình duyệt để chọn).
- Mô tả: hai câu đầu chứa từ khoá chính, đoạn tóm tắt, lời mời bình luận, và 3 hashtag ở cuối.
- 12-18 từ khoá (tags); khi đăng, hệ thống tự cắt cho vừa giới hạn khoảng 500 ký tự của YouTube.
- Mốc chương (0:00 ...) được tính từ thời lượng thật sau khi dựng và tự nối vào cuối mô tả lúc đăng. YouTube chỉ nhận khi có từ 3 chương, mỗi chương từ 10 giây.

Tất cả đều sửa được trước khi đăng.

## Hiệu ứng

Chọn theo từng kênh, mục *Hiệu ứng*:

- **Chuyển cảnh**: pha trộn (mờ, trượt, zoom, mở tròn, qua đen), chỉ mờ dần, trượt ngang, zoom, hoặc cắt thẳng.
- **Tông màu**: điện ảnh (tăng tương phản, tối góc, hạt phim), ấm, lạnh, hoài cổ, đen trắng.
- **Độ mạnh zoom/pan** trên ảnh tĩnh: nhẹ, vừa, mạnh.
- **Kiểu phụ đề**: từng dòng, chạy màu theo lời đọc (karaoke), hoặc vài chữ một cỡ lớn.
- **Clip video AI cho cảnh nhấn**: đặt số cảnh mỗi video (ví dụ 3-5). Claude chọn cảnh mở đầu và các cảnh đáng xem nhất rồi viết mô tả chuyển động; Wan 2.2 biến ảnh của cảnh đó thành clip 5 giây, clip được phát xuôi rồi ngược để vừa thời lượng cảnh. Ở màn hình duyệt bạn sửa được mô tả chuyển động của từng cảnh, hoặc xoá đi để cảnh quay về zoom/pan. Chưa tải model Wan thì các cảnh này tự dùng zoom/pan.

Phụ đề chạy màu chia thời gian theo độ dài chữ trong từng câu, không khớp tuyệt đối từng từ.

## Hugging Face

Phần lớn model tải thẳng, không cần tài khoản. Riêng FLUX 3 Klein yêu cầu đăng nhập (miễn phí):

1. Tạo tài khoản tại https://huggingface.co.
2. Mở https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy và bấm *Agree and access repository*.
3. Vào https://huggingface.co/settings/tokens, bấm *Create new token*, chọn loại **Read**, chép token (bắt đầu bằng `hf_`).
4. Dán token vào tab **Cài đặt**, mục *Hugging Face token*, bấm Lưu.
5. Sang tab **Hệ thống** bấm *Cài / tải* ở dòng FLUX 3 Klein, rồi chọn workflow `flux3_klein` ở tab Cài đặt.

## Thêm ngôn ngữ mới

Không cần sửa code: thêm một mục vào `languages.json` rồi tải lại trang. Ví dụ tiếng Hàn:

```json
"ko": {
  "label": "Tiếng Hàn",
  "name": "Korean",
  "unit": "characters",
  "units_per_sec": 5.5,
  "spoken_rule": "`spoken` is the same sentence rewritten for a Korean text-to-speech engine: numbers and Latin words spelled out in Hangul.",
  "subtitle_chars": {"long": 26, "short": 14},
  "fonts": {"system": [["C:/Windows/Fonts/malgunbd.ttf", "Malgun Gothic"]]}
}
```

- `unit` và `units_per_sec`: tốc độ đọc, để Claude viết đúng thời lượng (`words` cho ngôn ngữ có dấu cách, `characters` cho tiếng Nhật, Hàn, Trung).
- `spoken_rule`: dặn Claude cách viết lời cho giọng đọc (số, từ mượn, chữ khó đọc).
- `word_mode`: `space` (mặc định), `japanese`, hoặc `chars` cho ngôn ngữ viết liền không dấu cách (Trung, Thái).
- `engines` và `default_engine`: engine giọng riêng của ngôn ngữ. Bỏ trống thì dùng *Server OpenAI-compatible*: chạy bất kỳ server TTS local nào có endpoint `/v1/audio/speech` cho ngôn ngữ đó và nhập địa chỉ ở tab Cài đặt.
- `fonts`: font tải về (`download`: tên file, tên họ font, link) và font hệ thống dự phòng.

Chỉ khi muốn nối một engine giọng có API riêng (không theo chuẩn OpenAI hay VOICEVOX) mới phải viết thêm code trong `app/pipeline/tts/`.

## Dùng model ảnh khác

Có sẵn sáu workflow ảnh: `qwen_image_2_1` (mặc định), `qwen_image_2_1_turbo`, `qwen_image_2_1_bf16`, `flux3_klein`, `flux3_klein_base`, `z_image_turbo`. Với model khác: dựng workflow trong ComfyUI, gõ `%PROMPT%` vào ô prompt (tuỳ chọn thêm `%NEGATIVE%`, `%SEED%`, `%WIDTH%`, `%HEIGHT%`), chọn *Export (API)* và lưu file `.json` vào thư mục `workflows/`. Sau đó chọn workflow đó ở tab Cài đặt. Workflow không có placeholder vẫn dùng được: app tự tìm ô prompt, seed và kích thước qua node sampler.

## Nhạc nền

Mặc định nhạc được sinh bằng ACE-Step 1.5 XL qua ComfyUI: Claude viết mô tả nhạc theo nội dung video, hệ thống sinh một bản không lời (tối đa 4 phút, video dài hơn thì lặp lại), nhạc tự nhỏ đi khi có giọng đọc. Nút *Đổi nhạc nền* sinh bản khác.

Nếu chưa tải model nhạc, hệ thống lấy file trong `data/music/<mood>/` (mood: `calm`, `dramatic`, `upbeat`, `mysterious`, `emotional`, `epic`); thư mục trống thì video chỉ có giọng. Đổi nguồn nhạc ở tab Cài đặt.

## Cấu trúc

```
app/              mã nguồn web app (FastAPI) và dây chuyền
  pipeline/       script (Claude), tts, images (ComfyUI), subtitles, render (FFmpeg), thumbnail, youtube
  setup/          kiểm tra hệ thống và trình cài đặt
engine_workers/   script chạy trong venv riêng của từng engine giọng
workflows/        workflow ComfyUI dạng API (music_* là nhạc, video_* là ảnh thành video)
languages.json    cấu hình từng ngôn ngữ
data/             video, cấu hình, font, nhạc, giọng mẫu (tự tạo, không commit)
tools/            FFmpeg, ComfyUI, engine giọng (tự tải, không commit)
```

## Đã kiểm thử và chưa kiểm thử

Đã chạy thật trên Linux không GPU:

- Toàn bộ dây chuyền với giọng VieNeu-TTS thật trên CPU, phụ đề Việt và Nhật, dựng 45 cảnh có chuyển cảnh và nhạc nền (âm lượng ra đúng -14 LUFS), thumbnail, giao diện web, trình cài VieNeu.
- Bước duyệt kịch bản, và thêm một ngôn ngữ thứ ba (tiếng Hàn) chỉ bằng `languages.json`.
- Phần gọi ComfyUI với một ComfyUI thật chạy CPU: lấy ảnh, lấy file nhạc, báo lỗi.
- Chuyển cảnh, tông màu, phụ đề chạy màu và cảnh dùng clip video (với một clip mẫu) trong bản dựng 24 cảnh.
- Cả tám workflow được ComfyUI thật chấp nhận (đúng node, đúng kiểu dữ liệu, đúng tên file model). Chúng dựng theo template chính thức của ComfyUI và tên file đã đối chiếu với Hugging Face.

Chưa chạy được trong môi trường viết code, cần bạn thử trên máy thật:

- Sinh ảnh và nhạc thật: không có GPU nên chưa lần nào chạy model Qwen-Image-2.1, FLUX 3 Klein, Z-Image, Wan 2.2 hay ACE-Step ra kết quả; tốc độ và chất lượng trên máy bạn chưa đo.
- Tải FLUX 3 Klein bằng token Hugging Face (ở đây không có token).
- `run.bat` và các trình cài trên Windows (FFmpeg, ComfyUI, PyTorch CUDA).
- AivisSpeech, VOICEVOX và F5-TTS Vietnamese (viết theo tài liệu API của từng engine).
- Gọi Claude API thật (chưa có key để thử) và đăng nhập, upload YouTube.
- Mã hoá NVENC.
