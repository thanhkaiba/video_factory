# gpubox: máy chủ tạo ảnh/clip/nhạc/giọng trên GPU thuê

`gpubox` là ảnh Docker để chạy trên một GPU thuê theo giờ (RunPod, hoặc Vast làm dự phòng). App Video Factory trên
máy nhà (GTX 1660S) thuê một máy, giao toàn bộ phần việc GPU của cả lô video cho nó, rồi trả máy. Không có Firebase
ở bất cứ chỗ nào trên đường đi này.

Trên máy thuê:

| Phần | Việc | Model |
|---|---|---|
| ComfyUI (chỉ nghe ở 127.0.0.1:8188) | ảnh | FLUX Klein **bf16** (`flux3-image-klein-bf16` + `qwen3vl_4b_bf16`, workflow `flux3_klein.json`) |
| | clip | Wan 2.2 i2v 14B fp8_scaled + LoRA lightx2v 4 bước |
| | nhạc | ACE-Step 1.5 XL bf16 (sft) |
| vf-gpu `/tts` | giọng đọc | VoxCPM2 |
| vf-gpu `/align` | nhận dạng giọng nói (phụ đề, căn thời gian) | faster-whisper large-v3 |
| vf-gpu `/sfx` | tiếng động | MMAudio large 44k v2 |

**vf-gpu** (FastAPI, cổng 8000) là cửa duy nhất vào máy. Mọi request phải có `Authorization: Bearer <VF_GPU_TOKEN>`;
app tạo một token ngẫu nhiên mới cho mỗi lần thuê.

## Các đường dẫn của vf-gpu

| Đường dẫn | Ý nghĩa |
|---|---|
| `GET /health` | ready, các tính năng, ComfyUI, giai đoạn khởi động, tiến độ kéo model, GPU, số việc, thời gian còn lại trước khi tự xoá |
| `/comfy/<path>` | chuyển tiếp tới ComfyUI (chỉ các đường `prompt`, `history`, `view`, `upload/image`, `object_info`, `queue`, `free`, `interrupt`, ...) |
| `HEAD/PUT/GET /blobs/<sha256>` | file đầu vào (giọng mẫu, ảnh, clip, âm thanh), đặt tên theo sha256: gửi một lần, dùng nhiều lần |
| `POST /jobs/<kind>` (hoặc `/tts`, `/sfx`, `/align`) | tạo việc, trả về `{"id": ...}` ngay |
| `GET /jobs/<id>` | trạng thái: `queued`, `running` (kèm `done`/`total`), `done`, `error` |
| `GET /jobs/<id>/files/<name>` | tải file kết quả (lấy được từng file ngay khi nó xong) |
| `DELETE /jobs/<id>` | xoá việc và file của nó |

Mọi việc đều bất đồng bộ, vì proxy của RunPod cắt request sau khoảng 100 s. Việc GPU chạy lần lượt từng việc một, và
trước mỗi việc vf-gpu gọi `/free` của ComfyUI để trả VRAM.

**Tự xoá máy**: máy tự xoá chính nó qua API của RunPod/Vast (khoá API theo pod: `RUNPOD_API_KEY` trên RunPod,
`CONTAINER_API_KEY` trên Vast, hoặc `VF_DESTROY_KEY` nếu bạn đặt) khi **hết việc** (không việc nào đang chạy hay đang
chờ, của vf-gpu lẫn ComfyUI, mọi kết quả đã lên R2) **và** không có request hợp lệ nào trong `VF_IDLE_MINUTES` phút
(mặc định 20). Dù thế nào, sau `VF_MAX_HOURS` giờ (mặc định 8) máy cũng tự xoá. Nếu xoá chưa được, nó thử lại mỗi phút.
Vì vậy máy của chủ (1660S) mất điện giữa lượt thì máy thuê vẫn làm nốt việc đã nhận rồi mới đi. Bình thường app tự trả
máy sau mỗi lô.

