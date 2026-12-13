# Video Factory

Xưởng làm video YouTube tự động, chạy trên máy của bạn: Claude viết kịch bản và prompt ảnh, model local sinh ảnh, giọng đọc local theo ngôn ngữ (tiếng Việt, tiếng Nhật), tự chèn phụ đề, hiệu ứng, nhạc nền, làm thumbnail và đăng lên nhiều kênh YouTube.

## Hướng dẫn cài đặt (Windows)

### Máy cần có

- Windows 10 hoặc 11 bản 64-bit, có mạng.
- Card NVIDIA để sinh ảnh local (từ 12 GB VRAM; 24 GB để dùng model tốt nhất) với driver mới. Máy không có card NVIDIA vẫn chạy được phần kịch bản, giọng đọc, dựng và đăng, còn ảnh thì lấy từ ComfyUI của máy khác trong mạng.
- Ổ đĩa trống: khoảng 100-120 GB cho cấu hình đầy đủ trên card 24 GB (ComfyUI, model ảnh, nhạc, clip AI).

### Bước 1: cài Python

Tải **Python 3.12** ở https://www.python.org/downloads/ , khi cài nhớ tick *Add python.exe to PATH*. (Bỏ qua cũng được: `run.bat` sẽ thử cài bằng winget.) Nên dùng 3.12 vì các thư viện AI có sẵn bản cài cho phiên bản này.

### Bước 2: lấy chương trình

Tải mã nguồn nhánh `claude/ai-video-generation-system-mai7kt` từ GitHub (nút *Code* → *Download ZIP*), giải nén và chép thư mục `video_factory` ra một đường dẫn ngắn, không dấu, không khoảng trắng, ví dụ `D:\video_factory`. Ổ chứa thư mục này cũng là nơi model được tải về, nên chọn ổ còn nhiều chỗ.

### Bước 3: bấm đúp `run.bat`

Lần đầu nó tạo môi trường Python riêng và cài thư viện (vài phút), rồi mở trình duyệt tại `http://127.0.0.1:8765`. Cửa sổ đen phải để mở trong lúc dùng; đóng nó là tắt chương trình.

### Bước 4: làm theo trang "Bắt đầu" trong chương trình

Lần đầu, chương trình mở thẳng trang **Bắt đầu**: sáu bước, mỗi bước có trạng thái và nút bấm để chương trình tự làm. Trang tự cập nhật khi một bước xong.

1. **Claude Code**: bấm *Cài Claude Code* (chương trình tự cài Node.js nếu thiếu, rồi cài Claude Code). Sau đó bấm *Mở cửa sổ đăng nhập*: một cửa sổ đen mở ra, làm theo hướng dẫn để đăng nhập tài khoản Claude trên trình duyệt, xong đóng cửa sổ đó và bấm *Kiểm tra đăng nhập*. Từ đây chương trình dùng Claude Code để phân tích máy, viết và duyệt kịch bản, không cần API key.
2. **Phân tích cấu hình máy**: bấm *Nhờ Claude Code phân tích máy*. Chương trình gửi thông số GPU, VRAM, RAM, CPU, ổ đĩa trống cùng danh mục model; khoảng nửa phút sau hiện đề xuất (model ảnh, độ phân giải, nhạc, clip AI) kèm lý do cho từng lựa chọn.
3. **Cài và tải**: bấm *Cài và tải tất cả*. Chương trình tự cài FFmpeg, ComfyUI (kèm PyTorch) và tải các model được chọn. Với card 24 GB là khoảng 85 GB, có thể mất vài giờ tuỳ mạng. Tải bị ngắt thì bấm lại, nó tải tiếp.
4. **Giọng đọc**: bấm *Cài* ở VieNeu-TTS cho tiếng Việt. Tiếng Nhật: bấm *Mở trang tải* để tải AivisSpeech, cài và mở ứng dụng đó lên; chương trình tự nhận khi nó đang chạy.
5. **YouTube** (làm sau cũng được): xem Bước 5 bên dưới.
6. **Tạo kênh đầu tiên**.

Xong thì bấm *Hoàn tất*. Trang này luôn mở lại được ở menu bên trái.

