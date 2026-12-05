# vf-gpu: the image of the rented GPU (RunPod / Vast.ai). Built by .github/workflows/gpubox-image.yml from the
# repository root:  docker build -f gpubox/Dockerfile -t vf-gpu .
#
# No model is in the image: boot.sh pulls what the batch needs from R2 at every boot.
# ComfyUI and each engine get their own Python environment, installed the way the app's installer does it
# (app/setup/system.py): torch from the CUDA 12.8 index first, then the rest.
FROM ubuntu:24.04

ARG COMFY_REF=master
# MMAudio at the commit its worker was written against (system.MMAUDIO_ZIP)
ARG MMAUDIO_REF=974010a026c731054592d8f777218bd9d85a6c24
ARG TORCH_INDEX=https://download.pytorch.org/whl/cu128
ARG PYTHON=3.12

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8 \
    UV_PYTHON_INSTALL_DIR=/opt/python UV_LINK_MODE=hardlink UV_COMPILE_BYTECODE=0 \
    HF_HUB_DISABLE_TELEMETRY=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl git ffmpeg libgl1 libglib2.0-0 tini \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL -o /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \
    && chmod +x /usr/local/bin/cloudflared

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Every environment in ONE layer, from one uv cache on the same disk, the cache removed at the end: the same torch
# wheel installed in four environments is hardlinked, and a layer keeps hardlinks, so it is stored once.
RUN set -eux; \
    export UV_CACHE_DIR=/opt/uvcache; \
    curl -fsSL "https://github.com/comfyanonymous/ComfyUI/archive/${COMFY_REF}.tar.gz" | tar xz -C /opt; \
    mv /opt/ComfyUI-* /opt/ComfyUI; \
    \
    uv venv --python "$PYTHON" /opt/venvs/comfy; \
    uv pip install --python /opt/venvs/comfy/bin/python torch torchvision torchaudio --index-url "$TORCH_INDEX"; \
    uv pip install --python /opt/venvs/comfy/bin/python -r /opt/ComfyUI/requirements.txt; \
    \
    uv venv --python "$PYTHON" /opt/venvs/voxcpm; \
    uv pip install --python /opt/venvs/voxcpm/bin/python torch torchaudio --index-url "$TORCH_INDEX"; \
    uv pip install --python /opt/venvs/voxcpm/bin/python "voxcpm>=2,<3" soundfile numpy huggingface_hub; \
    \
    uv venv --python "$PYTHON" /opt/venvs/mmaudio; \
    uv pip install --python /opt/venvs/mmaudio/bin/python torch torchvision torchaudio --index-url "$TORCH_INDEX"; \
    uv pip install --python /opt/venvs/mmaudio/bin/python "mmaudio @ https://github.com/hkchengrex/MMAudio/archive/${MMAUDIO_REF}.zip"; \
    \
    uv venv --python "$PYTHON" /opt/venvs/whisper; \
    uv pip install --python /opt/venvs/whisper/bin/python faster-whisper "nvidia-cublas-cu12" "nvidia-cudnn-cu12>=9,<10" numpy; \
    \
    uv venv --python "$PYTHON" /opt/venvs/server; \
    uv pip install --python /opt/venvs/server/bin/python "fastapi>=0.115" "uvicorn>=0.30" "httpx>=0.27" "boto3>=1.34" "pyyaml>=6" "huggingface_hub>=0.24"; \
    \
    rm -rf /opt/uvcache /root/.cache; \
    mkdir -p /opt/engines/voxcpm /opt/engines/mmaudio /opt/engines/whisper /workspace

# the same worker scripts the app runs at home
COPY video_factory/engine_workers/voxcpm_worker.py video_factory/engine_workers/mmaudio_worker.py video_factory/engine_workers/vietsub_worker.py /opt/vf-gpu/engine_workers/
COPY gpubox/vf_gpu /opt/vf-gpu/vf_gpu
COPY gpubox/models.yaml gpubox/boot.sh gpubox/seed_r2.py /opt/vf-gpu/
RUN chmod +x /opt/vf-gpu/boot.sh

WORKDIR /opt/vf-gpu
EXPOSE 8000
ENTRYPOINT ["/usr/bin/tini", "--", "/opt/vf-gpu/boot.sh"]
