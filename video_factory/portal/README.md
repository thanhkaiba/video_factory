# Portal trên Firebase

Trang quản trị chạy trên Firebase Hosting. **Kênh, hàng đợi video và API key nằm trên server**; các máy worker
(máy chạy Video Factory) chỉ nhận việc. Worker tự kết nối ra Firebase, nên không cần mở cổng hay IP tĩnh.

## Trang quản trị (không cần máy nào bật)

Đăng nhập là vào thẳng trang quản trị, gồm 4 trang:

- **Video**: thêm video vào hàng đợi chung (gõ chủ đề, hoặc để AI tự chọn; kênh chuyển thể sách thì lấy tập tiếp
  theo; kênh Sub video thì quét nguồn). Danh sách cho biết video nào đang chờ máy, máy nào đang làm, tới bước nào.
  Video chờ duyệt kịch bản / chờ duyệt video: bấm **Mở** để vào thẳng màn hình của máy đang giữ video đó.
- **Kênh**: tạo, sửa kênh trên server. Mỗi kênh có cấu hình mặc định: chất lượng (HD / Full HD), nguồn ảnh,
  model ảnh ComfyUI, giữ mặt nhân vật, nhạc, giọng đọc, AI viết/duyệt, cùng mọi thiết lập nội dung, hiệu ứng,
  YouTube, Facebook như trong app. Mục **Máy được chạy kênh này**: "Mọi máy đủ điều kiện" (tự lọc) hoặc chỉ các
  máy bạn tích. Bảng bên dưới cho biết từng máy đủ hay thiếu gì (thiếu model, chưa có API key, card yếu...).
  *Lấy kênh từ một máy*: một máy đang bật đưa mọi kênh của nó lên server (kèm nhân vật, sách, đăng nhập kênh).
- **Máy**: mọi máy và trạng thái: **Sẵn sàng**, **Đang làm** (video nào, bước nào), **Đang cài đặt**, **Tắt**.
  Bấm vào một máy: phần cứng, model/giọng/công cụ đã có, kênh chạy được. Bấm **Cài / Tải** để máy tải model hay
  cài công cụ (máy chuyển sang "Đang cài đặt" và không nhận video mới cho tới khi xong; xem log ngay trên trang).
  *Điều khiển máy này* mở giao diện đầy đủ của máy đó (nút "← Quản trị" ở góc dưới để quay lại).
- **Key & provider**: nhập/thay/xoá API key các nhà cung cấp, key Claude, token Claude Code, Codex, file YouTube,
  ứng dụng Meta, token Hugging Face. Chỉ ghi được, không đọc lại; các máy nhận key mới trong vòng 5 phút.

### Máy nhận việc thế nào

Máy rảnh (không còn video nào của riêng nó trong hàng đợi, không đang cài đặt) cứ 20 giây xem hàng đợi chung và nhận
video cũ nhất của một kênh mà nó **được phép** và **đủ điều kiện** chạy. Hai máy không bao giờ nhận cùng một video.
Nhận xong, máy lấy bản sao kênh về (thiết lập, nhân vật, kế hoạch sách, đăng nhập kênh) rồi làm như video của chính
nó; tiến độ được ghi ngược lên server. File video nằm lại trên máy đã dựng (portal xem bản xem trước nhẹ khi cần).

Chất lượng và model ảnh của kênh thắng cài đặt riêng của máy, chỉ trong lúc làm video của kênh đó.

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

   Project mới: hàm `workerToken` cần quyền ký token, nếu không máy worker nhận lỗi 500 và log ghi
   `iam.serviceAccounts.signBlob denied`. Cấp một lần cho tài khoản dịch vụ của Functions
   (`<số-dự-án>-compute@developer.gserviceaccount.com`) vai trò **Service Account Token Creator** trên chính nó:
   Google Cloud console → IAM & Admin → Service Accounts → tài khoản đó → Permissions → Grant access. Thay đổi
   có hiệu lực sau 1–2 phút.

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

Kênh trên server thì máy nào được phép và rảnh cũng làm được video của kênh: nhiều máy dựng song song cùng một kênh.
Kênh chỉ có trên một máy (chưa đưa lên server) thì chỉ máy đó chạy.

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

Sau mỗi lần app có bản mới: `python build.py` rồi `firebase deploy --only hosting,database`.

Hàng đợi chung, trạng thái và khả năng của máy cần **bản app mới trên máy worker**: máy chạy bản cũ vẫn điều khiển
được từ trang Máy nhưng không nhận video từ hàng đợi chung và không báo mình có model gì.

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

- Kênh trên server không tự trả lời bình luận và không tự boost Facebook (mỗi máy giữ bản sao kênh nên việc tự động
  bị tắt để không làm trùng). Trả lời / boost thủ công vẫn làm được trong màn hình của máy giữ video.
- Nhân vật, ảnh chân dung, sách, giọng mẫu sửa trên một máy (Điều khiển máy này), rồi đẩy kênh đó lên server lần nữa.
- Kênh Sub video: hai máy quét nguồn cùng lúc có thể lấy trùng một video nguồn.
- Kết nối YouTube / Facebook bằng đăng nhập phải làm tại máy worker (trang đăng nhập quay về `localhost`).
- Gửi file từ portal lên worker giới hạn khoảng 6 MB (giọng mẫu, ảnh tham khảo); sách lớn thì nạp tại máy.
- Tắt worker thì portal vẫn mở được nhưng không thao tác được cho tới khi máy bật lại.