Cài tay thay cho bước 1 nếu muốn: cài Node.js LTS từ https://nodejs.org , rồi trong Command Prompt chạy `npm install -g @anthropic-ai/claude-code` và `claude`.

### Bước 5: kết nối YouTube (làm một lần)

1. Vào https://console.cloud.google.com , tạo một project.
2. *APIs & Services* → *Library* → bật **YouTube Data API v3**.
3. *OAuth consent screen*: chọn *External*, điền tên ứng dụng và email, thêm chính tài khoản Google của bạn vào *Test users*.
4. *Credentials* → *Create credentials* → *OAuth client ID* → loại **Desktop app** → tải file JSON về.
5. Mở file JSON bằng Notepad, chép toàn bộ nội dung, dán vào trang **Cài đặt**, mục YouTube, bấm Lưu.

Dùng một project cho mọi kênh. Theo tài liệu Google, khi màn hình đồng ý còn ở chế độ *Testing* thì đăng nhập hết hạn sau 7 ngày; chuyển sang *In production* để không phải kết nối lại hằng tuần.

### Bước 6: kênh và video đầu tiên

1. Trang **Tất cả kênh** → *Tạo kênh*: đặt tên, chọn ngôn ngữ, định dạng, giọng đọc (bấm *Nghe thử giọng*), phong cách ảnh. Lưu.
2. Trong kênh, bấm *Kết nối YouTube* và đăng nhập.
3. Mục **Video**: nhập một chủ đề, bấm *Tạo video*. Chương trình sẽ báo khi cần bạn duyệt kịch bản, khi hỏi ảnh tham khảo và khi video dựng xong.
4. Video đầu tiên nên để chế độ *Riêng tư* (mặc định) để kiểm tra trước khi công khai.

Muốn thử nhanh trước khi tải model: ở **Cài đặt** đổi *Nguồn ảnh* sang *Giả lập* và chọn engine giọng *Giả lập* cho kênh; cả dây chuyền chạy với ảnh và tiếng giả trong chưa đầy một phút.

### Máy thứ hai

Chép thư mục `video_factory` (không cần `data` và `tools`) sang máy kia và làm lại từ Bước 1; trang Bắt đầu sẽ dẫn bạn qua từng bước. Claude Code sẽ phân tích máy đó và đề xuất cấu hình riêng. Nếu máy đó không có card NVIDIA: trên máy có card, thêm `--listen` vào ô *Tham số thêm khi bật ComfyUI*; trên máy kia, nhập `http://<IP máy có card>:8188` vào ô *Địa chỉ ComfyUI*.

### Cập nhật và sao lưu

- Cập nhật: đóng cửa sổ `run.bat`, bấm đúp **`update.bat`**. Nó tải bản mới nhất, thay các file chương trình và giữ nguyên `data` (kênh, video, cài đặt, đăng nhập YouTube) và `tools` (ComfyUI, model, giọng đọc). Xong thì chạy lại `run.bat`. Nếu bạn đã sửa `languages.json`, bản cũ được lưu ở `data\languages.truoc-cap-nhat.json`; workflow bạn tự thêm vào `workflows/` vẫn còn, nhưng workflow có sẵn mà bạn sửa trực tiếp sẽ bị thay, nên hãy lưu bản sửa dưới tên file khác.
- Nâng cấp sạch: **`upgrade.bat`** giống `update.bat` nhưng **xoá luôn các file code cũ không còn trong bản mới** (dùng `robocopy /MIR`), nên không để lại file thừa. Vẫn giữ nguyên 100% `data` (kênh, video, cài đặt, hạn dùng thử/`license.key`) và `tools` (model, giọng đọc). Dùng `upgrade.bat` khi muốn thay toàn bộ code cho gọn; dùng `update.bat` khi chỉ muốn chồng bản mới lên. Cả hai đều **không** tạo bản mới và **không** reset đồng hồ dùng thử.
- Sao lưu: thư mục `data` chứa kênh, video, cài đặt và đăng nhập YouTube. Không chia sẻ thư mục này cho người khác.

### Khi gặp trục trặc

