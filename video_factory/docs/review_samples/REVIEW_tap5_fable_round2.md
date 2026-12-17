# Tập 5 (Rơm Vàng, project 47): review vòng 2, commit 720d7db

Người review chỉ đọc và chạy thử trên bản sao: không chạy Flow, không gọi 4090, không tốn credit, không sửa repo hay file nào dưới `D:/VideoFactory` ngoài file này.

Đã làm:
- đọc `git show 720d7db`;
- chạy 55 bài test của `test_flow_guard.py` và `test_flow_pack.py` (đều qua);
- chạy `python -m app.staging_check 47`;
- dựng lại toàn bộ prompt bằng code đã commit vào một thư mục tạm (`scratchpad/rev/pack2`) và so với `packtry`;
- chạy thử bước dàn cảnh mới (`_apply_stage`, `reframe(fix=True)`) trên một bản sao của storyboard.

## Kết luận ngắn

1. **Phần lớn lỗi vòng 1 đã sửa đúng:** B1, B2, B6, B7, B10, B11, B12 đạt. B3, B8, B9, B13, 1.3 sửa được một phần. B4, B5 đúng về code nhưng chưa chạy trên dữ liệu thật lần nào.
2. **Có một lỗi mới nghiêm trọng ở bước dàn cảnh:** dàn cảnh lại Tập 5 bằng code mới làm mất "Cường (áo trắng)" ở cảnh 64 và các cảnh quanh đó, và bộ kiểm tra không báo gì. **Chưa được dàn cảnh lại Tập 5 bằng code này.**
3. **Sau commit này, không còn prompt nào dùng ảnh đám đông** (trước là 10). Mọi người ngoài 2 Character giờ chỉ được tả bằng chữ, tức là xa hướng (b) hơn trước.
4. **Hai bộ kiểm tra mới dùng được, ít báo giả, nhưng sót nhiều.** Con số "20 prompt lỗi" không còn đúng: code đã commit báo 10.
5. **Trước khi tiêu 50 credit:** hai clip thử (s004, s020) không cần dàn cảnh lại. Cần sửa tay ba chỗ trong chữ, quyết chuyện người đóng thế, và vẽ ảnh dàn cảnh cho hai clip đó.

---

## 1. Từng lỗi vòng 1 đã sửa chưa

| Lỗi | Kết quả | Ghi chú |
|---|---|---|
| B1 ghế tre là vật ngăn | **Đạt** | `dividers()`; không còn prompt nào nhắc ghế tre |
| B2 hai vật ngăn, báo giả | **Đạt** | mỗi shot một vật ngăn |
| B3 ảnh đám đông theo góc khác | **Một phần** | xem N4 |
| B4 duyệt ảnh theo tên | **Đạt về code** | xem N3: rút duyệt cả ảnh vẫn đúng |
| B5 người vẽ sẵn mất nhận dạng | **Chưa kiểm được** | không prompt nào đi qua đoạn code này (xem N3) |
| B6 người ở mép quầy | **Đạt** | bà Sửu cảnh 38–39 giờ là "in front of" |
| B7 shot một người | **Đạt** | s040, s058, s060 có câu về quầy. s158 shot 1 vẫn không có: bà Sửu đứng ngoài đầu quầy, đúng theo dữ liệu |
| B8 đường nhìn qua quầy | **Một phần** | người ngoài đầu quầy không còn bị xếp phía. Hướng máy quay vẫn không xét (xem N2) |
| B9 "phía máy quay" lệch ảnh nền | **Một phần** | xem N2 |
| B10 cảnh chèn mượn ảnh | **Đạt** | s003 lấy ảnh "sau quầy"; s077 giữ ảnh riêng |
| B11 lời tả bị cắt cụt | **Đạt** | 0/81 prompt còn "seen from )" |
| B12 người ngoài khung ở `at_thing` | **Đạt** | s003, s171 sạch |
| B13 hai loại ánh sáng | **Một phần** | s056: các shot đã thống nhất "night", nhưng câu âm thanh nền vẫn ghi "cold dusk". `prompt_check` bắt được |
| 1.3 danh từ chung | **Một phần** | xem N5 |
| 1.4 người đóng thế giống Cường | **Đạt, nhưng gây lệch trong Tập 5** | xem N6 |

