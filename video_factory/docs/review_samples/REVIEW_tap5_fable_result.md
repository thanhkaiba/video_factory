# Tập 5 (Rơm Vàng, project 47): kết quả review độc lập

Người review chỉ đọc và chạy thử trên máy: không chạy Flow, không gọi 4090, không tốn credit, không sửa file nào ngoài file này.
Đã làm: đọc bản tường trình `REVIEW_tap5_fable.md`, đọc code `c16afc2..01945ac` và `flow_check.py`, chạy 28 bài test (đều qua), chạy lại `sides_of` trên cả 171 cảnh của storyboard, so prompt đang dùng với prompt dựng lại, xem 30 khung hình bằng chứng và 6 file `*.check.json`.

## Kết luận ngắn

1. **Nguyên nhân gốc tác giả nêu là đúng hướng nhưng chưa đủ sâu.** "Chỗ đứng chỉ có trong chữ" là đúng. Còn ba nguyên nhân tác giả chưa nêu: dữ liệu dàn cảnh (staging) sai sẵn ở vài cảnh, ảnh đám đông vẽ theo góc máy của cảnh khác, và prompt gọi người bằng danh từ chung ("the young man") nên Flow vẽ thêm người.
2. **Phần sửa bằng chữ trong code có lỗi thật.** Lỗi nặng nhất: prompt của s079 và s081 (đang chờ làm lại) bị thêm một câu sai về cái ghế tre, và bộ kiểm tra chắc chắn báo lỗi giả ở đúng hai clip đó.
3. **Hướng nên làm: ảnh dàn cảnh (b), nhưng mỗi ảnh theo một góc máy, không phải mỗi nơi một ảnh.** Ảnh vẽ miễn phí trên 4090 và được kiểm tra bằng `flow_check` trước khi tốn credit. Chữ (a) chỉ là lớp phụ. Cổng kiểm tra (d) là lưới cuối, phải đo tỉ lệ báo giả trước khi dùng.
4. **Thử 50 credit:** s004 và s020, nhưng thử với ảnh dàn cảnh, không thử chữ đơn thuần.

---

## 1. Nhận định về các nguyên nhân gốc

| # | Tác giả nêu | Nhận định | Bằng chứng |
|---|---|---|---|
| 1 | Chỗ đứng chỉ nằm trong chữ, mỗi clip vẽ riêng | **Đồng ý** | s072 và s139 có ảnh vẽ sẵn bà Tư thì ra đúng; 13/18 clip lỗi có 1–3 người chỉ tả bằng chữ, không clip nào có ảnh đám đông |
| 2 | Prompt không nói ai ở phía nào của quầy | **Đồng ý một phần** | Đúng với s020. Nhưng với s038 thì chính dữ liệu dàn cảnh sai (xem 1.1) |
| 3 | Flow chỉ nhận 2 Character; s141 hai bà Tư vì vừa vẽ sẵn vừa tả lại | **Không đồng ý về s141** | Xem 1.2: ảnh đám đông của s141 vẽ sai chỗ ngay từ đầu |
| 4 | Cảnh chèn (insert) lấy ảnh nơi chốn khác | **Đồng ý** với s003 | s003 dựng lại dùng ảnh "sau quầy" như s001 |
| 5 | Clip H3 làm bằng script tạm, ảnh đầu sai | **Đồng ý phần lớn** | Khung đầu của s016, s056, s079 đã sai chỗ đứng. Riêng s171 khung đầu đúng (2 người), H3 tự chuyển sang một cảnh có người lạ và 2 máy điện thoại |
| 6 | Flow tự trôi (áo s064, mặt già s060) | **Đồng ý, không có cách sửa bằng code** | Chỉ bắt được bằng kiểm tra sau; bộ kiểm tra hiện chưa so quần áo |
| 7 | Không kiểm tra trước khi ghép | **Đồng ý** | `flow_check` chưa được gọi ở đâu ngoài bài test |