| Hiện tượng | Cách xử lý |
|---|---|
| `run.bat` báo không có Python | Cài Python 3.12 (tick *Add to PATH*), mở lại `run.bat` |
| Bấm *Cài Claude Code* báo lỗi | Cài Node.js LTS từ nodejs.org, đóng cửa sổ đen, chạy lại `run.bat` rồi bấm cài lại |
| *Kiểm tra đăng nhập* báo chưa đăng nhập | Bấm *Mở cửa sổ đăng nhập* và hoàn tất đăng nhập trong cửa sổ đen trước |
| Tải model báo lỗi 401/403 | Model đó cần token Hugging Face: xem mục Hugging Face bên dưới |
| Video dừng ở bước sinh ảnh với lỗi ComfyUI | Mở `data\comfyui.log` xem lỗi; thường là thiếu file model (trang Hệ thống) hoặc hết VRAM (chọn workflow nhẹ hơn ở Cài đặt) |
| Cài PyTorch lỗi | Ở Cài đặt, đổi *Bản PyTorch CUDA* (cu128 cho driver mới; cu126 cho driver cũ hơn) rồi bấm cài ComfyUI lại |
| Giọng tiếng Nhật không có danh sách giọng | AivisSpeech chưa mở, hoặc chưa tải giọng nào trong ứng dụng đó |
| Cổng 8765 đã có chương trình khác dùng | Sửa `"port"` trong `data\settings.json`, chạy lại |

## Giao diện

Giao diện được thiết kế lại theo bộ quy tắc của skill `ui-ux-pro-max`: màu theo token ngữ nghĩa cho cả nền sáng và tối (nút đổi ở góc phải), biểu tượng SVG một bộ thống nhất thay cho emoji, viền focus rõ khi dùng bàn phím, hộp thoại đóng bằng Esc và giữ focus bên trong, nút hiện trạng thái đang xử lý, trạng thái trống có hướng dẫn, cảnh báo khi rời trang còn thay đổi chưa lưu, và tôn trọng thiết lập giảm chuyển động của hệ điều hành.

Bố cục giống một bảng điều khiển phát hành: menu bên trái, trang chính là **Tất cả kênh** (bảng các kênh kèm số video, số chờ duyệt, đã đăng, lượt xem). Bấm vào một kênh để vào không gian riêng của kênh đó:

- **Tổng quan**: số liệu của kênh, những video đang chờ bạn xử lý, trạng thái kết nối YouTube.
- **Video**: tạo video mới cho kênh và danh sách video, lọc theo trạng thái.
- **Lịch đăng**: video đã hẹn giờ và đã đăng.
- **Thiết lập kênh**: ngôn ngữ, giọng đọc, nội dung, hiệu ứng, YouTube.

Ngoài ra có **Hàng đợi sản xuất** (video của mọi kênh), **Hệ thống** và **Cài đặt** cho máy đang chạy.

## Chọn AI: API key, Claude Code hoặc Codex

Ở trang **Cài đặt** chọn ai làm phần việc AI:

- **Claude API**: nhập Anthropic API key.
- **Claude Code**: dùng chương trình dòng lệnh `claude` đã đăng nhập sẵn trên máy (không cần API key). Cài: `npm install -g @anthropic-ai/claude-code`, chạy `claude` một lần để đăng nhập.
- **Codex**: dùng chương trình dòng lệnh `codex` đã đăng nhập sẵn. Cài: `npm install -g @openai/codex`, chạy `codex` một lần để đăng nhập.

Có hai vai trò, chọn riêng được:

1. **AI viết kịch bản**: viết kịch bản, tiêu đề, mô tả, từ khoá, mô tả ảnh, và xem ảnh để loại ảnh hỏng.
2. **AI duyệt kịch bản**: một agent thứ hai đọc kịch bản như một biên tập viên: soát độ chính xác, câu mở đầu, chỗ lặp và thừa, lời cho giọng đọc, mô tả ảnh, độ trung thực của tiêu đề và thumbnail, rủi ro nội dung. Nó chấm điểm, nêu từng lỗi, người viết sửa theo, rồi kết quả hiện trong màn hình duyệt kèm danh sách "cần bạn kiểm chứng". Nên chọn nhà cung cấp khác với AI viết (ví dụ viết bằng Claude, duyệt bằng Codex) để có góc nhìn độc lập. Bật tắt theo từng kênh.

