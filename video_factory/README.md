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
| Model Z-Image Turbo | nút Cài | khoảng 21 GB, cần GPU NVIDIA từ 12 GB VRAM |
| VieNeu-TTS (tiếng Việt) | nút Cài | chạy CPU, 25 giọng có sẵn, nhân bản giọng từ mẫu 3-8 giây |
| F5-TTS Vietnamese (tiếng Việt) | nút Cài | nhân bản giọng, cần giọng mẫu và lời thoại của nó |
| AivisSpeech / VOICEVOX (tiếng Nhật) | tải ở trang chủ rồi mở ứng dụng | app tự nhận khi engine chạy ở cổng 10101 / 50021 |
| Font Việt, Nhật | nút Cài | chưa tải thì dùng font có sẵn của Windows |

Tab **Cài đặt**: nhập Anthropic API key, và nội dung `client_secret.json` của Google (OAuth client loại *Desktop app*, đã bật YouTube Data API v3).

## Quy trình

1. **Kênh**: tạo kênh, chọn ngôn ngữ, định dạng (video dài 16:9 hoặc Short 9:16), giọng đọc, phong cách ảnh, rồi bấm *Kết nối YouTube*.
2. **Video**: nhập chủ đề (mỗi dòng một video) hoặc nhờ Claude gợi ý. Video chạy lần lượt qua kịch bản, giọng đọc, ảnh, thumbnail, dựng.
3. **Duyệt**: xem video, sửa từng cảnh (lời, cách đọc, prompt ảnh), sửa thumbnail, tiêu đề, mô tả. Bấm *Dựng lại* thì chỉ phần đã sửa được làm lại.
4. **Đăng**: *Duyệt & đăng YouTube*. Có thể hẹn giờ công khai theo kênh hoặc theo từng video.

Mặc định video phải được bạn duyệt trước khi đăng, và luôn được khai báo là nội dung AI. YouTube từ chối kiếm tiền và có thể xoá kênh với nội dung AI làm hàng loạt theo cùng một khuôn, nên hãy xem lại từng video và cho mỗi kênh một định dạng riêng.

## Dùng model ảnh khác

Dựng workflow trong ComfyUI với model bạn muốn, gõ `%PROMPT%` vào ô prompt (tuỳ chọn thêm `%NEGATIVE%`, `%SEED%`, `%WIDTH%`, `%HEIGHT%`, `%STEPS%`), chọn *Export (API)* và lưu file `.json` vào thư mục `workflows/`. Sau đó chọn workflow đó ở tab Cài đặt. Workflow không có placeholder vẫn dùng được: app tự tìm ô prompt, seed và kích thước qua node sampler.

## Nhạc nền

Chép file nhạc vào `data/music/<mood>/` với mood là `calm`, `dramatic`, `upbeat`, `mysterious`, `emotional` hoặc `epic`. Claude chọn mood theo nội dung; nhạc tự nhỏ lại khi có giọng đọc. Thư mục trống thì video chỉ có giọng.

## Cấu trúc

```
app/              mã nguồn web app (FastAPI) và dây chuyền
  pipeline/       script (Claude), tts, images (ComfyUI), subtitles, render (FFmpeg), thumbnail, youtube
  setup/          kiểm tra hệ thống và trình cài đặt
engine_workers/   script chạy trong venv riêng của từng engine giọng
workflows/        workflow ComfyUI dạng API
data/             video, cấu hình, font, nhạc, giọng mẫu (tự tạo, không commit)
tools/            FFmpeg, ComfyUI, engine giọng (tự tải, không commit)
```

## Đã kiểm thử và chưa kiểm thử

Đã chạy thật trên Linux không GPU: toàn bộ dây chuyền với ảnh giả lập, giọng VieNeu-TTS thật trên CPU, phụ đề Việt và Nhật, dựng 45 cảnh có chuyển cảnh và nhạc nền (âm lượng ra đúng -14 LUFS), thumbnail, giao diện web, trình cài VieNeu, giao thức gọi ComfyUI (với server giả lập).

Chưa chạy được trong môi trường viết code, cần bạn thử trên máy thật:

- `run.bat` và các trình cài trên Windows (FFmpeg, ComfyUI, PyTorch CUDA).
- Workflow `z_image_turbo.json` với ComfyUI thật. Tên file model đã đối chiếu với kho Hugging Face, nhưng đồ thị node viết theo template chính thức mà chưa chạy thử.
- AivisSpeech, VOICEVOX và F5-TTS Vietnamese (viết theo tài liệu API của từng engine).
- Gọi Claude API thật (chưa có key để thử) và đăng nhập, upload YouTube.
- Mã hoá NVENC.