### 1.1 Dữ liệu dàn cảnh sai sẵn (tác giả chưa nêu)
Code mới tin tuyệt đối vào `scene.staged.present`. Ở vài cảnh dữ liệu này sai:
- **Cảnh 39 (clip s038):** "stooped old village man" (Người làng 6) được đặt ở (8.5, 7.6), đúng chỗ của bà Tư sau quầy. Prompt dựng lại vì thế viết: "Ba Tu, Nguoi lang 6 beyond it on the far side", tức bảo Flow cho một ông khách vào trong quầy. Cảnh này còn có hai nhãn cho cùng một ông già ("stooped old man in padded jacket" và "stooped old village man"), thành hai người khác nhau, và ông thứ hai chiếm một suất Character.
- **Cảnh 58–66:** có cả "Cường" lẫn "Cường (áo trắng)" ở hai chỗ khác nhau; một người làng đứng ở (7.5, 8.6), tức nằm trong lòng cái quầy.
- **Cảnh 171:** layout đặt lưng Cường (to gấp 3) che kín bà Sửu ở giữa khung, trong khi lời tả ảnh của đạo diễn ghi "exactly one person".
- **Cảnh 21 (shot 2 của s020):** "close-up on Cuong" nhưng điều phải thấy lại ghi "Cuong ... seen from behind". Hai câu chọi nhau.

Chưa có bước nào soát những chỗ này. Sửa ở bước dàn cảnh mới là sửa gốc.

### 1.2 s141 "hai bà Tư": cơ chế thật
- Clip s141 làm lúc 07:59 ngày 12-12. Ảnh đám đông `crowd/s141.png` (06:44) vẽ bà Tư và bà Sửu **đứng ngoài quầy, quay mặt về máy quay, trời sáng ban ngày**, trong khi shot 1 cần bà Tư quay lưng, sát máy quay, phía trong quầy, lúc nửa đêm.
- Lý do: `crowd_spec()` (`flow_pack.py:338-349`) lấy chỗ đứng từ cảnh có nhiều người nhất trong clip. Với s141 đó là cảnh 143, quay từ ngoài đường, ngược hẳn với ảnh nền "sau quầy" của shot 1.
- Flow giữ bà Tư vẽ sẵn ở ngoài quầy, rồi vẽ thêm một bà Tư quay lưng theo lời shot 1. Thành hai bà.
- Sửa "không tả lại người đã vẽ sẵn" (01945ac) không chữa được cơ chế này. Commit 4560be2 (08:16, sau khi clip đã làm) tình cờ chữa cho bà Tư, nhưng bà Sửu vẫn bị vẽ vào ảnh của shot 1, nơi kịch bản không có bà.

### 1.3 Prompt gọi người bằng danh từ chung
30/81 prompt có câu như "the young man behind her", "the old man in indigo", "The two older women", "the stocky woman". Flow không biết đó là ai trong danh sách nên dễ vẽ thêm người.
- s038: "the young man behind her presses his palm over one ear" → trong clip có một ông ria đen mặc áo lính, không có trong kịch bản.
- s020: "the old man in indigo" (ông già 70 tuổi tóc bạc theo lời đạo diễn) trong khi người đóng thế là Người làng 4, 38 tuổi, tóc đen, ria đen.
- 9/18 clip lỗi có loại câu này.

### 1.4 Người làng 4 trông giống Cường
Người làng 4 được tả: "a thick black moustache, black hair parted to the side". Cường: "a thick black moustache", tóc muối tiêu.
- **s066 không phải Cường tóc đen.** Kịch bản cảnh 66 có ba người: Hạnh, "village man in the queue" (= Người làng 4) và Huệ. Ảnh vẽ đúng ba người đó. Người xem tưởng là Cường vì ông này có ria giống Cường.
- s011: Cường quay lưng tóc đen, đứng cạnh Người làng 4 tóc đen ria đen. Nhiều khả năng lời tả ông này lẫn sang Cường. Tôi không chứng minh được, nhưng thay ông này bằng người không ria là việc rẻ và nên làm.

### 1.5 Bảng lỗi của tác giả có hai chỗ chưa chính xác
- s016 và s171 ghi "Bà Tư missing". Theo layout và lời tả của đạo diễn, bà Tư không có trong khung hình của hai cảnh này (s016: "Exactly two people"; s171: "exactly one person"). Trang bằng chứng so với danh sách người có mặt ở quán, không phải người trong khung.
- Lỗi thật của s016 là ông mũ nồi ngồi phía trong quầy; của s171 là người lạ áo đỏ sẫm và 2 máy điện thoại.