## Thông báo

Khi một video dựng xong, kịch bản cần duyệt, video lỗi hoặc đã đăng, chương trình hiện thông báo ở biểu tượng chuông, phát một tiếng báo ngắn và, nếu bạn bấm "Bật thông báo màn hình" trong bảng chuông, hiện thông báo của Windows qua trình duyệt. Thông báo màn hình cần tab chương trình đang mở (có thể để ở nền); lịch sử thông báo vẫn được lưu để xem lại.

## Thời gian và token mỗi video

Trong cửa sổ chi tiết của mỗi video, dưới khung xem video có một dòng thống kê: **thời gian máy xử lý** (tổng thời gian máy thực sự chạy, không tính lúc đang chờ bạn duyệt) và **số token AI** đã dùng (vào/ra, số lượt gọi). Nếu bạn dùng Claude API, có thêm ước tính chi phí theo đô-la mà API trả về; nếu dùng Claude Code hoặc Codex (gói đăng nhập), không tính tiền ở đây nên chỉ hiện số lượt gọi và token. Số liệu cộng dồn qua các lần chạy lại.

## Giới hạn sử dụng và đóng gói (nếu muốn chia sẻ app)

**Hạn sử dụng (khoá theo máy).** Mỗi bản app tự chạy thử **1 ngày** kể từ lần mở đầu tiên **trên một máy**. Hết hạn thì app chặn tạo video mới cho tới khi có mã bản quyền. Có `data/license.key` hợp lệ thì app chạy tới ngày trong mã.
- Mốc bắt đầu dùng thử được ghi vào **nhiều nơi**: thư mục `data`, `%APPDATA%\VideoFactory` và **Registry** (`HKCU\Software\VideoFactory`), lấy mốc **sớm nhất**. Nên **xoá `data` hay cài lại vào thư mục khác KHÔNG reset lại thời gian dùng thử** — muốn reset phải xoá cả ba nơi trên cùng một máy. (Cài sang một máy vật lý khác thì được 1 ngày mới, điều này không chặn được với app chạy offline.)
- Mở `app/license.py`, đổi `_SECRET` thành chuỗi ngẫu nhiên riêng (giữ bí mật). Đổi `TRIAL_DAYS` nếu muốn khác 1 ngày.
- **Mỗi máy có một "mã máy"** (hiện trên banner trong app, dạng 12 ký tự, có nút *Chép mã máy*). Người dùng gửi mã máy cho bạn.
- Cấp mã khoá đúng máy đó: `python make_license.py 2026-12-31 ABC123DEF456` → in ra một **dòng mã bản quyền**. **Gửi dòng mã đó** cho người dùng (không cần gửi file); họ **dán vào ô "Dán mã bản quyền" trên banner** rồi bấm *Kích hoạt*. Gia hạn = gửi mã mới ngày xa hơn.
- Cấp mã chạy **mọi máy** (ví dụ cho chính bạn): `python make_license.py 2026-12-31` (không kèm mã máy). Lưu ý mã này chép đi đâu cũng chạy nên ít an toàn.
- Mọi thứ đều ký HMAC kèm mã máy, nên: sửa ngày, đổi mã máy, hay **chép nguyên thư mục (cả `data`) sang máy khác đều không chạy** — máy mới báo "bản quyền/bản dùng thử thuộc máy khác" và cần mã riêng. (Vẫn đúng với điều kiện gửi bản `.exe`; nếu gửi `.py` thì người ta đọc được `_SECRET` và tự ký mã máy của mình — xem phần giới hạn.)

**Đóng gói / giấu mã nguồn.** Chạy `build.bat` trên máy Windows (cần sẵn Python): nó dùng PyInstaller gói app thành `dist\VideoFactory\VideoFactory.exe` — người dùng chạy file `.exe`, không thấy mã `.py` ở dạng dễ đọc.
- Bản `.exe` là một **thư mục cài riêng** (`dist\VideoFactory`). `data` và `tools` (model, giọng đọc) nằm **ngay cạnh file exe**, và được giữ lại khi tắt/mở lại.
- `build.bat` kèm sẵn **`install.bat`** trong `dist\VideoFactory`. Người dùng bấm `install.bat` lần đầu: nó **hỏi đường dẫn thư mục app cũ** (kéo thả thư mục vào cửa sổ là ra đường dẫn), rồi **tự chép `data` + `tools` (model) sang** để khỏi tải lại vài GB — để trống rồi Enter nếu muốn bắt đầu mới. Xong nó mở app luôn. Những lần sau bấm `install.bat` hoặc `VideoFactory.exe` đều được.

