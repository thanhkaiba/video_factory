# Tập 5 (Rơm Vàng, project 47): review vòng 3, commit 1903526

Người review chỉ đọc và chạy thử trên bản sao: không chạy Flow, không gọi 4090, không tốn credit, không sửa repo, storyboard hay `flow_tap5` ngoài file này.

Đã làm:
- đọc `git show 1903526`;
- chạy `test_flow_guard.py` và `test_flow_pack.py`: 67 bài, đều qua;
- chạy `python -m app.staging_check 47` trên storyboard đang dùng: 50 cảnh;
- dựng lại prompt bằng code đã commit trên bản sao của `scratchpad/pack3` (ra đúng như `pack3`: 81 clip, 15 prompt bị giữ, 2 ảnh đám đông chờ vẽ lại);
- chạy `sets.reframe(bản sao, fix=True)` rồi `staging_check` trên kết quả.

## Kết luận: CHƯA ĐẠT, còn 2 điểm chặn

Bảy trong chín điểm vòng 2 đã sửa đúng. Hai điểm dưới đây là lỗi thật, mỗi cái sửa trong vài dòng.

### Chặn 1. Câu gọi phía quầy đưa "flooded rice paddy" (ruộng ngập nước) vào 31 prompt
`flow_pack.py:355-369` (`side_thing`), điều kiện ở dòng 361.

- Phía sau quầy lẽ ra được gọi theo cái kệ chum vại. Nhưng kệ có `z = 0.6`, bị điều kiện `z > 0.5` loại. Vật kế tiếp phía đó là "flooded rice paddy" ở mép sơ đồ.
- Trường hợp hỏng: s020 (clip định thử). Prompt viết: "Ba Tu stands behind it, on the flooded rice paddy side". Cũng trong prompt đó có câu cấm: "flat dry rice fields of harvested stubble ... no river, pond, canal or water anywhere".
- Đếm trên bản dựng lại: 37 lần trong 31 prompt, gồm s004, s020, s034, s141.
- Chủ đã loại các ảnh nơi chốn có ruộng ngập nước hôm 12-11. Câu này mời Flow vẽ lại đúng thứ đó.
- Lời nhắc của bộ kiểm tra clip cũng dùng tên này (`flow_check.py:105-107`): "'behind' = behind it (the flooded rice paddy side)". Ruộng không nằm trong phần lớn khung hình, nên mốc này không giúp AI chấm.
- Cách sửa gợi ý: cho phép vật đặt trên giá (bỏ điều kiện `z`, hoặc nâng ngưỡng), ưu tiên vật gần quầy, và không bao giờ gọi phía bằng vật có chữ nước, ngập, ao, sông.

### Chặn 2. Luật "nhân vật chính của shot không có mặt" không bao giờ chạy trên dữ liệu thật
`staging_check.py:47`.

- Luật bị bỏ qua khi cảnh có `image_prompt`. Cả 166 cảnh đã dàn của Tập 5 đều có `image_prompt`.
- Trường hợp hỏng: tôi xoá "Cường (áo trắng)" khỏi cảnh 64 trên bản sao (đúng tình huống N1 của vòng 2). `staging_check` không báo gì về việc này. Bỏ `image_prompt` đi thì nó báo đúng: "the shot is on Cường (áo trắng), who is not present".
- Lỗi N1 đã được sửa tận gốc, nên hôm nay không có cảnh nào dính. Nhưng lưới đỡ được nói là đã thêm thì thực tế không có.
- Cách sửa gợi ý: chỉ bỏ qua khi cảnh đúng là "ở nơi khác" theo cách `flow_pack` nhận biết, không phải cứ có `image_prompt` là bỏ.

---

## Từng điểm vòng 2