---

## 2. Review code `c16afc2..01945ac` và `flow_check.py`

Lỗi xếp theo mức nặng. Mỗi lỗi có chỗ trong code và một trường hợp hỏng cụ thể.

### Nặng

**B1. Cái ghế tre bị coi là "vật ngăn" như cái quầy.** `flow_pack.py:252`
- Điều kiện `0.3 <= h <= 1.3 and max(w, d) >= 2 and min(w, d) <= 1` nhận cả "low split-bamboo bench" (dài 2.2 m, cao 0.4 m).
- Trường hợp hỏng: prompt dựng lại của **s079** và **s081** (cả hai đang chờ làm lại) có câu: "The low split-bamboo bench runs across the near foreground between the camera and the people: Cuong, Ba Tu all stand beyond it". Máy quay ở (3.61, 2.61), ghế ở (9.6, 3.7), cách 6 m về một bên. Câu này sai và có thể làm Flow vẽ thêm một cái ghế chắn trước mặt.
- s134 (cảnh 135) cũng bị: bà Tư đang **ngồi trên** cái ghế đó mà prompt nói bà đứng "bên kia" ghế.

**B2. Bộ kiểm tra chắc chắn báo lỗi giả khi có hai vật ngăn.** `flow_check.py:136-142`
- Mỗi người chỉ có một ô `side`, nhưng được so với từng vật ngăn.
- Trường hợp hỏng: cảnh 79. Với quầy, Cường phải là `camera`; với ghế, Cường phải là `far`. Tôi chạy thử `judge()`: AI trả `camera` thì báo sai phía ghế, trả `far` thì báo sai phía quầy. s079 và s081 làm lại đúng mấy cũng bị báo lỗi.

**B3. `crowd_spec()` đặt người theo góc máy của cảnh khác.** `flow_pack.py:338-349` (code cũ, nhưng là nguyên nhân thật của s141, xem 1.2).
- Dòng mới `"sides": next(...)` (`flow_pack.py:753`) chỉ lấy câu của cảnh đầu tiên có câu. Người đám đông chỉ xuất hiện ở shot sau (bà Sửu ở s141) không có phía nào. Nếu cảnh đầu quay từ phía ngược với ảnh nền thì "camera's side" bị đảo.
- Script vẽ (`crowd_4090.py`) chưa đọc trường này, tác giả đã ghi.

**B4. Duyệt ảnh đám đông theo tên, không theo nội dung.** `flow_pack.py:757`
- Trường hợp hỏng: `crowd/approved.json` đang có "s141". Ảnh được duyệt vẽ theo mô tả cũ (bà Tư ngoài quầy). Mô tả mới đã khác, nhưng ảnh cũ vẫn được dùng, và dòng 760 còn bảo Flow: "Ba Tu is already painted ... draw only there". Shot 1 lại đòi bà Tư quay lưng sát máy quay. Hai lệnh chọi nhau.

**B5. Người đã vẽ sẵn mất luôn đặc điểm nhận dạng.** `flow_pack.py:759-762`
- Sau khi bỏ lời tả, prompt chỉ còn "Ba Tu is already painted in @...", "Ba Suu is already painted in @...". Với hai người vẽ sẵn, Flow không biết hình nào là ai, trong khi các shot vẫn ra lệnh theo tên ("Ba Tu laughs").
- Nên giữ một nhãn ngắn, ví dụ "Ba Tu: the woman in the checked headscarf and lilac blouse", bỏ câu "draw ... exactly as this description".

### Vừa

**B6. Người đứng sát mép quầy bị bỏ khỏi câu "ai phía nào".** `flow_pack.py:264`
- `abs(v) > half`: bà Sửu ở cảnh 38–39 đứng tại x = 7.3, đúng mép quầy (7.3–7.9), nên không được xếp phía nào. Bà là người đang cầm máy, nhân vật chính của shot.

**B7. Cảnh một người không có câu nào về quầy.** `flow_pack.py:244` (`len(framed) < 2`)
- s058 shot 1, s060 shot 1, s158 shot 1, s040 shot 1 đều là cận cảnh một mình bà Sửu. Đây đúng là các clip bà Sửu vào trong quầy hoặc mất hẳn cái quán. Prompt dựng lại của s040, s060, s158 không khác gì prompt cũ về chỗ đứng: phần sửa bằng chữ không chạm tới chúng.