**Không có máy Windows? Build exe bằng GitHub Actions.** Dự án có sẵn workflow `Build Windows exe`.
1. Trên GitHub: *Settings → Secrets and variables → Actions → New repository secret*, tên `VF_LICENSE_SECRET`, giá trị là chuỗi bí mật của bạn (dài, ngẫu nhiên).
2. *Actions → Build Windows exe → Run workflow*. Nó chạy trên máy Windows của GitHub: nhét secret vào bản build, đóng gói, **tự chạy thử exe** (bật lên gọi `/api/state` xem có sống không), rồi để file **`VideoFactory-windows`** (zip) ở mục *Artifacts* để tải về.
3. Gửi zip đó cho người dùng.

**Gen key trên Linux (hoặc máy bất kỳ).** `make_license.py` là Python thuần, chạy đâu cũng được; chỉ cần **cùng secret** với bản exe. Trên Linux:
```
VF_LICENSE_SECRET='chuỗi-bí-mật-giống-hệt-trên-GitHub' python make_license.py 2026-12-31 MÃMÁY
```
→ in ra dòng mã bản quyền cho đúng máy đó; gửi dòng mã cho người dùng dán vào app. Bỏ `MÃMÁY` nếu muốn mã chạy mọi máy. Nếu quên đặt `VF_LICENSE_SECRET`, script sẽ cảnh báo là mã không khớp với exe.

**Thành thật về giới hạn kỹ thuật** (để bạn khỏi mất công vào việc không làm được):
- Không thể mã hoá hoàn toàn mã Python. PyInstaller gói mã thành bytecode, làm khó đọc hơn nhưng người rất rành vẫn dịch ngược được. Không có cách nào khiến chương trình chạy trên máy người khác mà không sao chép được 100%. Hạn sử dụng + đóng gói chỉ chặn việc chép dùng thông thường.
- Nếu còn gửi dạng `.py`, bất kỳ ai cũng đọc được `_SECRET` hoặc xoá đoạn kiểm tra hạn. Muốn giới hạn có ý nghĩa thì phải gửi bản `.exe` từ `build.bat`.
- **Không chặn được chụp màn hình.** App chạy trong trình duyệt trên máy người dùng; trang web không có quyền cấm phím PrintScreen hay phần mềm quay màn hình của hệ điều hành. Đây là giới hạn của mọi web app, không riêng app này — nên tôi không làm tính năng giả tạo cảm giác an toàn.

## Đăng YouTube tự động

1. Một lần cho cả chương trình: tạo OAuth client loại *Desktop app* trong Google Cloud (bật YouTube Data API v3), dán nội dung `client_secret.json` vào trang Cài đặt.
2. Một lần cho mỗi kênh: vào kênh, bấm *Kết nối YouTube*, đăng nhập Google và chọn kênh. Đăng nhập được lưu trên máy và tự gia hạn.
3. Từ đó video của kênh được đăng thẳng lên kênh YouTube đó kèm tiêu đề, mô tả, từ khoá, thumbnail và phụ đề: khi bạn bấm *Duyệt & đăng*, hoặc tự động ngay khi dựng xong nếu bật "Tự đăng không cần duyệt" trong Thiết lập kênh. Đặt "Giờ công khai mỗi ngày" để video tự xếp lịch.

**Ảnh bìa (thumbnail) không lên?** YouTube **chỉ cho đặt ảnh bìa tuỳ chỉnh khi kênh đã xác minh số điện thoại** (youtube.com/verify). Kênh chưa xác minh thì video vẫn đăng nhưng YouTube dùng ảnh mặc định, và app sẽ báo trong nhật ký + chuông thông báo. Cách xử lý: xác minh số điện thoại cho kênh, hoặc mở chi tiết video bấm **Tải ảnh bìa** rồi tự đặt trong YouTube Studio. App luôn tạo sẵn ảnh bìa (nền AI + chữ), không phải thiếu.

