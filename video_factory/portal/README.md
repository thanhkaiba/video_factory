# Portal trên Firebase

Trang quản trị chạy trên Firebase Hosting, điều khiển các máy worker (máy có card đồ họa chạy Video Factory)
từ bất kỳ đâu. Worker tự kết nối ra Firebase để nhận lệnh, nên không cần mở cổng hay IP tĩnh.

API key, đăng nhập Claude Code / Codex, token YouTube và Facebook **vẫn nằm trên máy worker**. Portal chỉ
thấy những gì màn hình của app hiển thị.

## Cài đặt một lần

1. Tạo dự án ở <https://console.firebase.google.com> và chuyển sang gói **Blaze** (trả theo mức dùng; các hàm
   cấp khoá cho máy cần gói này, mức dùng của một người thường nằm trong hạn mức miễn phí). Bật:
   - **Authentication** → Sign-in method → Google.
   - **Realtime Database** (chọn vùng gần bạn). Ghi lại địa chỉ dạng
     `https://TEN-DU-AN-default-rtdb.asia-southeast1.firebasedatabase.app`.
   - **Storage** (video đi qua đây). 
2. Project settings → General → thêm một **Web app**, chép phần cấu hình vào `portal/public/portal-config.js`
   (chạy `python portal/build.py` một lần để tạo file này từ mẫu). Nhớ có `storageBucket`.
3. Cài công cụ và triển khai:

   ```
   npm install -g firebase-tools
   firebase login
   cd video_factory/portal
   firebase use --add            # chọn dự án vừa tạo
   (cd functions && npm install)
   python build.py               # chép giao diện của app vào portal/public
   firebase deploy --only hosting,database,storage,functions
   ```

4. Mở địa chỉ Hosting vừa triển khai, đăng nhập Google.

## Ghép một máy worker: server cấp khoá riêng cho từng máy

1. Trên portal: **Quản lý máy** → đặt tên, chọn vai trò → *Tạo mã ghép nối*. Server tạo một khoá riêng cho máy
   đó và hiện **mã ghép nối** đúng một lần (server chỉ giữ dấu vân tay của khoá, không giữ khoá).
2. Trên máy worker: Video Factory → Cài đặt → **Portal trên cloud** → dán mã vào ô *Mã ghép nối*, tích *Bật kết
   nối*, Lưu. Tên máy, vai trò, địa chỉ cơ sở dữ liệu và kho file đều nằm trong mã.

Máy không có mã hợp lệ thì không đăng nhập được và không đọc được gì. Mỗi máy một mã; lộ mã thì bấm **Thu hồi**
trên portal: máy đó mất quyền ngay (cả phiên đang chạy), các máy khác không bị ảnh hưởng.

### API key, token, file JSON nằm trên server

Máy đã ghép bằng mã **đọc key từ server khi cần và chỉ giữ trong bộ nhớ**, không ghi xuống đĩa của nó:

- Ngăn `gpu`: key nhà cung cấp ảnh/giọng/tiếng động (Replicate, ElevenLabs, Freesound, Hugging Face...). Mọi máy
  của bạn đọc được.
- Ngăn `ai`: key Claude API, file `client_secret` của YouTube, ứng dụng Meta, và đăng nhập YouTube / Facebook của
  từng kênh. **Chỉ máy có vai trò AI đọc được**; máy dựng bị luật từ chối.
- Trang portal (và mọi tài khoản đăng nhập) không đọc được ngăn nào. Chỉ ghi vào được.

Đưa key lên: trên một máy đang có sẵn key (máy cũ), Cài đặt → Portal trên cloud → Chuyển kênh giữa các máy →
tích "Gửi kèm API key..." và "Gửi kèm đăng nhập YouTube và Facebook" → Đẩy lên server. Đổi key trên server thì
các máy nhận key mới trong vòng 5 phút.

## Hai loại worker

Mỗi máy chọn vai trò ở Cài đặt → Portal trên cloud → "Vai trò của máy này":

- **Máy dựng (GPU):** giữ kênh và hàng đợi, làm giọng, ảnh, tiếng động, dựng video. Không cần đăng nhập
  Claude Code / Codex: mọi việc AI (viết, duyệt kịch bản, đạo diễn, trả lời bình luận...) được gửi sang máy AI.
- **Máy AI:** là máy giữ mọi đăng nhập. Đăng nhập Claude Code / Codex (hoặc nhập API key) và kết nối YouTube,
  Facebook của các kênh ở máy này. Nó viết giúp các máy dựng, **tải video lên YouTube / Facebook, lấy số liệu,
  đọc và trả lời bình luận, tạo quảng cáo** thay cho chúng. Không cần card đồ họa. Dùng thiết lập AI của chính nó.
  Video dựng xong đi từ máy dựng sang máy AI qua Firebase Storage (cần nhập tên bucket trên cả hai máy), tải lên
  xong thì file trung gian bị xoá.