**Sao lưu lên R2** (`vf_gpu/backup.py`): mỗi kết quả được chép lên bucket `vf-work` (R2 tự xoá sau 7 ngày) ngay khi
xong, theo mã mà app tính từ chính yêu cầu, nên app hỏi lại cùng yêu cầu thì tìm được:

- `r/job/<key>/<file>` và `result.json` (ghi sau cùng): việc của vf-gpu (giọng, tiếng động, Whisper) có trường `key`
- `r/comfy/<sha256 của prompt>/<node>_<file>` và `outputs.json`: mỗi prompt ComfyUI chạy xong (quét lịch sử mỗi 5 s)

`GET /keys/job/<key>` và `GET /keys/comfy/<key>` cho app biết máy đang có việc đó chưa (app khởi động lại thì chờ việc
đang chạy, không gửi lần hai).

## Khởi động (`boot.sh`)

1. Chạy vf-gpu trước, để `/health` trả lời ngay từ đầu.
2. Trên Vast (không có TLS): chạy cloudflared quick tunnel, in ra `VF_GPU_URL=https://....trycloudflare.com`; app đọc
   dòng này từ log. Trên RunPod thì dùng proxy `https://<pod>-8000.proxy.runpod.net`, không cần tunnel.
3. Kéo model từ R2 (bucket `vf-models`, token **chỉ đọc**) song song (`VF_PULL_PARALLEL`, mặc định 6), so kích thước
   với R2, ghi `.part` rồi mới đổi tên. Chỉ kéo những gì tính năng trong `VF_FEATURES` cần (xem `models.yaml`).
   VoxCPM2/MMAudio/Whisper lấy từ R2 nếu có, không thì tải từ HuggingFace.
4. Chạy ComfyUI (tự khởi động lại nếu nó tắt), chờ nó trả lời, rồi báo `ready`.

`models.yaml` liệt kê từng file và tính năng cần nó (`images`, `clips`, `music`, `music_turbo`, `tts`, `sfx`, `align`).
Muốn đổi model thì sửa file này, không cần sửa code.

## Biến môi trường

App tự điền khi thuê; chỉ cần biết khi chạy tay.

| Biến | Bắt buộc | Ý nghĩa |
|---|---|---|
| `VF_GPU_TOKEN` | có | token Bearer, tối thiểu 24 ký tự |
| `R2_ENDPOINT`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | có | R2, token chỉ đọc |
| `R2_BUCKET` | | mặc định `vf-models` |
| `VF_FEATURES` | | ví dụ `images,clips,music,tts,sfx,align` (mặc định là tất cả) |
| `VF_IDLE_MINUTES` | | mặc định 20 (tính từ lúc hết việc) |
| `VF_MAX_HOURS` | | mặc định 8: máy tự xoá sau chừng ấy giờ dù thế nào |
| `VF_WORK_ENDPOINT`, `VF_WORK_BUCKET`, `VF_WORK_KEY_ID`, `VF_WORK_SECRET`, `VF_WORK_SESSION` | | R2 cho sao lưu kết quả (khoá tạm của lượt thuê, chỉ prefix `r/`); trống thì không sao lưu |
| `VF_PROVIDER` | | `runpod` / `vast` (tự đoán từ `RUNPOD_POD_ID` / `CONTAINER_ID`) |
| `VF_DESTROY_KEY` | | khoá để tự xoá, nếu không muốn dùng khoá theo pod |
| `VF_TUNNEL` | | `auto` (mặc định: tunnel trên Vast, không tunnel trên RunPod), `cloudflared`, `off` |
| `VF_COMFY_ARGS` | | tham số thêm cho ComfyUI |
| `VF_PULL_PARALLEL` | | số file kéo cùng lúc |

Không có khoá nào nằm trong ảnh Docker hoặc trong repo. Khoá RunPod/Vast của bạn **không bao giờ** được gửi lên máy thuê.