**Người có 3 tay / 6 ngón?** Đây là lỗi cố hữu của model sinh ảnh. App đã: tự thêm các từ chống lỗi tay vào negative prompt, và nếu bật AI kiểm ảnh (cần cấu hình AI) thì Claude soi kỹ bàn tay/ngón rồi sinh lại (mặc định tối đa 2 lần). Giảm thêm bằng cách: bật "AI kiểm ảnh" ở Cài đặt, tăng "số lần sinh lại", tránh cảnh cận cảnh bàn tay trong prompt, và **tắt/giảm "số clip video AI"** vì model video (Wan) làm tay biến dạng khi chuyển động mạnh hơn ảnh tĩnh. Không thể hết 100% — model nào cũng thỉnh thoảng vẽ sai tay.

## Đề xuất cấu hình theo máy

Đầu trang **Hệ thống** có mục *Đề xuất cho máy này*: chương trình đọc GPU, RAM và ổ đĩa còn trống, rồi gợi ý workflow ảnh, độ phân giải, nguồn nhạc, số clip video AI và các model cần tải. Bấm *Áp dụng* để dùng, hoặc *Áp dụng và tải phần còn thiếu*. Mỗi máy chạy một bản sao riêng của thư mục này nên có đề xuất và cấu hình riêng. Máy không có GPU vẫn dùng được bằng cách trỏ "Địa chỉ ComfyUI" sang máy có GPU trong cùng mạng. Các mức đề xuất là quy tắc theo VRAM và RAM, chưa đo trên từng máy.

## Các thành phần có thể cài thêm

Trang **Hệ thống** liệt kê từng thành phần và có nút cài:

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


## Quy trình

Luồng làm phim trên Google Flow, sửa lỗi bằng H3 và trang **Timeline** (xem, duyệt, sửa ảnh, xuất, đăng): xem [LUONG.md](LUONG.md).


1. **Kênh**: tạo kênh, chọn ngôn ngữ, định dạng (video dài 16:9 hoặc Short 9:16), giọng đọc, phong cách ảnh, rồi bấm *Kết nối YouTube*.
2. **Video**: nhập chủ đề (mỗi dòng một video), hoặc để trống và đặt số video ở ô *Thêm video AI tự chọn chủ đề*: AI sẽ tự chọn chủ đề trong các tuyến chủ đề của kênh, tránh trùng với video đã làm.
3. **AI tìm hiểu trên web** về chủ đề đó và ghi lại các ý chính kèm nguồn, rồi **viết kịch bản** dựa trên tài liệu này, kèm tiêu đề, mô tả, từ khoá. Bạn xem và sửa được tài liệu ở màn hình duyệt (mục *Tài liệu AI đã tìm hiểu*).
4. **AI thứ hai duyệt kịch bản**: chấm điểm, nêu lỗi, người viết sửa theo.
5. **Bạn duyệt kịch bản**: sửa tay từng cảnh, xoá cảnh, hoặc viết góp ý và đính kèm ảnh (tối đa 6) rồi bấm *Gửi góp ý, AI viết lại*. AI xem ảnh, viết lại, AI thứ hai duyệt lại, rồi quay về chờ bạn. Lặp lại bao nhiêu lần cũng được; khi ưng thì bấm *Duyệt kịch bản & chạy tiếp*.
6. **Giọng đọc** được tạo.
7. **Hỏi ảnh tham khảo**: trước khi sinh ảnh, chương trình dừng lại hỏi bạn. Có hai cách dùng ảnh của mình:
   - tải ảnh tham khảo: AI xem các ảnh đó, viết ra mô tả phong cách (nét vẽ, bảng màu, ánh sáng, nhân vật) và mô tả này được nối vào prompt của mọi ảnh;
   - ở từng cảnh bấm *Dùng ảnh của tôi* để đặt thẳng ảnh của bạn vào cảnh đó, không sinh ảnh nữa.
   Không cần thì bấm *Không cần, sinh ảnh luôn*.
