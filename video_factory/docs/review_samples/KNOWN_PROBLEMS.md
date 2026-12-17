# Lỗi đã gặp khi dựng phim AI (kênh Rơm Vàng), để người review biết cần soi chỗ nào

Luồng: kịch bản (app/pipeline/script.py) → đạo diễn dàn cảnh: địa điểm, góc máy, ai đứng đâu (app/sets.py)
→ ảnh nhân vật (app/cast.py) và ảnh địa điểm (sets.draw_places, vẽ trên Google Flow qua app/flowdraw.py)
→ prompt cho từng clip Flow (app/flow_pack.py), kiểm tra trước khi gửi (app/prompt_check.py,
app/staging_check.py, app/preflight.py) → clip trên Flow (flowtools/flow_web/gen.py) → kiểm tra clip
(app/flow_check.py) → chủ kênh duyệt (app/scenereview.py) → dựng phim (app/timeline.py).

Giới hạn: Google Flow, model Gemini Omni 1.2 Flash; tối đa 10 giây/clip; tối đa 2 nhân vật có ảnh tham
chiếu mỗi clip (người thứ 3 trở đi chỉ được tả bằng chữ); thoại tiếng Việt do Flow đọc; ~50 credit/tháng,
3 credit/giây → không thể gen lại nhiều lần.

## Lỗi hình đã gặp (Tập 4, Tập 5, thử Tập 6)
- Người lạ xuất hiện trong khung (Flow vẽ thêm người không có trong cảnh), nhất là nơi rộng/đông.
- Hai người đổi bên trái/phải giữa các cảnh liền nhau (vượt trục 180 độ).
- Cùng một địa điểm nhưng mỗi góc máy trông như một nơi khác (nhà, cây, giếng đổi chỗ/đổi dáng).
- Đồ vật trên mặt đất biến mất hoặc nhân đôi (hai cái điện thoại, hai cái quầy).
- Sai người nói: lời dẫn chuyện bị gán cho người đang cầm điện thoại; người đứng im lại mấp máy môi.
- Cảnh đông người: mặt người phụ lệch, áo/tóc nhảy từ người này sang người kia.
- Ảnh địa điểm vẽ ra màu/nét khác phong cách kênh (xám, màu nước) so với ảnh đã duyệt.
- Kiểm tra tự động bắt vẽ lại vì lý do sai (bắt trời xám vì truyện mùa đông, ngược quy tắc kênh "ngày sáng, ấm").
- Quy tắc tự học (learn.py) đè lên lời truyện (cấm đồng hồ treo tường làm mất đồng hồ của chính câu chuyện).
- Lời dẫn kể lại cử chỉ mà hình đã cho thấy; tập sau lặp lại mô-típ tập trước.
- Prompt rất dài (700-1100 từ/clip) → model bỏ sót ý.