### Lỗi mới và lỗi còn lại, xếp theo mức nặng

**N1. Dàn cảnh lại làm mất nhân vật có trang phục.** `sets.py:1039-1044` (`one_body`), `sets.py:1099`, `sets.py:1649` (`_autofix`)
- `one_body` giữ tên được nhắc **sau cùng**, không ưu tiên tên có trang phục. Danh sách "phải có mặt" (`want`) của nhiều cảnh lại chứa cả "Cường" lẫn "Cường (áo trắng)". `_autofix` so tên nguyên văn (`if w in here`), thấy thiếu một tên thì thêm vào, và `one_body` xoá tên kia.
- Trường hợp hỏng, chạy `sets.reframe(bản sao, fix=True)` trên project 47:
  - Có 16 ghi chú kiểu "scene 63: Cường must be in the picture but was never placed - put at spot 'stool_by_phone'".
  - Cảnh 64 (clip s064, cận cảnh "Cường (áo trắng)"): sau khi chạy chỉ còn "Cường" ngồi ở ghế cạnh máy (7.0, 9.6); "Cường (áo trắng)" biến mất.
  - `staging_check` trên kết quả này **không báo gì** cho cảnh 64.
- Hậu quả nếu dùng: nhân vật chính của shot không có mặt, `flow_pack` coi là "ở nơi khác", và Character dùng là Cường áo lính thay vì áo trắng.
- Chạy `_apply_stage` không kèm `_autofix` cũng sai kiểu khác: cảnh 56–63 còn "Cường" đứng ở chỗ máy điện thoại, mất "Cường (áo trắng)" đang đứng chờ.
- Bài test `test_flow_guard.py:240` chỉ thử trường hợp tên có trang phục đến sau.
- Cách sửa: coi hai tên là một người ở `_autofix`, và `one_body` luôn giữ tên có trang phục.

**N2. Câu "quầy nằm giữa máy quay và bà Tư" chọi với chính shot.** `flow_pack.py:351` (`sides_of` lấy máy quay của ảnh nền) và `sides_words`
- Code giờ tính theo chỗ đặt máy của ảnh nền. Với ảnh "looking_south_west" (vẽ từ phía khách, nhìn ra đường), bà Tư nằm **sau lưng** máy quay, lệch 158°.
- Trường hợp hỏng: s034, cả hai shot. Prompt viết "seen past Ba Tu's shoulder in the near foreground" và "Ba Tu is at the right edge near the camera", rồi viết tiếp "The worn plank counter is between the camera and Ba Tu".
- Tôi đếm được 17 cảnh có máy quay dàn cảnh và máy quay của ảnh nền nằm khác phía quầy (15, 19, 34, 35, 41, 68, 70, 78, 132–135, 144, 148–150, 155). Phần lớn không sinh câu chọi nhau, nhưng đều là dấu hiệu ảnh nền không phải góc của shot.
- Gốc của chuyện này là ảnh nền "looking_*" không vẽ từ chỗ máy quay của shot. Chữ không chữa được; ảnh dàn cảnh theo góc máy mới chữa được.

