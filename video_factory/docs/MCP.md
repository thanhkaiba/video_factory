# Kết nối Agent ngoài qua MCP (Model Context Protocol)

Video Factory hỗ trợ chuẩn **MCP (JSON-RPC 2.0, `2025-03-26` / `2024-11-05`)** không cần cài thêm thư viện ngoài, theo cả 2 giao thức:

1. **Streamable HTTP** — gắn sẵn trong web app tại `http://127.0.0.1:8765/mcp` (xem thông tin & snippet cấu hình tại `GET http://127.0.0.1:8765/api/mcp/info`).
2. **stdio** — chạy trực tiếp qua `python -m app.mcp_server` (hoặc `python -m app --mcp` / `VideoFactory.exe --mcp`).
   - Mặc định, chế độ stdio **tự dò app đang chạy** tại `http://127.0.0.1:8765/mcp` và chuyển tiếp (proxy) vào app live để tránh đọc/ghi nhầm DB của thư mục code.
   - Truyền `--direct --data-dir D:\VideoFactory\data` nếu muốn chạy trực tiếp vào SQLite/files (kể cả khi app chưa cập nhật HTTP `/mcp` hoặc đang tắt).

---

## Cách kết nối nhanh cho các Agent

### 1. Claude Code
- Qua HTTP (khi app đang chạy bản có `/mcp`):
  ```bash
  claude mcp add --transport http video-factory http://127.0.0.1:8765/mcp
  ```
- Qua stdio (chạy ngay vào `D:\VideoFactory\data`, không cần đợi restart app):
  ```bash
  claude mcp add video-factory -- python -m app.mcp_server --direct --data-dir D:\VideoFactory\data
  ```
  *(Đặt `cwd` ở thư mục chứa `app/`, hoặc chỉ định đường dẫn tuyệt đối tới `python` trong `.venv` của thư mục `D:\VideoFactory`.)*

### 2. Cursor / Antigravity / Claude Desktop / Codex (`mcp.json`)

**Cách A — Streamable HTTP (khuyên dùng khi app đang chạy bản có `/mcp`):**
```json
{
  "mcpServers": {
    "video-factory": {
      "url": "http://127.0.0.1:8765/mcp"
    }
  }
}
```

**Cách B — stdio (hoạt động cả khi app chưa restart hoặc chưa mở web):**
```json
{
  "mcpServers": {
    "video-factory": {
      "command": "python",
      "args": ["-m", "app.mcp_server", "--data-dir", "D:\\VideoFactory\\data"],
      "cwd": "E:\\Kaicode\\video_factory\\video_factory"
    }
  }
}
```
*(Nếu đã cập nhật code sang `D:\VideoFactory`, đổi `cwd` thành `D:\\VideoFactory` và `command` thành `D:\\VideoFactory\\.venv\\Scripts\\python.exe`.)*

---

## Danh sách Tools & Resources có sẵn

### Tools (18 tools)
- **Hệ thống & cấu hình:** `get_status`, `list_languages`, `list_providers`, `get_channel_defaults`
- **Kênh & Nhân vật:** `list_channels`, `get_channel`, `create_channel`, `update_channel`, `list_cast`, `save_cast`
- **Video, Kịch bản & Timeline:** `list_videos`, `get_video`, `create_video`, `get_storyboard`, `update_storyboard_scene`, `get_timeline`, `get_logs`, `control_video`

### Resources (5 resources chỉ đọc)
- `vf://overview` · `vf://channels` · `vf://languages` · `vf://providers` · `vf://defaults`

### Nguyên tắc an toàn tích hợp sẵn
- **Không lộ khóa bí mật:** Toàn bộ API key (`anthropic_api_key`, `provider_keys`, `yt_token`, `gpu_vast_key`, R2...) luôn bị lọc bỏ trước khi trả về MCP.
- **Chỉ nhận kết nối cục bộ:** `/mcp` chỉ chấp nhận `127.0.0.1` / `localhost` / `*.ts.net` và chặn cross-origin (`403`).
- **Tạo video mặc định an toàn (`enqueue=false`):** `create_video` dừng ở trạng thái `gate` chờ duyệt để agent không tự đốt credit AI/GPU trừ khi truyền rõ `enqueue=true`.
- **Luôn sao lưu khi sửa kịch bản:** `update_storyboard_scene` luôn chép bản cũ vào `_orig/` trước khi ghi.
- **Chặn thao tác hủy diệt qua MCP:** Xóa kênh, xóa video YouTube, đăng công khai và thuê GPU cố ý không mở qua MCP — thực hiện trực tiếp trên giao diện web.