8. **Sinh ảnh, clip AI, thumbnail, nhạc, dựng video.**
9. **Bạn duyệt video**: xem, sửa từng cảnh (lời, cách đọc, prompt ảnh, ảnh của bạn), đổi nhạc, sửa thumbnail, tiêu đề, mô tả. Bấm *Dựng lại* thì chỉ phần đã sửa được làm lại.
10. **Đăng**: *Duyệt & đăng YouTube*, có thể hẹn giờ.

Các bước 4, 5, 7 và bước duyệt video đều có công tắc riêng trong *Thiết lập kênh*, mục "Các bước duyệt": bỏ chọn bước nào thì bước đó tự chạy qua. Bỏ hết thì kênh chạy tự động hoàn toàn từ chủ đề tới lúc đăng.

Mỗi lần chương trình dừng chờ bạn đều có thông báo. Video luôn được khai báo là nội dung AI. YouTube từ chối kiếm tiền và có thể xoá kênh với nội dung AI làm hàng loạt theo cùng một khuôn, nên nếu tắt các bước duyệt, hãy vẫn xem lại video thường xuyên và cho mỗi kênh một định dạng riêng.

Ảnh tham khảo hiện tác động qua lời mô tả (AI nhìn ảnh rồi mô tả phong cách cho model ảnh), chưa đưa trực tiếp ảnh vào model ảnh làm ảnh mẫu.

## Nội dung kênh và việc AI tự tìm hiểu

Khi tạo kênh, mục *Nội dung kênh* là thứ AI dựa vào cho mọi video:

- **Loại nội dung**: *Kiến thức, thông tin* (AI tìm hiểu trên web, viết theo tài liệu có nguồn, AI duyệt soát độ chính xác) hoặc *Truyện kể, tình huống hư cấu* (AI nghĩ dàn ý cho từng tập: mở đầu, mâu thuẫn, bước ngoặt, kết; viết thành truyện có lời thoại; AI duyệt soát cốt truyện và tính cách nhân vật thay vì soát số liệu). Chọn đúng loại, vì hai loại được viết và duyệt theo cách khác nhau.
- **Kênh nói về gì**, **khán giả**, **giọng văn**.
- **Các tuyến chủ đề**: mỗi dòng một tuyến. Khi bạn để AI tự chọn chủ đề, nó chọn trong các tuyến này.
- **Prompt riêng của kênh**: yêu cầu, phong cách, điều luôn làm hoặc cần tránh (ví dụ "mở đầu bằng một con số gây tò mò").
- **AI tự tìm hiểu trên web** (bật sẵn): trước khi viết, AI tìm trên web, ghi lại 8-15 ý có nguồn và những điểm chưa chắc chắn. Người viết chỉ được dùng số liệu có trong tài liệu này, và AI duyệt kịch bản đối chiếu lại với nó.

Tìm kiếm web chạy qua Claude Code hoặc Claude API. Với Codex, chương trình hỏi thẳng model và ghi rõ trong tài liệu rằng không có tìm kiếm web.

Tài liệu do AI tìm vẫn có thể sai hoặc cũ: màn hình duyệt liệt kê các điểm "cần bạn kiểm chứng", hãy xem trước khi đăng.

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

## Gen qua API (ảnh · giọng · nhạc) thay vì local

Ngoài gen local (ComfyUI, VieNeu/F5…), có thể gen qua API của các bên nổi tiếng — tiện khi máy yếu hoặc muốn chất lượng cao mà không cần GPU.