## Build ảnh

Workflow `.github/workflows/gpubox-image.yml` chạy test rồi build và đẩy lên GHCR:

- khi có push sửa `gpubox/**`: tag `ghcr.io/<owner>/vf-gpu:sha-xxxxxxx` (thêm tag `latest` nếu là nhánh mặc định);
- khi bấm chạy tay (Actions → gpubox image → Run workflow): tag `latest`, thêm tag bạn nhập nếu có.

Ảnh không chứa model nào (model kéo từ R2 lúc khởi động). Build tay, đứng ở thư mục gốc repo:

```bash
docker build -f gpubox/Dockerfile -t vf-gpu .
```

Lần đầu: vào GitHub → Packages → `vf-gpu` → Package settings, chuyển sang **Public** để RunPod/Vast kéo được. Nếu
muốn để Private, tạo "Container Registry Auth" trên RunPod rồi điền id của nó vào ô "RunPod: mã registry auth" ở trang Cài đặt (phần nâng cao).

## Chép model engine lên R2 (`seed_r2.py`, làm một lần)

Sau lần thuê đầu tiên (khi VoxCPM2/MMAudio/Whisper đã tải từ HuggingFace về máy thuê), chép chúng lên R2 để các lần sau
kéo nhanh hơn. Mở terminal web của pod và chạy, với một token R2 **có quyền ghi** chỉ dùng cho lệnh này:

```bash
R2_WRITE_ACCESS_KEY_ID=... R2_WRITE_SECRET_ACCESS_KEY=... /opt/venvs/server/bin/python /opt/vf-gpu/seed_r2.py --fetch
```

Thêm `--dry-run` để xem trước những gì sẽ gửi, hoặc `--engines voxcpm` để chỉ chép một engine. File nào đã có trên R2
với cùng kích thước thì bỏ qua.

## Chạy thử trên máy không có GPU

```bash
cd gpubox && pip install -r requirements.txt
```

```bash
cd gpubox && VF_GPU_TOKEN=thu-nghiem-token-dai-hon-24-ky-tu python -m vf_gpu --fake --port 8000
```

`--fake` thay các engine bằng engine giả (trả về tiếng bíp), đủ để thử app ở chế độ thuê mà không tốn tiền.

## Test

Test của vf-gpu (engine giả, R2 giả bằng moto, ComfyUI giả, API RunPod/Vast giả):

```bash
cd gpubox && pip install -r requirements-test.txt && pytest
```

Test phía app (rent.py với API nhà cung cấp giả, client với vf-gpu thật chạy engine giả, và một test chứng minh chế độ
thuê không chạm Firebase):

```bash
cd video_factory && pip install -r ../gpubox/requirements.txt && python -m pytest tests/test_gpu_rent.py
```

## Phía app

- Trang Cài đặt → nhóm **GPU thuê**: nhà cung cấp, API key, loại GPU, giá tối đa/giờ, ảnh Docker, thông tin R2 chỉ đọc.
- `app/rent.py`: thuê, chờ sẵn sàng, trả máy, liệt kê, dọn máy sót (chỉ máy có tên bắt đầu bằng `vf-gpu-`). RunPod
  trước, Vast sau, cùng một giao diện.
- `app/gpu_remote.py`: VoxCPM2/MMAudio/Whisper gọi vf-gpu và ghi kết quả vào đúng chỗ engine trên máy sẽ ghi.
- ComfyUI dùng `<địa chỉ máy thuê>/comfy` với header Bearer.
- Một lô video: viết kịch bản trước (không cần GPU), rồi thuê một lần, chạy hết việc GPU, rồi trả máy. Máy cũng được
  trả khi app tắt, khi tắt "GPU thuê", và máy còn sót được dọn khi app mở lại.
- Không chạy được khi Portal/đám mây đang bật (hai chế độ không trộn với nhau).
