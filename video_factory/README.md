# Video Factory

Xưởng làm video YouTube/Facebook tự động, chạy trên máy của bạn. AI viết kịch bản, rồi app vẽ ảnh và clip, đọc giọng, dựng video, làm thumbnail và Short, sau đó đăng lên kênh. Bạn duyệt ở những bước đã bật duyệt.

Giao diện web: `http://127.0.0.1:8765`. Mỗi kênh có một không gian riêng gồm Tổng quan, Video, Bài đăng, Nhân vật, Bình luận, Lịch đăng và Thiết lập.

## Cài đặt (Windows)

1. Cài **Python 3.12**, nhớ tick *Add python.exe to PATH*.
2. Chép thư mục `video_factory` ra một đường dẫn ngắn, không dấu, không khoảng trắng, ví dụ `D:\VideoFactory`.
3. Bấm đúp **`run.bat`**. Lần đầu app tự tạo môi trường Python rồi mở trình duyệt.
4. Làm theo trang **Bắt đầu** trong app:
   - đăng nhập Claude Code;
   - cho app phân tích máy;
   - cài FFmpeg và các model cần dùng;
   - kết nối YouTube;
   - tạo kênh đầu tiên.

Muốn cập nhật thì chạy `update.bat`, hoặc `upgrade.bat` nếu muốn xoá luôn các file code cũ. Cả hai đều giữ nguyên `data/` và `tools/`.

## Kết nối (làm một lần)

| Dịch vụ | Cách kết nối |
|---|---|
| **AI** (viết, duyệt, xem ảnh) | Claude Code hoặc Codex đã đăng nhập trên máy, hoặc Claude API key. Chọn ở **Cài đặt**; mỗi kênh có thể chọn riêng. |
| **YouTube** | Tạo OAuth client loại *Desktop app* trong Google Cloud (bật YouTube Data API v3), dán JSON vào **Cài đặt**. Sau đó vào từng kênh bấm *Kết nối YouTube*. |
| **Facebook Page** | Kết nối ở trang **Nhân sự** của kênh. App đăng video, reel và bài ảnh lên Page. |
| **ElevenLabs, Replicate, fal, OpenAI…** | Nhập API key ở trang **Nhân sự** (menu chung). |
| **Google Flow** | Đặt `flow_url` (dự án Flow) trong Thiết lập kênh. App điều khiển Chrome bằng Playwright để vẽ ảnh, miễn phí. |
| **GPU thuê** (Vast.ai + R2) | **Cài đặt → GPU thuê**: nhập key Vast.ai và khoá R2. Máy yếu vẫn làm được việc nặng (ảnh, clip, lip sync), chỉ tính tiền theo giờ thuê. |

Ảnh thumbnail tuỳ chỉnh chỉ lên YouTube khi kênh đã xác minh số điện thoại.

## Loại kênh

Chọn ở **Thiết lập kênh → Loại nội dung**:

| Loại | App làm gì |
|---|---|
| **Kiến thức** | AI tìm hiểu trên web (có nguồn), viết kịch bản; một AI khác duyệt độ chính xác. |
| **Truyện kể** | Truyện có nhân vật lặp lại (trang **Nhân vật**). Mỗi cảnh là một clip ngắn có lời thoại. Xem [LUONG.md](LUONG.md) cho luồng Google Flow và trang Timeline. |
| **Tin tức** | Tin trong 2–3 ngày gần nhất, có ngày và nguồn. |
| **Chuyển thể sách** | Tải sách lên, AI chia tập và kể lại. |
| **Sub video** | Lấy video nước ngoài, dịch và gắn phụ đề, ghi nguồn. |
| **Truyện audio** | Đưa mp3 và link gốc. Whisper nghe, AI dịch, ElevenLabs đọc, Flow vẽ nền riêng, chèn nhạc ru. App tự đăng và cắt Short. |

## Bài đăng (bài ảnh cho Facebook)

Trang **Bài đăng** của kênh làm bài ảnh kể chuyện xưa:

1. Gõ ý tưởng hoặc để trống, bấm **AI viết và vẽ bài mới**.
2. AI viết status và 2 câu thoại ngắn cho hai nhân vật của kênh.
3. Flow vẽ cảnh theo ảnh toàn thân của hai nhân vật, mất khoảng 3–4 phút.
4. App tự xoá dấu Google trên ảnh, đặt bong bóng chữ vào chỗ trống gần người nói (không che mặt) và chèn logo kênh.
5. Bạn kéo bong bóng, đuôi bong bóng hoặc logo nếu lệch, sửa chữ và status ngay trên trang.
6. Bấm **Đăng Facebook**. Không bài nào tự đăng.

YouTube chưa có API cho bài đăng cộng đồng, nên bài lên YouTube phải đăng tay trong Studio.

## Các bước duyệt

Mỗi kênh tự chọn những bước cần bạn duyệt: kịch bản, ảnh và clip, video cuối. Bỏ hết thì kênh chạy từ chủ đề tới lúc đăng mà không dừng. Mỗi lần app chờ bạn đều có thông báo ở chuông.

Video luôn được khai báo là nội dung AI. Nếu tắt các bước duyệt, bạn vẫn nên xem lại video thường xuyên.

## Kết nối Agent ngoài qua MCP

App hỗ trợ **Model Context Protocol (MCP)** (18 tools + 5 resources) để Claude Code, Antigravity, Cursor, Codex, Claude Desktop kết nối trực tiếp mà không phải chạm tay vào SQLite:

- **Streamable HTTP:** `http://127.0.0.1:8765/mcp` (xem snippet kết nối tại `GET http://127.0.0.1:8765/api/mcp/info`).
- **stdio:** `python -m app.mcp_server` (hoặc `python -m app --mcp` / `VideoFactory.exe --mcp`; tự proxy vào app đang chạy nếu có, hoặc dùng `--direct --data-dir <thư mục data>`).

Xem chi tiết cấu hình cho từng agent tại [docs/MCP.md](docs/MCP.md).

## Thư mục

```
app/              web app (FastAPI) và giao diện (app/static)
  pipeline/       kịch bản, giọng, ảnh, phụ đề, dựng (FFmpeg), thumbnail, YouTube, Facebook, truyện audio
  posts.py        Bài đăng: viết, vẽ, xoá dấu Flow, đặt bong bóng, đăng Facebook
  flowdraw.py     vẽ ảnh bằng Google Flow
  setup/          kiểm tra máy và trình cài đặt
flowtools/        công cụ Playwright điều khiển Google Flow
engine_workers/   script chạy trong môi trường riêng của từng engine giọng
workflows/        workflow ComfyUI (ảnh, clip, nhạc)
languages.json    cấu hình ngôn ngữ (thêm ngôn ngữ mới không cần sửa code)
providers.json    danh sách và giá các dịch vụ API
tests/            kiểm thử: python -m unittest discover tests
../gpubox/        ảnh Docker cho GPU thuê (ở thư mục gốc của repo)
data/             kênh, video, cài đặt, đăng nhập (tự tạo, không commit, cần sao lưu)
tools/            FFmpeg, ComfyUI, model, engine giọng (tự tải, không commit)
```

## Gặp trục trặc

| Hiện tượng | Cách xử lý |
|---|---|
| `run.bat` báo không có Python | Cài Python 3.12 (tick *Add to PATH*) rồi chạy lại |
| Cổng 8765 đã bị dùng | Sửa `"port"` trong `data\settings.json` |
| Tải model báo lỗi 401/403 | Nhập token Hugging Face ở **Cài đặt** và chấp nhận điều khoản của model trên huggingface.co |
| Lỗi ComfyUI khi sinh ảnh | Xem `data\comfyui.log`; thường do thiếu model hoặc hết VRAM |
| Đăng YouTube báo hết hạn mức | App tự đăng lại khi hạn mức mở lại, khoảng 15:10 giờ Việt Nam |

## Bản quyền và đóng gói

- Bản chạy thử dùng được 1 ngày trên mỗi máy.
- Cấp mã cho một máy bằng lệnh `python make_license.py <ngày-hết-hạn> <mã-máy>`. Mã máy hiện trên banner của app.
- `build.bat` (hoặc workflow GitHub *Build Windows exe*) đóng gói thành `VideoFactory.exe`.
- Đặt secret `VF_LICENSE_SECRET` giống nhau khi build và khi cấp mã.
