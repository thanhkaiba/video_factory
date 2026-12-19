# Video Factory — Google Flow Studio Companion (Chrome Extension)

Extension giúp bạn **tự duyệt từng prompt Nhân vật, Ảnh cảnh & Clip Video** ngay bên cạnh tab Google Flow trên Chrome, thay vì để Playwright tự bấm mù.

## Cài đặt trong 30 giây
1. Mở Chrome, vào địa chỉ **`chrome://extensions`**
2. Bật công tắc **Developer mode (Chế độ dành cho nhà phát triển)** ở góc trên bên phải
3. Bấm **Load unpacked (Tải tiện ích đã giải nén)** → chọn thư mục:
   `extensions/vf_flow_companion`

## Luồng làm việc hằng ngày (App ⇄ Extension ⇄ Google Flow)
1. Đặt nguồn vẽ ảnh của kênh là **Google Flow (Thủ công qua Chrome Extension)** (`image_provider = "flow"`). Khi video chạy tới bước ảnh/clip, Xưởng **tự dừng chờ ở cột "Cần bạn xử lý"** (tuyệt đối không tự mở Playwright).
2. Trong Video Factory, bấm **⚡ Vẽ trên Flow (Extension)** (hoặc **⚡ Đẩy sang Flow** ở từng cảnh / từng nhân vật).
3. Chrome mở tab Google Flow → bấm biểu tượng **Video Factory Companion** để bật **Side Panel** (Extension tự dò cổng `8765`/`8000`, tự nhảy đúng Kênh → Video → Cảnh và tự nạp prompt + tối đa 3 ảnh mẫu vào ô nhập của Flow).
4. **Bạn kiểm tra prompt, model, credit rồi tự bấm Tạo trên Google Flow**.
5. Khi Flow tạo xong output, bấm **Duyệt & Lưu từ Flow** → chọn đúng tấm ảnh / clip bạn ưng → Extension tự lấy file từ Flow đẩy thẳng về đúng cảnh/nhân vật trong Video Factory và **tự chuyển sang mục thiếu tiếp theo**.
6. Xong đủ ảnh/clip, bấm **✓ Đủ ảnh — Dựng tiếp** ngay trên Side Panel để Xưởng tiếp tục dựng video hoàn chỉnh.