**N3. Không còn prompt nào dùng ảnh đám đông.** `flow_pack.py:493-510` (`DRAWN`, `write_crowd_spec`)
- Bản dựng lại: 0 prompt có `# place: lang_rom_crowd_...`. Thư mục đang dùng có 10.
- 8 ảnh bị rút duyệt: s009, s062_v2, s070, s134, s146, s156, s160_v2, s162. Đều là clip đã được chấp nhận.
- Lý do rút: `DRAWN` so cả câu chữ `sides`. Lần này câu chữ đổi từ "camera's side" sang "in front of", và người đóng thế đổi (N6), nên mô tả khác đi dù ảnh vẫn đúng.
- Hệ quả:
  - Đoạn code B5 (`painted_words`, `short_look`) chưa chạy trên dữ liệu thật lần nào.
  - Mỗi lần sửa câu chữ của `sides_words` sẽ rút duyệt hàng loạt.
  - `plan()` ghi thẳng vào `crowd/approved.json`. **Chạy `plan()` trên thư mục đang dùng sẽ xoá các duyệt này.** Nên sao lưu `approved.json` trước, hoặc chỉ chạy trên bản sao.
- Nên so theo chỗ đứng và danh sách người, không so câu chữ.

**N4. Ảnh đám đông của s141 vẫn vẽ bà Sửu vào shot không có bà.** `flow_pack.py` trong `plan()` (đoạn dựng `spec`) và `crowd_spec`
- `crowd_spec(view=)` đã bỏ cảnh 143 khi tính chỗ đứng: bà Tư giờ đúng ("on the right, close to the camera, with the back to the viewer").
- Nhưng danh sách `people` vẫn có bà Sửu với chỗ đứng rỗng. Người vẽ sẽ đặt bà "cạnh những người khác" trong ảnh của shot 1 và 2, nơi kịch bản không có bà.
- Nên loại khỏi ảnh những người không có mặt trong cảnh nào cùng góc với ảnh, hoặc tách shot 3 thành clip riêng.

**N5. Đổi danh từ chung thành tên: có chỗ đổi sai, nhiều chỗ lọt.** `flow_pack.py:178-211` (`NOUN`, `name_people`), `prompt_check.py:24-26` (`PERSON`)
- Đổi sai: s004, "the thin old man" thành "Nguoi lang 2". Ông này được tả "short with a small round paunch"; chữ "thin" khớp nhầm với "a thin wispy white goatee". Hàm `fits()` tìm tính từ ở bất cứ đâu trong lời tả.
- Lọt cả hai lớp (không đổi được, cũng không bị bắt) vì tính từ không có trong danh sách: "The big man" (10 prompt), "The burly man" (5), "the village man" (s016, s066), "a stooped old man" (s040), "a man" (3 prompt), "the young woman's" (s131).
- Tôi đếm: 9 prompt bị bắt đúng, khoảng 17 prompt khác còn danh từ chung mà không bị bắt.
- Câu mới của `sides_words` tự đưa thêm "the customers' side" và "the keeper's side" vào gần như mọi prompt ở quán. Đây cũng là danh từ chung chỉ người. Tôi không có bằng chứng Flow sẽ vẽ thêm khách vì nó, nhưng nên dùng mốc vật ("the road side", "the shelf side") cho chắc.

**N6. Đổi người đóng thế làm lệch người giữa các clip của Tập 5.** `flow_pack.py` (`stand_ins`)
- "village man in the queue" trước là Người làng 4, giờ là Người làng 6 (52 tuổi, áo khoác lính kaki, răng vàng).
- Clip đã chấp nhận s005, s009, s062, s070 có Người làng 4. Clip làm lại s004, s011, s020, s038, s066 sẽ có Người làng 6. Cùng một hàng người, cách nhau vài giây, mà khác người.
- Với tập sau thì đúng. Với Tập 5 cần chủ chọn: giữ Người làng 4 cho khớp các clip cũ, hay đổi và chấp nhận lệch.

