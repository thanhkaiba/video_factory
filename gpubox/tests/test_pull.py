"""The boot's model pull against a mocked R2 (moto's S3): only what the batch needs, sizes checked, kept files kept."""
from __future__ import annotations

import json

import boto3
import pytest
from moto import mock_aws

from vf_gpu import pull
from vf_gpu.settings import Settings

MANIFEST = """
bucket: vf-models
comfy_prefix: comfyui/models/
comfy_dir: {comfy}
comfy:
  - {{file: diffusion_models/flux3-image-klein-bf16.safetensors, features: [images]}}
  - {{file: vae/flux2-vae.safetensors, features: [images]}}
  - {{file: diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors, features: [clips]}}
engines:
  voxcpm:
    features: [tts]
    prefix: engines/voxcpm/model/
    dest: {vox}
    check: config.json
    hf: {{repo: openbmb/VoxCPM2}}
"""


@pytest.fixture
def r2(tmp_path, monkeypatch):
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="vf-models")
        s3.put_object(Bucket="vf-models", Key="comfyui/models/diffusion_models/flux3-image-klein-bf16.safetensors", Body=b"F" * 3000)
        s3.put_object(Bucket="vf-models", Key="comfyui/models/vae/flux2-vae.safetensors", Body=b"V" * 100)
        s3.put_object(Bucket="vf-models", Key="comfyui/models/diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", Body=b"W" * 50)
        comfy, vox = tmp_path / "ComfyUI" / "models", tmp_path / "voxcpm"
        mf = tmp_path / "models.yaml"
        mf.write_text(MANIFEST.format(comfy=comfy, vox=vox))
        s = Settings(token="t" * 40, data_dir=tmp_path / "data", models_file=mf)
        yield s, s3, comfy, vox


def test_pulls_only_the_features_asked_for(r2):
    s, s3, comfy, _ = r2
    rep = pull.run(s, {"images"}, s3=s3, log=lambda m: None)
    assert rep["errors"] == []
    assert (comfy / "diffusion_models/flux3-image-klein-bf16.safetensors").read_bytes() == b"F" * 3000
    assert (comfy / "vae/flux2-vae.safetensors").stat().st_size == 100
    assert not (comfy / "diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors").exists()
    assert rep["bytes_total"] == 3100 and rep["bytes_done"] == 3100 and rep["finished"]
    st = json.loads((s.state_dir / "pull.json").read_text(encoding="utf-8"))
    assert st["finished"] and st["files"]["vae/flux2-vae.safetensors"]["done"] is True


def test_a_file_already_there_with_the_right_size_is_kept_a_wrong_one_is_fetched_again(r2):
    s, s3, comfy, _ = r2
    good = comfy / "vae/flux2-vae.safetensors"
    good.parent.mkdir(parents=True)
    good.write_bytes(b"V" * 100)
    bad = comfy / "diffusion_models/flux3-image-klein-bf16.safetensors"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"half")
    rep = pull.run(s, {"images"}, s3=s3, log=lambda m: None)
    assert rep["files"]["vae/flux2-vae.safetensors"]["kept"] is True
    assert rep["bytes_total"] == 3000 and bad.stat().st_size == 3000


def test_missing_file_in_r2_is_an_error_not_a_hang(r2):
    s, s3, comfy, _ = r2
    s3.delete_object(Bucket="vf-models", Key="comfyui/models/vae/flux2-vae.safetensors")
    rep = pull.run(s, {"images"}, s3=s3, log=lambda m: None)
    assert any("flux2-vae" in e for e in rep["errors"])
    assert (comfy / "diffusion_models/flux3-image-klein-bf16.safetensors").exists()


def test_engine_folder_comes_from_r2_when_seeded(r2):
    s, s3, _, vox = r2
    s3.put_object(Bucket="vf-models", Key="engines/voxcpm/model/config.json", Body=b"{}")
    s3.put_object(Bucket="vf-models", Key="engines/voxcpm/model/sub/weights.bin", Body=b"w" * 70)
    rep = pull.run(s, {"tts"}, s3=s3, log=lambda m: None)
    assert rep["errors"] == []
    assert (vox / "config.json").read_bytes() == b"{}" and (vox / "sub/weights.bin").stat().st_size == 70
    # next boot: already there, nothing pulled
    rep2 = pull.run(s, {"tts"}, s3=s3, log=lambda m: None)
    assert rep2["bytes_total"] == 0


def test_engine_not_in_r2_goes_to_hugging_face(r2, monkeypatch):
    s, s3, _, vox = r2
    called = []
    monkeypatch.setattr(pull, "_hf_fetch", lambda name, e, log: called.append(name))
    rep = pull.run(s, {"tts"}, s3=s3, log=lambda m: None)
    assert called == ["voxcpm"] and rep["errors"] == [] and rep["files"]["engine:voxcpm"]["done"] is True


def test_no_r2_credentials_is_said_plainly(r2):
    s, _, _, _ = r2
    rep = pull.run(s, {"images"}, s3=None, log=lambda m: None) if pull.s3_client({}) is None else None
    assert rep and any("R2_ENDPOINT" in e for e in rep["errors"])


def test_the_real_manifest_names_the_bf16_flux_pair_never_int8():
    from pathlib import Path

    m = pull.load_manifest(Path(__file__).resolve().parent.parent / "models.yaml")
    files, engines = pull.plan(m, {"images", "clips", "music", "tts", "sfx", "align"})
    names = [f["file"] for f in files]
    assert "diffusion_models/flux3-image-klein-bf16.safetensors" in names and "text_encoders/qwen3vl_4b_bf16.safetensors" in names
    assert not any("int8" in n for n in names)
    assert "diffusion_models/acestep_v1.5_xl_sft_bf16.safetensors" in names
    assert "diffusion_models/acestep_v1.5_xl_turbo_bf16.safetensors" not in names   # only on request
    assert {n for n, _ in engines} == {"voxcpm", "mmaudio", "whisper"}
    # every model the pod's three workflows name is in the manifest
    wf_dir = Path(__file__).resolve().parents[2] / "video_factory" / "workflows"
    for wf in ("flux3_klein.json", "video_wan2_2_i2v.json", "music_ace_step_1_5_xl_sft.json"):
        data = json.loads((wf_dir / wf).read_text(encoding="utf-8"))
        for node in data.values():
            for v in (node.get("inputs") or {}).values():
                if isinstance(v, str) and v.endswith(".safetensors"):
                    assert any(n.endswith("/" + v) for n in names), f"{wf} needs {v}"