| Điểm | Kết quả | Bằng chứng |
|---|---|---|
| N1 mất tên có trang phục | **Đạt** | Dàn cảnh lại bản sao: không cảnh nào mất tên có trang phục, không cảnh nào còn hai Cường. Cảnh 64 giữ "Cường (áo trắng)" ở (5.4, 7.9). `_autofix` chỉ còn 1 ghi chú (trước là 16) |
| N2 câu máy quay chọi với shot | **Đạt** | s034 không còn câu "between the camera and Ba Tu" |
| N3 rút duyệt ảnh đám đông | **Đạt** | `approved.json` trên bản sao giống hệt bản đang dùng. Bản mô tả đã duyệt không bị ghi đè; mô tả mới nằm ở `s009.pending.json`, `s141.pending.json` |
| N4 bà Sửu vào ảnh s141 | **Đạt** | Mô tả chờ của s141 chỉ còn bà Tư, quay lưng, sát máy quay |
| N5 danh từ chung | **Đạt phần đổi tên; phần gọi phía thành Chặn 1** | "The big man", "The burly man" đổi đúng thành Cuong ở 10 prompt tôi soát. "the thin old man" ở s004 không còn đổi nhầm, giờ bị giữ lại. Không còn danh từ chung nào lọt, chỉ còn cụm đếm ("two people") |
| N6 người đóng thế | **Đạt** | `stand_in_pin` giữ Người làng 4 trong hàng người; s062 dựng lại dùng Người làng 4 |
| N7 báo "thiếu người" sai | **Đạt** | Cảnh chèn bàn tay: không lỗi. Người lạ cộng người thiếu: gộp thành một dòng "không nhận ra cuong" |
| N8 lỗi dàn cảnh không chặn gửi | **Đạt** | `gen_many.py:232-234` đọc `lint.json` |
| N9 khách vào chỗ chủ quán | **Một phần, không chặn** | Thêm được luật "cùng một chỗ" (cảnh 34–38). Luật "nhân vật chính vắng mặt" là Chặn 2 |

### Ảnh đám đông: 4 clip dùng thay vì 10, có đúng không?
Đúng, theo luật mới.
- **s134, s146, s160 về ảnh nơi chốn thường là đúng.** Ở cả ba, người từng được vẽ sẵn chỉ xuất hiện trong shot quay từ góc khác với ảnh nền: bà Tư của s134 chỉ có ở cảnh 135, bà Tư của s146 chỉ có ở cảnh 147, Hạnh của s160 chỉ có ở cảnh 161. Vẽ họ vào ảnh của shot đầu là đúng kiểu lỗi đã làm hỏng s141.
- **s009 và s141 bị giữ là đúng:** chỗ đứng trong mô tả đã đổi thật.
- **s072 và s139 không còn dùng ảnh `s072_bt`, `s139_bt`.** Hai ảnh này làm tay, code không sinh ra tên đó. Đây là hai ảnh duy nhất đã chứng minh ra clip đúng. Hai clip đã được chấp nhận nên không sao; chỉ cần nhớ nếu làm lại thì phải chỉ tay.
- Cái giá: ở các clip đổi góc giữa chừng, người ngoài 2 Character lại chỉ còn chữ. Muốn hết thì mỗi clip một góc máy, như đã nêu ở vòng 1.

### Ghi chú nhỏ, không chặn
- `staging_check` cho qua bà Sửu sau quầy ở cảnh 140 (đạo diễn ghi "before the ... shelf") nhưng vẫn báo cảnh 141, 142, nơi bà đứng yên chỗ cũ. Hai báo giả trên 50.
- `crowd_ok` chỉ so những phần mô tả cũ có. Mô tả cũ không ghi ánh sáng và phía quầy, nên ảnh cũ vẽ ban ngày dùng cho cảnh đêm vẫn qua. Ảnh s141 cũ là ví dụ, nhưng nó đã bị giữ vì lý do khác.
- s056 vẫn bị `prompt_check` giữ vì câu âm thanh nền còn "cold dusk". Giữ là đúng.

---

## Có nên dàn cảnh lại Tập 5 thật không?

**Chưa, và không dàn cả tập.** Số đo trên bản sao với `reframe(fix=True)`:
- Lỗi dàn cảnh giảm từ 50 xuống 12 cảnh. Còn lại: cảnh 34–38 (hai người một chỗ), 39–42 (ông già sau quầy), 96 (Cường sau quầy), 141–142.
- Chỗ đứng đổi ở 39 cảnh (56–96). Máy quay dời ở 14 cảnh (21, 41, 62, 64, 67, 68, 85, 87–90, 96, 135, 138). Bố cục khung hình đổi ở 96 cảnh.
- Khoảng 63 clip đã chấp nhận được làm theo bố cục cũ, và các câu "Must show" cũng viết cho bố cục cũ.
- Ở cảnh 56–63, "Cường (áo trắng)" bị dời từ (5.4, 7.9) sang chỗ máy điện thoại (6.9, 8.6). Code làm đúng điều nó được viết: nước đi thừa của "Cường" trần trong dữ liệu gốc giờ áp vào người mặc áo trắng. Nhưng kịch bản cảnh 56 ghi ông đứng chờ bên trái, còn bà Sửu mới là người cầm máy. Nước đi thừa đó phải xoá tay; code không tự biết.