**N7. Bộ kiểm tra clip báo "thiếu người" sai ở hai trường hợp.** `flow_check.py:158-162` (cuối hàm `judge`)
- Cảnh chèn bàn tay có danh sách người (cảnh 153: bà Tư, Cường): khung chỉ có bàn tay thì báo "thiếu ba tu", "thiếu cuong". Tôi chạy thử `judge()` và ra đúng như vậy.
- Người đứng xa hoặc quay lưng bị AI gọi là "unknown": giờ thành hai lỗi, "thừa 1 người lạ" và "thiếu cuong". Đây đúng là trường hợp s141 ở vòng 1.
- Lời nhắc về phía quầy ghi cứng "the open front, the road" và "inside, by the shelves": đúng với quán bà Tư, chưa chắc đúng với nơi khác.
- Chưa có lần chạy nào với AI thật sau khi sửa.

**N8. Lỗi dàn cảnh không chặn việc gửi clip.**
- `gen_many.py:225-236` chỉ giữ lại clip có lỗi `prompt_check`. Clip có lỗi dàn cảnh (s056, s058, s064...) vẫn gửi được.
- `flow_pack.main()` thoát mã 1 nhưng prompt đã ghi xong từ trước.

**N9. `beside()` và `free_spots()` chỉ che một nửa đường vào.** `sets.py:1020-1053`
- `beside()` đúng: người làng giờ đứng ở (6.3, 8.6), không còn trong lòng quầy.
- `free_spots()` chỉ dùng trong `_autofix`. Khi đạo diễn tự đặt khách vào chỗ "tu_behind_counter" (dữ liệu gốc cảnh 39) thì `_apply_stage` vẫn nhận. Sau khi dàn cảnh lại, cảnh 39–42 và 140–142 vẫn còn lỗi.

---

## 2. `staging_check` và `prompt_check` có đáng tin không

### `staging_check` trên Tập 5: 46 cảnh bị báo
- **Báo đúng: 43 cảnh.**
  - "Cường" có mặt hai lần: 39 cảnh (56–96).
  - Người làng đứng trong lòng quầy: 22 cảnh.
  - Ông già đứng sau quầy: cảnh 39–42.
  - Cường đứng sau quầy: cảnh 96.
- **Chưa rõ: 3 cảnh (140–142), bà Sửu sau quầy.** Lời tả của đạo diễn cho cảnh 140 ghi bà Sửu đứng "before the soot-dark bamboo shelf of clay jars", và cảnh 143 ghi "inside the stall". Có vẻ đạo diễn cố ý cho bà vào trong quán lúc nửa đêm. Nếu vậy đây là báo giả, và cần một cách để đạo diễn nói "người này được phép vào trong".
- **Tỉ lệ báo giả:** 0–3 trên 46, tức dưới 7%.
- **Sót:**
  - Hai người đứng cùng một chỗ: cảnh 34–38 (Lâm hoặc bà Sửu trùng toạ độ với "stooped old village man" ở (7.3, 7.3)). Không được báo.
  - Một người có hai nhãn do hai người làng khác nhau đóng: cảnh 36–42. Chỉ bị bắt gián tiếp ở 39–42.
  - Người che kín người trong khung: cảnh 171. Bước dàn cảnh có in ra 108 dòng cảnh báo loại này nhưng không ai chặn.
  - Câu chọi nhau trong chữ của đạo diễn: cảnh 21.
  - Trường hợp N1: nhân vật chính của shot không có mặt.
- Tôi ước lượng nó bắt được khoảng ba phần tư số cảnh có lỗi dàn cảnh mà tôi tự tìm được (46 trên khoảng 55–60). Con số này thô, vì tôi không soát tay cả 171 cảnh.

### `prompt_check` trên bản dựng lại: 10 prompt bị báo
- Con số "20 prompt" trong `packtry/lint.json` đến từ một bản nháp có thêm luật "@tên là phần đầu của tên dài hơn" (10 prompt). Luật đó không có trong code đã commit. Chạy code đã commit ra **10**.
- **Báo đúng: 9/10** là danh từ chung thật (s005, s020, s038, s066, s095, s100, s102, s139, s141). Cái thứ mười (s056, "night and dusk") cũng có lý, vì còn chữ "cold dusk" trong câu âm thanh nền.
- **Tỉ lệ báo giả:** gần 0 trên dữ liệu này.
- **Sót:**
  - Khoảng 17 prompt còn danh từ chung (N5). Riêng luật này sót khoảng hai phần ba.
  - Câu chọi nhau trong một shot: s020 shot 2 ("close-up on Cuong" với "seen from behind"), s034 (N2).
  - Người đổi sai tên (s004).