- **Cả hai:** một máy làm hết như trước, và cũng viết giúp máy khác khi được hỏi.

Kênh trên máy dựng và kênh trên máy AI được nối với nhau **theo tên kênh**. Cách gọn nhất: máy cũ (đang có đủ
đăng nhập) đổi vai trò thành Máy AI và đẩy kênh lên server kèm "ngừng chạy ở máy này"; máy 4090 lấy kênh về
(không cần kèm đăng nhập). Máy dựng sẽ hiện "đăng qua máy AI: tên-máy" ở phần YouTube của kênh.

Các máy phải ghép cùng một mã chủ sở hữu. Máy dựng thấy máy AI nào đang bật thì gửi việc; không có máy AI nào
bật thì hàng đợi tạm dừng và tự thử lại sau 5 phút. Hết hạn mức AI ở máy AI thì hàng đợi ở máy dựng tạm dừng
đúng như khi chạy một máy.

## Chuyển từ máy đang chạy đầy đủ sang mô hình worker

Máy cũ đang chạy mọi thứ thì làm theo thứ tự:

1. Ghép máy cũ với portal (mục trên), vai trò để "Cả hai".
2. Cài đặt → Portal trên cloud → **Chuyển kênh giữa các máy** → chọn kênh → *Đẩy cấu hình kênh lên server*.
   Thứ được đưa lên: thiết lập kênh, dàn nhân vật và ảnh chân dung, trí nhớ series, nội dung và kế hoạch sách.
   Tích "Gửi kèm đăng nhập YouTube và Facebook" nếu muốn máy nhận khỏi phải đăng nhập lại.
   Tích "Gửi kèm API key của máy này và file client_secret của YouTube" để máy nhận khỏi phải nhập lại key
   (Claude API, Replicate, ElevenLabs, Freesound, Hugging Face, ứng dụng Meta). Máy nhận bấm *Lấy API key về máy này*.
3. Trên máy mới (đã ghép cùng mã chủ sở hữu): cùng mục đó → *Lấy về máy này*.
4. Khi máy mới chạy ổn, quay lại máy cũ đẩy lần nữa với ô **"ngừng chạy các kênh đó ở máy này"**, rồi đổi vai
   trò máy cũ thành "Máy AI", hoặc tắt hẳn.

Video đã làm vẫn nằm ở máy cũ (kênh là phần thiết lập, không phải kho video). Một kênh chỉ nên chạy ở một máy:
kênh đã ngừng ở máy nào thì máy đó không tạo video mới, không tự trả lời bình luận, không tự boost cho kênh ấy.
Muốn chạy lại: bấm "Chạy lại ở máy này".

## Cập nhật portal

Sau mỗi lần app có bản mới: `python build.py` rồi `firebase deploy --only hosting`.

## Ai được làm gì

- Luật của Realtime Database (`database.rules.json`) chỉ cho tài khoản đã đăng nhập đọc và ghi nhánh của chính
  mình (`vf/<uid>`). Người khác đăng nhập vào portal sẽ không thấy máy nào của bạn.
- Mỗi worker đăng nhập bằng khoá riêng do server cấp; luật cơ sở dữ liệu và kho file kiểm tra nó là máy của ai,
  máy nào, vai trò gì, và còn hiệu lực không.
- Worker chỉ nghe nhánh của mã chủ sở hữu đã ghép, chỉ chuyển các yêu cầu tới API của chính nó, và không cho
  đổi phần ghép nối từ xa.
- Đăng nhập kênh và API key (khi bạn chọn gửi kèm) nằm ở nhánh `vfs/<uid>` mà luật khoá hoàn toàn: trang portal
  và mọi tài khoản đăng nhập đều không đọc được, chỉ worker có khoá service account mới lấy được. Phần ghép nối
  của từng máy (khoá service account, mã chủ sở hữu) không bao giờ được gửi lên.
- File (ảnh bìa, video) do worker tải lên Storage, mở bằng đường dẫn có mã bí mật; không ai liệt kê được.

## Giới hạn của giai đoạn này

- Mỗi worker có kênh và hàng đợi riêng; portal chọn một máy để điều khiển. Chưa có hàng đợi chung chia việc
  giữa nhiều máy.
- Kết nối YouTube / Facebook bằng đăng nhập phải làm tại máy worker (trang đăng nhập quay về `localhost`).
- Gửi file từ portal lên worker giới hạn khoảng 6 MB (giọng mẫu, ảnh tham khảo); sách lớn thì nạp tại máy.
- Tắt worker thì portal vẫn mở được nhưng không thao tác được cho tới khi máy bật lại.