Hai clip thử (cảnh 4, 20, 21) không có lỗi dàn cảnh, không cần đụng tới.

Khi nào cần làm lại s038, s056, s058, s060, s064 thì dùng quy trình hẹp của vòng 2, sau khi sửa Chặn 2:
1. Sao `storyboard.json` ra thư mục tạm.
2. Trên bản sao, sửa tay `sets.staged_raw`: xoá nước đi của "Cường" trần tới "caller_at_phone" (mục 55, 58), xoá nước đi đưa ông già vào "tu_behind_counter" (mục 38), sửa mục 95.
3. Chạy `_apply_stage` trên bản sao, không bật `fix`.
4. Chỉ chép về `staged`, `layout`, `things`, `horizon` của đúng các cảnh thuộc clip sẽ làm lại.
5. Chạy `staging_check` và đọc lại "Must show" của các cảnh đó.

---

## Trước khi tiêu 50 credit

1. Sửa Chặn 1. Không gửi prompt nào ở quán khi còn chữ "flooded rice paddy side".
2. Sửa tay chữ của hai clip thử; cả hai đang bị `prompt_check` giữ:
   - s004: "the thin old man".
   - s020 shot 1: "the old man in indigo".
   - s020 shot 2 (cảnh 21): "close-up on Cuong" chọi với "Cuong ... seen from behind". Không bộ kiểm tra nào bắt được câu này.
3. Vẽ ảnh dàn cảnh cho s004 và s020 trên 4090. Phần này vẫn chưa làm, và bản dựng hiện không có ảnh đám đông nào cho hai clip.
4. Chấm hai ảnh đó trước khi đưa lên Flow.
5. Hỏi giá tạo Character và tải Scene trên tài khoản Mac.

Sửa Chặn 2 trước khi dàn cảnh lại bất cứ cảnh nào; nó không cản lần thử credit.

## Những gì tôi không kiểm được
- Không chạy Flow: tác động của chữ "flooded rice paddy" lên hình là suy đoán từ việc chủ đã loại ảnh ruộng ngập trước đây.
- Không chạy `flow_check` với AI thật; N7 kiểm bằng `judge()` với dữ liệu giả.
- Phần đổi tên của `name_people` tôi soát 12 prompt, không phải cả 81.

## Tóm tắt

**Chưa đạt: còn 2 điểm chặn.**

1. `flow_pack.py:355-369`: phía sau quầy được gọi là "the flooded rice paddy side" trong 31 prompt (có s004, s020), chọi với câu cấm nước trong cùng prompt. Nguyên do: cái kệ bị loại vì `z = 0.6`.
2. `staging_check.py:47`: luật "nhân vật chính của shot không có mặt" bị bỏ qua khi cảnh có `image_prompt`, mà cả 166 cảnh đều có. Xoá Cường khỏi cảnh 64 trên bản sao: không báo.

Đã đạt: N1, N2, N3, N4, N6, N7, N8, và phần đổi tên của N5. 67 bài test qua. Ảnh đám đông còn 4 clip dùng là đúng theo luật mới; s134, s146, s160 về ảnh thường là đúng.

Dàn cảnh lại Tập 5: chưa, và không dàn cả tập. Trên bản sao lỗi giảm từ 50 xuống 12 cảnh, nhưng máy quay dời ở 14 cảnh, bố cục đổi ở 96 cảnh, và Cường áo trắng bị kéo về chỗ máy điện thoại ở cảnh 56–63. Hai clip thử không cần dàn lại.

Trước khi tiêu credit: sửa Chặn 1, sửa tay ba chỗ chữ ở s004 và s020, vẽ và chấm ảnh dàn cảnh cho hai clip, hỏi giá tạo Character trên tài khoản Mac.