- Luật tìm dấu ngoặc lệch (`body.count("(") != body.count(")")`) có thể báo giả nếu lời thoại hay lời tả có ngoặc lẻ. Trên Tập 5 không xảy ra.

**Nhận định chung:** hai bộ này báo thì đáng tin, không báo thì chưa yên tâm được. Dùng làm cổng chặn là hợp lý; đừng coi "qua cổng" là "prompt đúng".

---

## 3. Sửa bước dàn cảnh có đúng không, có nên dàn cảnh lại Tập 5 không

**Sửa đúng hướng, nhưng chưa dùng được vì N1.**

**Không dàn cảnh lại cả Tập 5.** Lý do, đo trên bản sao:
- Chạy lại `_apply_stage` với đúng dữ liệu gốc, không sửa gì thêm: chỗ đứng đổi ở 38 cảnh (56–96), máy quay dời ở 11 cảnh (21, 41, 67, 68, 85, 87–90, 96, 135), bố cục khung hình (`layout`) đổi ở 96 cảnh.
- Bước này không cho ra lại kết quả cũ. Khoảng 63 clip đã chấp nhận được làm theo bố cục cũ; đổi dữ liệu dưới chân chúng thì bộ kiểm tra clip sẽ chấm chúng theo bố cục mới.
- Các câu "Must show" của đạo diễn viết cho bố cục cũ, không tự đổi theo.

**Hai clip thử không cần dàn cảnh lại.** Cảnh 4, 20, 21 không nằm trong 46 cảnh lỗi.

**Nếu về sau cần sửa dữ liệu cho các clip làm lại khác** (s038, s056, s058, s060, s064 có lỗi dàn cảnh trong khung), làm theo cách hẹp:
1. Sửa N1 trước.
2. Sao `storyboard.json` ra thư mục tạm.
3. Trên bản sao, sửa tay dữ liệu gốc `sets.staged_raw`: bỏ nước đi của "Cường" trần ở chỗ máy (mục 55, 58 và các mục tương tự), bỏ nước đi đưa ông già vào "tu_behind_counter" (mục 38), sửa Cường ở mục 95.
4. Chạy `_apply_stage` trên bản sao, **không** bật `fix`.
5. So từng cảnh với bản gốc. Chỉ chép về các trường `staged`, `layout`, `things`, `horizon` của đúng những cảnh thuộc clip sẽ làm lại. Mọi cảnh khác giữ nguyên.
6. Chạy `staging_check`, rồi đọc lại "Must show" của các cảnh đó xem còn khớp bố cục mới không.
7. Sao lưu `storyboard.json` trước khi chép về.

Lưu ý cho bước 5: máy quay của cảnh 21 (shot 2 của s020) có dời khi chạy lại. Đó là thêm một lý do không đụng vào cảnh của hai clip thử.

---

## 4. Việc tiếp theo trước khi tiêu 50 credit

Theo thứ tự:

1. **Không chạy `plan()` trên `D:/VideoFactory/flow_tap5`** khi chưa sao lưu `crowd/approved.json` và `prompts/` (N3). Bốn prompt viết tay s004, s011, s016, s020 cũng sẽ bị ghi đè.
2. **Chủ quyết người đóng thế cho Tập 5** (N6): giữ Người làng 4 hay đổi sang Người làng 6. Tôi nghiêng về giữ Người làng 4 trong Tập 5 cho khớp các clip đã có, và đổi từ tập sau.
3. **Sửa tay ba chỗ trong chữ của hai clip thử:**
   - s020 shot 1: "the old man in indigo" thành tên người đóng thế. Hiện prompt này đang bị `prompt_check` giữ lại.
   - s020 shot 2 (cảnh 21): bỏ câu chọi nhau giữa "close-up on Cuong" và "Cuong ... seen from behind".
   - s004: "Nguoi lang 2" đang thay nhầm cho "the thin old man".