**B8. Không kiểm tra đường nhìn có thật sự đi qua quầy.** `flow_pack.py:257-270`
- Phía được tính chỉ bằng dấu của toạ độ, cộng 1.5 m dư ở hai đầu quầy. Cảnh 130: bà Tư ngồi ghế ở (9.6, 4.2), ngoài đầu quầy, vẫn được ghi "beyond it on the far side". Cảnh 135: Cường tương tự.
- Hướng máy quay cũng không được xét: máy quay quay lưng lại quầy vẫn sinh câu.

**B9. Câu "camera's side" tính theo máy quay dàn cảnh, còn prompt lại bảo nhìn theo ảnh nền.** `flow_pack.py:703-711`
- Trường hợp hỏng: s034 (cảnh 34, 35). Ảnh "looking_south_west" vẽ từ (6.86, 6.38), phía khách. Máy quay dàn cảnh ở (9.48, 8.53), phía bà Tư. Prompt nói vừa "behind them is exactly what that picture shows" vừa "Ba Tu on the camera's side". Tìm thấy 3 cảnh như vậy (s034 ×2, s134).

**B10. `same_place_before` không xét vật cần quay có nằm trong ảnh mượn không.** `flow_pack.py:298-313`, `619-621`
- Đúng với s003 (máy điện thoại lệch 5° so với trục ảnh "sau quầy").
- Có thể hỏng: s077 (cảnh chèn bóng đèn) mượn ảnh của cảnh 74, bóng đèn nằm sau lưng máy quay (lệch 124°).
- Hàm này đổi ảnh nền của 6 clip: s003, s062, s077, s093, s131, s146. Năm clip sau đang ổn; nếu dựng lại để làm lại thì ảnh nền của chúng đổi theo.
- Lỗi nhỏ đi kèm: `flow_pack.py:628` vẫn ghi góc nhìn của cảnh chèn, không phải của ảnh mượn.

**B11. Lời tả Cường bị cắt cụt.** `flow_pack.py:118`, `127`
- Commit 1709e6a thêm câu "never black...", làm chuỗi vượt 420 ký tự. 31/81 prompt giờ kết thúc bằng "the same clothes seen from )". Mất chữ "behind", thừa dấu ngoặc.

**B12. `at_thing()` gắn người ngoài khung hình vào shot.** `flow_pack.py:393-407` (commit 8a81db7)
- Dòng 402 so với người **có mặt ở nơi đó**, không phải người **trong khung**.
- s003 dựng lại: "No person appears in the frame; Cuong stands right at the black rotary-dial telephone ... it is in the shot beside them." Hai câu chọi nhau, ngay trong clip sẽ làm lại.
- s171 và s169: "Ba Tu stands right at the packed-earth road, close enough to touch it", trong khi prompt ghi "Only these 2 people appear" và bà Tư không được tả. s171 cũng đang chờ làm lại.

**B13. Ánh sáng chọi nhau.** `flow_pack.py:448`
- Mẫu tìm "It is night" phân biệt hoa thường; kịch bản viết "it is night:". s056, s079, s081, s083 có cả "dusk, the sky dimming" lẫn "it is night: dark sky".

### `flow_check.judge()` có tin được không?

Trên 6 clip đã chạy: bắt đúng lỗi thật ở s004, s020, s141, s171. Nhưng:
- **Báo giả đã thấy:** s072 (hai cánh tay bị tính là 2 người lạ; đã sửa lời nhắc, chưa chạy lại). s141 (Cường áo may ô đứng xa bị gọi là "người lạ" ở 4 khung; bà Sửu bị báo tóc đen, cái này code mới đã sửa).
- **Mẫu quá nhỏ:** mới thử 2 clip tốt, 1 trong 2 bị báo giả. Chưa biết tỉ lệ báo giả thật.
- **Bỏ sót theo thiết kế:**
  - Thiếu người không bao giờ bị báo, kể cả nhân vật chính của shot (`flow_check.py:108-143`; tôi thử `judge()` với khung không có ai: trả về không lỗi).
  - Quần áo được ghi lại nhưng không so (áo nâu của s064 sẽ lọt).
  - `exp["close"]` tính ra nhưng không dùng.