- Nhập API key một chỗ ở trang **Kết nối** (Replicate, OpenAI, fal.ai, Black Forest Labs, ElevenLabs), kèm trạng thái kết nối của Claude API / Claude Code / Codex.
- **Mỗi kênh chọn riêng** trong **Thiết lập kênh → "AI & nguồn gen cho kênh này"**: AI viết kịch bản, AI duyệt, nguồn ảnh, nguồn nhạc — để trống thì theo **mặc định ở Cài đặt**. Giọng đọc chọn ở mục "Giọng đọc" (có các engine API). Nhờ vậy mỗi kênh dùng được bộ provider khác nhau.
- Danh sách **sắp theo giá rẻ → đắt**, kèm link tới trang giá thật của từng bên. Giá hiển thị là **tham khảo** (lưu trong `providers.json`), vì các bên đổi giá liên tục.
- **Thêm/sửa nhà cung cấp hay giá**: sửa file `providers.json` (cạnh exe hoặc trong thư mục app), không cần sửa code. Mỗi mục có `kind` (image/voice/music), `driver` (replicate, fal, openai_image, bfl, openai_tts, elevenlabs, replicate_music), `model`, `key` (tên khoá API), `price`, `pricing_url`.
- Đã kiểm thử thật đường đi **Replicate** (tạo ảnh FLUX → tải về) trong môi trường phát triển. Các driver khác (fal, OpenAI, BFL, ElevenLabs) viết theo tài liệu API của họ; nếu bên nào đổi API, chỉ cần sửa `providers.json` hoặc báo để cập nhật driver.
- ComfyUI local vẫn là mặc định và **miễn phí**; API tính tiền theo lượt. Lưu ý: clip video AI (Wan) chỉ chạy với ComfyUI local, không qua các API ảnh này.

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

### Trên Windows thật (GitHub Actions, tự chạy lại mỗi lần sửa code)

Bộ kiểm thử `tests/smoke.py` chép thư mục như người dùng, chạy `run.bat` rồi thao tác qua chương trình. Tất cả đều đạt ở lượt chạy gần nhất:

- **`run.bat`** trên Python 3.10, 3.12, 3.13, và trong một thư mục có dấu tiếng Việt lẫn khoảng trắng.
- **Trình cài bằng nút bấm**: FFmpeg, font Việt và Nhật, VieNeu-TTS, F5-TTS Vietnamese, Claude Code, ComfyUI (kèm PyTorch).
- **Dựng video** tiếng Việt và tiếng Nhật với đủ hiệu ứng; phụ đề có hiện trên hình; video tua được trong trình duyệt.
- **Các bước duyệt**: duyệt kịch bản, sửa và xoá cảnh, hỏi ảnh tham khảo, ảnh riêng cho cảnh, dựng lại, đổi nhạc, thông báo.
- **Giọng đọc thật**: VieNeu-TTS và F5-TTS (tiếng Việt), VOICEVOX (tiếng Nhật; AivisSpeech dùng cùng API).
- **ComfyUI**: cả tám workflow được chấp nhận, và dây chuyền chạy qua ComfyUI cho ảnh, clip và nhạc (bằng workflow thử không dùng model, vì máy thử không có GPU).
- **Claude Code**: cài, tìm thấy lệnh, gọi được (máy thử chưa đăng nhập nên nhận đúng thông báo "chưa đăng nhập").

Các lỗi Windows mà bộ kiểm thử này đã bắt được và đã sửa: engine không cài được khi Python trên máy quá mới (giờ các engine chạy trên Python 3.12 do chương trình tự tải), F5-TTS hỏng vì phiên bản PyTorch, tiến trình con sập khi in chữ có dấu, và bấm `run.bat` hai lần.

### Với AI thật (qua Claude Code, trên Linux)

AI tự chọn chủ đề và tìm hiểu trên web, viết kịch bản, AI thứ hai duyệt và sửa, viết lại theo góp ý kèm ảnh, mô tả phong cách từ ảnh tham khảo, kiểm ảnh, phân tích cấu hình máy.

### Chưa kiểm thử được

Máy thử không có card NVIDIA và không có tài khoản của bạn, nên những phần sau chỉ thử được trên máy bạn:

- Sinh ảnh, clip và nhạc bằng model thật (Qwen-Image-2.1, FLUX 3 Klein, Z-Image, Wan 2.2, ACE-Step): workflow đã được ComfyUI chấp nhận nhưng chưa lần nào chạy ra kết quả; tốc độ và chất lượng chưa đo.
- PyTorch bản CUDA và mã hoá NVENC.
- Đăng nhập Claude Code trên Windows (nút *Mở cửa sổ đăng nhập*) và cài Node.js bằng winget.
- Claude API bằng API key, và Codex.
- Đăng nhập và upload YouTube.
- AivisSpeech (đã thử VOICEVOX, cùng API).