4. **Vẽ ảnh dàn cảnh cho s004 và s020 trên 4090** (miễn phí). Đây vẫn là phần chưa làm của hướng (b), và hiện bản dựng không còn ảnh đám đông nào. Với s020: quầy ở tiền cảnh, hai người làng và lưng Cường phía ngoài quầy.
5. **Chấm hai ảnh đó trước khi đưa lên Flow.** `flow_check` hiện chỉ nhận file video; cần thêm một lối cho ảnh tĩnh. Sửa N7 trước để nó không báo giả.
6. **Hỏi giá trên tài khoản Mac:** tạo Character và tải Scene có tốn credit không. Chỉ hỏi, chưa bấm.
7. Khi đủ sáu việc trên mới chạy: s004 (khoảng 15–18 credit) rồi s020 (khoảng 21–25), mỗi clip một lần. Tiêu chí đạt giữ như vòng 1.

Nếu chủ muốn thử ngay mà không chờ ảnh dàn cảnh: chữ bây giờ tốt hơn vòng 1 (gọi phía theo nơi chốn, không theo máy quay). Nhưng một lần thử chỉ bằng chữ vẫn không cho biết gì về hướng (b), và sẽ tiêu gần hết 50 credit.

Việc không gấp, làm sau lần thử: N1, N2, N4, N5, N8, N9, và đo `flow_check` trên khoảng 60 clip đã chấp nhận.

## Những gì tôi không kiểm được
- Không chạy Flow: phản ứng của Flow với câu chữ mới là suy đoán.
- Không chạy `flow_check` với AI thật: phần N7 dựa trên chạy `judge()` với dữ liệu giả.
- Không soát tay đủ 171 cảnh, nên tỉ lệ sót của `staging_check` là ước lượng.
- Bản dựng lại của tôi dùng cờ `--narrator-elevenlabs` để ra đúng 81 clip như `packtry`; nó khác `packtry` ở đúng một prompt (s056).

## Tóm tắt

- **Đã sửa đúng:** B1, B2, B6, B7, B10, B11, B12. Sửa một phần: B3, B8, B9, B13, 1.3. B4 và B5 chưa chạy trên dữ liệu thật.
- **Lỗi mới nặng nhất (N1):** `one_body` cùng `_autofix` làm mất "Cường (áo trắng)" khi dàn cảnh lại (cảnh 64), và `staging_check` không báo. Chưa được dàn cảnh lại Tập 5 bằng code này.
- **N3:** sau commit không prompt nào còn dùng ảnh đám đông; 8 ảnh của clip đã chấp nhận bị rút duyệt vì đổi câu chữ. Đừng chạy `plan()` trên thư mục đang dùng khi chưa sao lưu.
- **N6:** người đóng thế đổi từ Người làng 4 sang Người làng 6, lệch với các clip đã có. Chủ cần chọn.
- **Hai bộ kiểm tra:** báo giả thấp (`staging_check` 0–3 trên 46; `prompt_check` gần 0 trên 10), nhưng sót nhiều: khoảng 17 prompt còn danh từ chung. Con số đúng là 10 prompt lỗi, không phải 20.
- **Trước khi tiêu credit:** hai clip thử không cần dàn cảnh lại. Sửa tay ba chỗ chữ ở s004 và s020, vẽ ảnh dàn cảnh cho hai clip trên 4090, chấm ảnh, hỏi giá tạo Character trên tài khoản Mac.
