# vf-gpu: the image of the rented GPU (RunPod / Vast.ai). Built by .github/workflows/gpubox-image.yml from the
# repository root:  docker build -f gpubox/Dockerfile -t vf-gpu .
#
# No model is in the image: boot.sh pulls what the batch needs from R2 at every boot.
# ComfyUI and each engine get their own Python environment; PyTorch (CUDA 12.8 index) is installed once, in ComfyUI's,
# and VoxCPM and MMAudio use that same copy.
#
# No layer is much over 1.5 GB: GHCR's download links live about nine minutes, and a rented machine that cannot fetch
# a layer in that time starts it again forever (the old single 6.9 GB layer never came down on two Vast machines).
FROM ubuntu:24.04

# ComfyUI at the release the 4090 runs (0.46.0), not master: Wan clips made on a newer master had strangers walking
# through them, the 4090's with the same models and workflow never did
ARG COMFY_REF=v0.46.0
# MMAudio at the commit its worker was written against (system.MMAUDIO_ZIP)
ARG MMAUDIO_REF=974010a026c731054592d8f777218bd9d85a6c24
ARG TORCH_INDEX=https://download.pytorch.org/whl/cu128
ARG PYTHON=3.12

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 PYTHONUTF8=1 PYTHONIOENCODING=utf-8 \
    UV_PYTHON_INSTALL_DIR=/opt/python UV_LINK_MODE=copy UV_COMPILE_BYTECODE=0 UV_NO_CACHE=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    PY_SITE=lib/python3.12/site-packages \
    PIP_IDX="--index-url https://download.pytorch.org/whl/cu128 --extra-index-url https://pypi.org/simple --index-strategy unsafe-best-match"

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl git ffmpeg libgl1 libglib2.0-0 tini \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL -o /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \
    && chmod +x /usr/local/bin/cloudflared

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
COPY gpubox/torch_reqs.py /opt/build/torch_reqs.py

# --- ComfyUI's environment and the one PyTorch, in four layers ------------------------------------------------------
# 1. torch, torchvision, torchaudio themselves (no requirements)
RUN set -eux; \
    curl -fsSL "https://github.com/comfyanonymous/ComfyUI/archive/${COMFY_REF}.tar.gz" | tar xz -C /opt; \
    mv /opt/ComfyUI-* /opt/ComfyUI; \
    uv venv --python "$PYTHON" /opt/venvs/comfy; \
    uv pip install --python /opt/venvs/comfy/bin/python --no-deps torch torchvision torchaudio --index-url "$TORCH_INDEX"
# 2. the biggest NVIDIA libraries PyTorch needs (cuDNN, cuSPARSELt, NCCL)
RUN set -eux; \
    /opt/venvs/comfy/bin/python -B /opt/build/torch_reqs.py first > /opt/build/part1.txt; cat /opt/build/part1.txt; \
    uv pip install --python /opt/venvs/comfy/bin/python -r /opt/build/part1.txt $PIP_IDX
# 3. the rest of what PyTorch needs (cuBLAS and the other NVIDIA libraries, triton, ...)
RUN set -eux; \
    /opt/venvs/comfy/bin/python -B /opt/build/torch_reqs.py rest > /opt/build/part2.txt; cat /opt/build/part2.txt; \
    uv pip install --python /opt/venvs/comfy/bin/python -r /opt/build/part2.txt $PIP_IDX
# 4. ComfyUI's own requirements (PyTorch is there already and stays as it is)
RUN set -eux; \
    uv pip install --python /opt/venvs/comfy/bin/python -r /opt/ComfyUI/requirements.txt $PIP_IDX; \
    /opt/venvs/comfy/bin/python -B -c "import torch, torchvision, torchaudio; print('comfy env: torch', torch.__version__)"

# --- VoxCPM and MMAudio on top of that PyTorch ------------------------------------------------------------------------
# Each environment gets a .pth file that adds ComfyUI's site-packages after its own (its own packages win), and installs
# what the engine needs resolved against the exact PyTorch above, minus PyTorch and its NVIDIA libraries.
RUN set -eux; \
    /opt/venvs/comfy/bin/python -B -c "import importlib.metadata as m; [print(f'{d}=={m.version(d)}') for d in ('torch', 'torchvision', 'torchaudio')]" > /opt/build/torch-pins.txt; \
    cat /opt/build/torch-pins.txt; \
    echo 'voxcpm>=2,<3' > /opt/build/voxcpm.in; \
    printf 'soundfile\nnumpy\nhuggingface_hub\n' >> /opt/build/voxcpm.in; \
    echo "mmaudio @ https://github.com/hkchengrex/MMAudio/archive/${MMAUDIO_REF}.zip" > /opt/build/mmaudio.in; \
    for env in voxcpm mmaudio; do \
      uv venv --python "$PYTHON" /opt/venvs/$env; \
      echo "/opt/venvs/comfy/$PY_SITE" > /opt/venvs/$env/$PY_SITE/zz_shared_torch.pth; \
      uv pip compile /opt/build/$env.in /opt/build/torch-pins.txt --python /opt/venvs/$env/bin/python $PIP_IDX \
        --no-header --no-annotate -o /opt/build/$env.lock; \
      grep -viE '^(torch|torchvision|torchaudio|triton|nvidia-[a-z0-9-]+)==' /opt/build/$env.lock | grep -vE '^[[:space:]]*(#|$)' > /opt/build/$env.rest; \
      cat /opt/build/$env.rest; \
      uv pip install --python /opt/venvs/$env/bin/python --no-deps -r /opt/build/$env.rest $PIP_IDX; \
    done; \
    /opt/venvs/voxcpm/bin/python -B -c "import torch, torchaudio, soundfile, voxcpm; print('voxcpm env: torch', torch.__version__, torch.__file__)"; \
    /opt/venvs/mmaudio/bin/python -B -c "import torch, torchvision, torchaudio, mmaudio; print('mmaudio env: torch', torch.__version__, torch.__file__)"

# --- faster-whisper (its own cuBLAS and cuDNN, found through LD_LIBRARY_PATH by engines.cuda_libs) --------------------
RUN set -eux; \
    uv venv --python "$PYTHON" /opt/venvs/whisper; \
    uv pip install --python /opt/venvs/whisper/bin/python faster-whisper "nvidia-cublas-cu12" "nvidia-cudnn-cu12>=9,<10" numpy

# --- vf-gpu itself --------------------------------------------------------------------------------------------------
RUN set -eux; \
    uv venv --python "$PYTHON" /opt/venvs/server; \
    uv pip install --python /opt/venvs/server/bin/python "fastapi>=0.115" "uvicorn>=0.30" "httpx>=0.27" "boto3>=1.34" "pyyaml>=6" "huggingface_hub>=0.24"; \
    rm -rf /root/.cache; \
    mkdir -p /opt/engines/voxcpm /opt/engines/mmaudio /opt/engines/whisper /workspace

# the same worker scripts the app runs at home
COPY video_factory/engine_workers/voxcpm_worker.py video_factory/engine_workers/mmaudio_worker.py video_factory/engine_workers/vietsub_worker.py /opt/vf-gpu/engine_workers/
COPY gpubox/vf_gpu /opt/vf-gpu/vf_gpu
COPY gpubox/models.yaml gpubox/boot.sh gpubox/seed_r2.py /opt/vf-gpu/
RUN chmod +x /opt/vf-gpu/boot.sh

WORKDIR /opt/vf-gpu
EXPOSE 8000
ENTRYPOINT ["/usr/bin/tini", "--", "/opt/vf-gpu/boot.sh"]
