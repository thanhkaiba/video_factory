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

### Đã ghép là thành worker vĩnh viễn

Ngay khi máy kết nối thành công bằng mã ghép nối, nó bị **khoá thành worker**:

- không tắt được kết nối tới portal và không quay lại chế độ chạy độc lập được;
- chỉ làm video khi server còn chấp nhận nó: bị thu hồi trên portal là ngừng ngay; mất liên lạc với server quá 30
  phút thì tạm ngừng, có mạng lại là tự chạy tiếp;
- mã ghép nối chỉ thay được bằng một mã hợp lệ khác do portal cấp.

### Bản exe không còn chế độ chạy độc lập

Bản đóng gói (exe) **chỉ chạy như worker**: mở lên mà chưa ghép thì chỉ có màn hình dán mã ghép nối; không tạo, dựng,
đăng video hay trả lời bình luận được cho tới khi ghép xong. Kênh, video và cài đặt đang có trên máy được giữ
nguyên và dùng lại ngay sau khi ghép.

**Trước khi phát hành bản exe này:** portal phải đang chạy và bạn phải sẵn sàng cấp mã cho từng máy. Máy nào tự cập
nhật lên bản này sẽ ngừng làm video cho tới khi được dán mã. Chạy từ mã nguồn (để phát triển) vẫn chạy độc lập
được.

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

## Mỗi máy là một worker đầy đủ

Mọi máy đều làm trọn việc: viết kịch bản, làm giọng, ảnh, tiếng động, dựng video, đăng lên YouTube / Facebook,
trả lời bình luận. Không cần đăng nhập gì trên từng máy: nó lấy từ server

- API key các nhà cung cấp, key Claude API, file `client_secret` của YouTube, ứng dụng Meta;
- đăng nhập YouTube / Facebook của từng kênh;
- **đăng nhập Claude Code:** trên một máy có trình duyệt chạy `claude setup-token`, dán dòng nó in ra vào Cài đặt →
  "Token Claude Code". Token dùng được một năm và tính vào gói thuê bao của bạn;
- **đăng nhập Codex:** API key cho Codex, hoặc nội dung file `~/.codex/auth.json` của một máy đã đăng nhập bằng
  ChatGPT. Codex tự gia hạn đăng nhập khi chạy; bản đã gia hạn được ghi lại lên server.

Nhập các giá trị này một lần trên máy cũ rồi đưa lên server bằng "Gửi kèm API key" (mục dưới). Máy vẫn phải cài
sẵn lệnh `claude` / `codex` (trang Bắt đầu của app cài giúp).

Lưu ý: nhiều máy dùng chung một gói thuê bao thì dùng chung hạn mức của gói đó. Với Codex đăng nhập bằng ChatGPT,
hai máy cùng gia hạn một lúc có thể làm bản của nhau hết hiệu lực; nhiều máy thì nên dùng API key cho Codex.

Một kênh chỉ chạy ở một máy (máy đã "Lấy về"). Hai máy làm hai kênh khác nhau thì dựng song song.

## Chuyển từ máy đang chạy đầy đủ sang mô hình worker

Máy cũ đang chạy mọi thứ thì làm theo thứ tự:

1. Ghép máy cũ với portal (mục trên), vai trò để "Cả hai".
2. Cài đặt → Portal trên cloud → **Chuyển kênh giữa các máy** → chọn kênh → *Đẩy cấu hình kênh lên server*.
   Thứ được đưa lên: thiết lập kênh, dàn nhân vật và ảnh chân dung, trí nhớ series, nội dung và kế hoạch sách.
   Tích "Gửi kèm đăng nhập YouTube và Facebook" nếu muốn máy nhận khỏi phải đăng nhập lại.
   Tích "Gửi kèm API key của máy này và file client_secret của YouTube" để máy nhận khỏi phải nhập lại key
   (Claude API, Replicate, ElevenLabs, Freesound, Hugging Face, ứng dụng Meta). Máy nhận bấm *Lấy API key về máy này*.
3. Trên máy mới (đã ghép cùng mã chủ sở hữu): cùng mục đó → *Lấy về máy này*.
4. Khi máy mới chạy ổn, quay lại máy cũ đẩy lần nữa với ô **"ngừng chạy các kênh đó ở máy này"**, rồi tắt máy cũ
   hoặc để nó chạy các kênh khác.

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

## Giữ chi phí Firebase ở mức thấp nhất

Cần gói Blaze (vì các hàm cấp khoá), nhưng mức dùng được giữ nhỏ để nằm trong phần miễn phí:

- Portal hỏi lại một danh sách mà không có gì đổi thì worker chỉ trả lời "như cũ" (vài chục byte), không gửi lại
  cả danh sách. Tab ẩn đi thì không hỏi; không có video đang chạy thì hỏi thưa hơn.
- Ảnh trong danh sách được gửi ở cỡ nhỏ (khoảng 20 KB thay vì 130 KB mỗi ảnh).
- Video xem trong portal là bản xem trước nhẹ (480 px), nhỏ hơn bản gốc khoảng mười lần; mở lại cùng video thì dùng
  lại bản đã có, không tải lên lần nữa. Bản gốc chỉ đi khi bạn bấm link tải.
- File worker đưa lên Storage cho portal tự xoá sau 36 giờ; file chuyển video giữa hai máy xoá ngay sau khi dùng.

Nên làm thêm trong Google Cloud console: đặt **cảnh báo ngân sách** (ví dụ 5 USD/tháng), và thêm một quy tắc vòng đời
cho bucket Storage "xoá đối tượng cũ hơn 3 ngày" làm lưới an toàn phòng khi một worker tắt trước khi kịp dọn.

## Giới hạn của giai đoạn này

- Mỗi worker có kênh và hàng đợi riêng; portal chọn một máy để điều khiển. Chưa có hàng đợi chung chia việc
  giữa nhiều máy.
- Kết nối YouTube / Facebook bằng đăng nhập phải làm tại máy worker (trang đăng nhập quay về `localhost`).
- Gửi file từ portal lên worker giới hạn khoảng 6 MB (giọng mẫu, ảnh tham khảo); sách lớn thì nạp tại máy.
- Tắt worker thì portal vẫn mở được nhưng không thao tác được cho tới khi máy bật lại.