- **Định nghĩa vòng quanh:** khi máy quay nhìn dọc quầy, lời nhắc là "side 'a' = the side where Ba Tu should be" (`flow_check.py:101-102`). AI không có mốc nào để biết 'a' là bên nào. Nên dùng mốc thật: "phía có kệ chum vại" và "phía đường".
- **Lệch giờ cắt:** khung hình lấy theo giờ trong prompt (`flow_check.py:171`). Flow không cắt đúng giờ đó, nên khung ở 85% của cảnh có thể thuộc shot sau. s141 cảnh 143 bị báo "Hạnh sai phía" thực ra vì Flow không đổi góc máy.
- **Lỗi vặt:** `p['clothes']` thiếu thì văng `KeyError` (`flow_check.py:119`). Cảnh nhân vật ở nơi khác (s085) không được xử lý như `flow_pack` (`flow_check.py:79`).
- **Kỳ vọng sai theo dữ liệu sai:** cảnh 39, bộ kiểm tra sẽ đòi Người làng 6 phải ở trong quầy.

Kết luận: dùng được làm **còi báo để người xem lại**, chưa dùng được làm cổng tự động loại clip.

### Trả lời bốn câu hỏi cụ thể
- **`sides_of`/`sides_words` có đúng hình học không?** Đúng ở trường hợp chính (quầy, máy quay rõ một phía), tức phần lớn trong 46 cảnh có câu. Sai ở ghế tre (B1), mép quầy (B6), đầu quầy (B8), và lệch với ảnh nền (B9).
- **Khử trùng lặp đám đông trong `plan()` có chạy không?** Chạy đúng như viết, nhưng không chữa nguyên nhân thật của s141 (B3, B4) và làm mất nhận dạng (B5).
- **`same_place_before` có bắn nhầm không?** Có thể, khi vật cần quay không nằm trong ảnh mượn (B10).
- **`judge()` có tin được không?** Bắt được lỗi lớn, nhưng có báo giả và bỏ sót như trên.

---

## 3. Hướng tốt nhất

### Cân bốn lựa chọn

| | Được | Mất | Bằng chứng |
|---|---|---|---|
| (a) Thêm chữ | Rẻ, đã có | Flow lờ đi "only N people", "one telephone"; prompt đã rất dài và có câu chọi nhau; không chạm tới cảnh một người | Chưa thử lần nào trên Flow |
| (b) Ảnh dàn cảnh | Vẽ miễn phí; kiểm tra được **trước** khi tốn credit; Flow bám ảnh hơn bám chữ | Phải vẽ theo từng góc máy; người vẽ sẵn không diễn và không xoay được | s072, s139 ra đúng (2/2, mẫu nhỏ). s141 hỏng vì ảnh vẽ sai, không ai kiểm tra |
| (c) H3 từ ảnh đầu | Miễn phí | 46 phút cho 7 giây, 768p; tự bịa cảnh (s171); 5/18 clip lỗi là H3 | 3–4 lỗi do ảnh đầu sai, 1 lỗi do H3 tự bịa |
| (d) Chặn ghép bằng `flow_check` | Bắt lỗi trước khi chủ xem | Chỉ bắt sau khi đã tốn credit; tỉ lệ báo giả chưa đo | 4/4 clip hỏng bị bắt; 1/2 clip tốt bị báo giả |

### Khuyến nghị: làm (b), theo cách sau

**Một ảnh cho mỗi (nơi, thời điểm, góc máy), vẽ từ dữ liệu dàn cảnh, kiểm tra xong mới dùng.**

Khác với đề xuất của tác giả ở ba điểm:
1. **Theo góc máy, không phải "mỗi nơi và thời điểm một ảnh".** Một bức ảnh có một chỗ đặt máy. Thứ dùng chung cho cả nơi và thời điểm là sơ đồ ai đứng đâu; ảnh thì mỗi góc một tấm. Quán bà Tư buổi chiều chủ nhật cần khoảng 3 tấm (sau quầy, từ đường, dọc quầy).
2. **Mỗi clip một phía máy quay.** Không cắt sang góc ngược lại trong cùng một clip (s141 shot 3, s058 shot 2, s038 shot 2 đều hỏng ở chỗ này). Đổi phía thì sang clip mới.
3. **Ai quay lưng trong shot thì vẽ sẵn vào ảnh, không dùng suất Character.** Hai suất Character dành cho người lộ mặt. Việc này cũng tránh chuyện Flow đoán tóc sau gáy của Cường thành đen. Điểm này chưa có bằng chứng, cần thử (xem mục 4).

