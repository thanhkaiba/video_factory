#!/usr/bin/env bash
# Boot of the rented GPU (the image's entrypoint). Nothing here is a worker: no app, no Firebase, no state.
#
#   1. vf-gpu starts at once on :8000 (GET /health says how the boot is going; every request needs the token)
#   2. on Vast.ai (no HTTPS proxy of its own) a cloudflared quick tunnel gives an https address, printed as
#      VF_GPU_URL=https://....trycloudflare.com (the app reads it from the instance's logs)
#   3. the models the batch needs come from R2 in parallel (VF_FEATURES), sizes checked
#   4. ComfyUI starts on 127.0.0.1:8188 only (restarted if it dies)
# The pod deletes itself once it has nothing left to do (no job running or waiting, every result copied to R2) and
# nobody asked anything for VF_IDLE_MINUTES, or after VF_MAX_HOURS whatever happens (vf-gpu's idle watch).
set -uo pipefail

: "${VF_GPU_TOKEN:?VF_GPU_TOKEN is required (the app makes a random one per rental)}"
export VF_DATA_DIR="${VF_DATA_DIR:-/workspace/vf-gpu}"
export VF_FEATURES="${VF_FEATURES:-images,clips,music,tts,sfx}"
STATE="$VF_DATA_DIR/state"
LOGS="$VF_DATA_DIR/logs"
mkdir -p "$STATE" "$LOGS"
rm -f "$STATE/pull.json" "$STATE/url.json"
PY=/opt/venvs/server/bin/python
cd /opt/vf-gpu

stage() { printf '{"stage": "%s", "at": %s}\n' "$1" "$(date +%s)" > "$STATE/boot.json"; echo "[boot] $1"; }

stage starting
"$PY" -m vf_gpu --host 0.0.0.0 --port 8000 > >(tee -a "$LOGS/vf-gpu.log") 2>&1 &
SERVER=$!

# --- an https address where the provider gives none ---------------------------------------------------------------
TUNNEL="${VF_TUNNEL:-auto}"
if [ "$TUNNEL" = "auto" ]; then
  if [ -n "${RUNPOD_POD_ID:-}" ]; then TUNNEL=off; else TUNNEL=cloudflared; fi
fi
if [ "$TUNNEL" = "cloudflared" ]; then
  stage tunnel
  cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8000 > "$LOGS/cloudflared.log" 2>&1 &
  for _ in $(seq 1 90); do
    URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOGS/cloudflared.log" | head -n1 || true)
    if [ -n "$URL" ]; then
      echo "VF_GPU_URL=$URL"
      printf '{"url": "%s"}\n' "$URL" > "$STATE/url.json"
      break
    fi
    sleep 2
  done
  [ -n "${URL:-}" ] || echo "[boot] cloudflared gave no address (see $LOGS/cloudflared.log)"
elif [ -n "${RUNPOD_POD_ID:-}" ]; then
  echo "VF_GPU_URL=https://${RUNPOD_POD_ID}-8000.proxy.runpod.net"
fi

# --- models -------------------------------------------------------------------------------------------------------
stage pulling
"$PY" -m vf_gpu.pull >> "$LOGS/pull.log" 2>&1 || echo "[boot] model pull had errors (GET /health shows them)"
tail -n 3 "$LOGS/pull.log" || true

# --- ComfyUI, on this machine only --------------------------------------------------------------------------------
case ",$VF_FEATURES,${VF_LATER_FEATURES:-}," in
  *,images,*|*,clips,*|*,music,*|*,lipsync,*|*,h3,*)
    stage comfyui
    (
      cd /opt/ComfyUI
      while true; do
        # shellcheck disable=SC2086
        /opt/venvs/comfy/bin/python main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch ${VF_COMFY_ARGS:-} >> "$LOGS/comfyui.log" 2>&1
        echo "[boot] ComfyUI exited ($?), starting it again in 5 s" | tee -a "$LOGS/comfyui.log"
        sleep 5
      done
    ) &
    for _ in $(seq 1 180); do
      curl -fsS -o /dev/null http://127.0.0.1:8188/system_stats && break
      sleep 2
    done
    ;;
esac
stage ready

wait "$SERVER"
echo "[boot] vf-gpu exited ($?)"
exit 1
