# Tập 5 (Rơm Vàng, project 47): review vòng 4, commit 83c7115

## Kết luận: ĐẠT (PASS)

Hai điểm chặn của vòng 3 đã sửa đúng, không thấy lỗi mới. Người review chỉ đọc và chạy thử trên bản sao; không sửa repo, storyboard hay `flow_tap5` ngoài file này.

## Đã kiểm gì

| Việc | Kết quả |
|---|---|
| `test_flow_guard.py` + `test_flow_pack.py` | 69 bài, đều qua |
| `python -m app.staging_check 47` trên storyboard đang dùng | 50 cảnh, 0 lỗi "not present" |
| Dựng lại prompt bằng code đã commit, trên bản sao | 81 clip, 569 giây tính tiền, 15 prompt bị giữ (như vòng 3) |
| Ảnh đám đông | `approved.json` giống hệt bản đang dùng; vẫn giữ s009, s141; 4 clip dùng ảnh đám đông |

## Chặn 1 (tên phía quầy): đã sửa
`flow_pack.py`, hàm `side_thing`.

- "flooded rice paddy side": 0 lần.
- "bamboo shelf of clay jars side": 37 lần. "packed-earth road side": 87 lần.
- Tôi so từng prompt của bản dựng mới với bản vòng 3: ngoài tên phía đó, không prompt nào đổi chữ nào.
- Tập 5 chỉ có một vật chia (quầy ở quán bà Tư), nên chỉ kiểm được trên một nơi.

## Chặn 2 (nhân vật chính vắng mặt): đã sửa
`flow_pack.py`, hàm `away_shot`; `staging_check.py:47`.

- Kịch bản vòng 3 (xoá Cường khỏi cảnh 64 trên bản sao) giờ báo: "the shot is on Cường (áo trắng), who is not present".
- Tôi so luật cũ và luật mới trên cả 171 cảnh. Luật cũ coi 24 cảnh là "ở nơi khác"; luật mới chỉ còn 2: cảnh 48 (điện thoại, không ai được dàn) và cảnh 86 (Thịnh ở mỏ). 22 cảnh còn lại đều là cảnh quay đồ vật (điện thoại, chén hương, đèn dầu, áo sơ mi), không phải người, nên prompt không đổi và không sinh báo giả.

## Ghi chú, không chặn
- Nếu sau này có cảnh "ở nơi khác" mà vẫn có người khác được dàn tại chỗ, và `image_prompt` không viết "exactly one person … <tên>", cảnh đó sẽ bị báo lỗi dàn cảnh và clip bị giữ. Sai theo hướng an toàn: mất công xem lại, không mất credit. Tập 5 không có cảnh nào như vậy.
- Tôi không chạy lại cả bộ test (727 bài theo tác giả), chỉ hai file liên quan.
- Không chạy Flow: việc tên phía mới có giúp hình đúng hơn hay không thì chưa ai đo.

## Còn lại trước khi tiêu credit (không thuộc vòng này)
Sửa tay chữ ở s004 và s020, vẽ và chấm ảnh dàn cảnh cho hai clip trên 4090, hỏi giá tạo Character trên tài khoản Mac. Dàn cảnh lại một phần Tập 5 vẫn để sau, theo quy trình hẹp ở vòng 3.

## Tóm tắt
ĐẠT. Commit 83c7115 sửa đúng cả hai điểm chặn vòng 3: phía sau quầy giờ gọi theo kệ chum vại (0 lần "paddy"), và luật "nhân vật chính vắng mặt" chạy thật trên dữ liệu Tập 5 (bắt đúng kịch bản cảnh 64, 0 báo giả). 69 bài test qua, prompt dựng lại chỉ đổi đúng tên phía, `approved.json` không đổi. Phần còn lại trước khi tiêu credit là việc của chủ và việc vẽ ảnh, không phải lỗi code.