Luật "không vẽ sẵn người giống Character" (`look_alike`, `flow_pack.py:152-159`: cùng giới, lệch dưới 20 tuổi) đang loại gần hết dân làng, vì ai cũng 38–62 tuổi. Phải nới: cho vẽ sẵn khi người đó quay lưng hoặc đứng xa.

### Làm gì trước, và vì sao

1. **Soát dữ liệu dàn cảnh (chỉ là code, không tốn gì).** Báo lỗi khi: người không phải chủ quán đứng phía trong quầy; ai đó đứng trong lòng một vật; một người có hai nhãn; người đóng thế giống nhân vật chính. Làm trước vì ảnh dàn cảnh vẽ từ dữ liệu sai sẽ sai theo (cảnh 39).
2. **Sửa B1, B2, B11, B12.** Bốn lỗi này đang nằm trong prompt và bộ kiểm tra của các clip chờ làm lại.
3. **Dựng bước vẽ ảnh dàn cảnh trong app** (hiện là script tạm `crowd_4090.py`), sửa `crowd_spec()` để chỉ lấy chỗ đứng từ cảnh cùng góc với ảnh, và gắn việc duyệt ảnh với nội dung mô tả (B3, B4).
4. **Chạy `flow_check` trên chính ảnh dàn cảnh trước khi đưa lên Flow.** Ảnh tĩnh dễ chấm hơn clip, và lúc này sai thì chỉ mất vài phút 4090.
5. **Đo `flow_check` trên khoảng 60 clip đã được chấp nhận** để biết tỉ lệ báo giả. Sau đó mới bật quy tắc "clip bị báo thì người phải xem trước khi ghép". Việc này tốn lượt gọi AI nhìn ảnh; tôi không biết giá mỗi lượt.
6. Chữ (a) giữ làm lớp phụ. Bỏ bớt câu chọi nhau quan trọng hơn thêm câu mới.

### Làm gì bây giờ với các clip chờ làm lại

Flow còn 12 credit đến 2027-01-11, trong khi cần khoảng 380. Vì vậy:
- **Chưa làm lại clip nào trên Flow** cho tới khi hai clip thử (mục 4) có kết quả.
- **s066:** không cần làm lại vì lỗi hình. Đổi Người làng 4 sang một người không ria rồi vẽ lại ảnh tĩnh trên 4090 (miễn phí).
- **Trong lúc chờ:** vẽ ảnh dàn cảnh cho tất cả clip còn lại trên 4090 và chấm bằng `flow_check`. Không tốn credit, và khi có credit là chạy được ngay.
- **7 clip không có lời thoại trên hình** (s003, s004, s016, s056, s079, s081, s171; khoảng 41 giây): có thể làm bằng H3 trên 4090 từ ảnh đầu đã qua kiểm tra, mỗi clip một shot, rồi chấm lại clip vì H3 có lúc tự bịa cảnh (s171). Khoảng 4–5 giờ máy.
- **10 clip có thoại** (khoảng 82 giây, chừng 250 credit, tính cả s001 mà chủ đã tạm chấp nhận): tôi nghiêng về chờ credit Flow ngày 01-11 hơn là ép qua H3. Đây là quyết định của chủ: chờ một tháng, hay chấp nhận chất lượng H3 cho cảnh nói.
- **s064 (áo nâu), s060 (mặt già):** là Flow tự trôi. Làm lại bình thường và để bộ kiểm tra bắt; cần thêm phần so quần áo.

---

## 4. Thử clip nào với 50 credit

**Chọn s004 (5 giây, khoảng 15–18 credit) và s020 (7 giây, khoảng 21–25 credit).** Cùng hai clip tác giả định thử, nhưng thử **với ảnh dàn cảnh**, không thử chữ đơn thuần.

Lý do không thử chữ đơn thuần: một lần ra đúng không nói được chữ có đáng tin không; một lần ra sai thì mất credit mà không biết gì thêm về hướng (b). Clip cũ đã là mốc so sánh cho chữ.

- **s004:** một shot, cảnh rộng, 5 người, là ca khó nhất về đám đông (bản cũ: người lạ, 2 bàn, 2 máy, bà Tư ra ngoài quầy). Ảnh dàn cảnh vẽ sẵn bà Tư trong quầy và hai người làng ngoài đường; Cường và bà Sửu là Character.
- **s020:** máy quay sau quầy, lỗi rõ nhất (Cường vào trong quầy). Ảnh dàn cảnh vẽ sẵn quầy ở tiền cảnh, hai người làng và **lưng Cường** phía ngoài quầy; Character là bà Sửu. Trước khi chạy phải sửa câu chọi nhau ở shot 2 (cảnh 21) và câu "the old man in indigo".

**Thế nào là chứng minh được:**
- s004: đúng 5 người, một quầy, một máy điện thoại, bà Tư phía trong quầy, không ai lạ.
- s020: quầy nằm giữa máy quay và khách ở mọi khung; Cường và người làng phía ngoài; tóc Cường xám; không có bàn hay máy thứ hai; shot 2 chỉ một bà Tư.
- Cả hai: chủ xem thấy đúng, và `flow_check` (sau khi sửa B2) không báo lỗi.
- Mỗi clip chạy **một lần**, không quay lại. Hai lần đúng cộng với s072 và s139 là 4/4: đủ để dựng hướng (b), chưa phải bảo đảm. Nếu sai, xem lỗi nằm ở ảnh (sửa được miễn phí) hay Flow bỏ ảnh (khi đó hướng (b) yếu hơn tôi nghĩ).

**Rủi ro của lần thử:** tài khoản trên Mac chưa có Character và Scene nào. Phải tải lên trước, và tôi không biết việc tạo Character có tốn credit không. Nên hỏi giá trước khi bấm.

---

## 5. Những điều tác giả bỏ sót

1. **Dữ liệu dàn cảnh sai** là một nguồn lỗi riêng (1.1). Chưa có bước soát.
2. **s141 hỏng vì ảnh đám đông vẽ sai và được duyệt**, không phải vì tả lặp (1.2).
3. **Danh từ chung trong prompt** sinh ra người lạ (1.3).
4. **s066 là Người làng 4, không phải Cường** (1.4). Người đóng thế có ria giống nhân vật chính.
5. **Luật `look_alike` đẩy 13/18 clip lỗi về "chỉ tả bằng chữ"**: nó cấm vẽ sẵn gần hết dân làng.
6. **Phần sửa bằng chữ không chạm tới s040, s060, s158** và các shot một người (B7).
7. **Prompt đang dùng của s004, s011, s016, s020 là bản viết tay**, khác bản code sinh ra. Bản viết tay dùng mốc thật ("on the road side", "inside the stall"), dễ hiểu hơn "camera's side" của code. Nếu chạy lại `plan()`, bản viết tay bị ghi đè. Nên đưa cách nói theo mốc thật vào `sides_words`.
8. **Lỗi hay rơi vào shot sau một lần cắt trong clip** (s011 shot 2, s058 shot 2, s141 shot 3, s079 shot 2). Clip một shot giữ ảnh mẫu tốt hơn. Đổi lại, clip ngắn dưới 4 giây vẫn bị tính 4 giây.
9. **Ảnh "looking_*" vẽ từ một chỗ đặt máy khác với máy quay dàn cảnh** (B9), nên câu "phía máy quay" có thể ngược với ảnh.
10. **Bộ kiểm tra chưa có bài test nào với AI thật**; bài test hiện tại chỉ thử `judge()` với dữ liệu giả.
11. Bản tường trình ghi 29 bài test; tôi đếm và chạy được 28, đều qua.

## Những gì tôi không kiểm được
- Không chạy Flow, nên mọi nhận định về việc Flow sẽ phản ứng thế nào với prompt mới là suy luận từ clip cũ.
- Không chạy `flow_check` với AI thật; phần đánh giá dựa trên 6 file kết quả có sẵn và chạy `judge()` với dữ liệu giả.
- Không xem hết 18 clip dạng video, chỉ xem khung hình bằng chứng và khung đầu của 4 clip H3.
