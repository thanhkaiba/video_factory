"""seed_r2.py sends an engine folder to R2 once, without the Hugging Face cache's blobs (sent as snapshot files)."""
import boto3
from moto import mock_aws

import seed_r2
from vf_gpu import pull
from vf_gpu.settings import Settings


def test_seed_then_pull_back(tmp_path):
    src = tmp_path / "mmaudio"
    (src / "weights").mkdir(parents=True)
    (src / "weights" / "mmaudio_large_44k_v2.pth").write_bytes(b"m" * 200)
    hf = src / "hf" / "hub" / "models--apple--clip"
    (hf / "blobs").mkdir(parents=True)
    (hf / "blobs" / "abc").write_bytes(b"c" * 50)
    (hf / "snapshots" / "rev1").mkdir(parents=True)
    (hf / "snapshots" / "rev1" / "open_clip_model.safetensors").symlink_to(hf / "blobs" / "abc")
    (hf / "refs").mkdir()
    (hf / "refs" / "main").write_text("rev1")
    (src / "hf" / ".locks").mkdir()
    (src / "hf" / ".locks" / "x.lock").write_text("")
    eng = {"prefix": "engines/mmaudio/", "dest": str(src), "features": ["sfx"], "check": "weights/mmaudio_large_44k_v2.pth"}
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="vf-models")
        sent, size = seed_r2.seed(s3, "vf-models", "mmaudio", eng, dry=False, log=lambda m: None)
        keys = sorted(o["Key"] for o in s3.list_objects_v2(Bucket="vf-models")["Contents"])
        assert keys == ["engines/mmaudio/hf/hub/models--apple--clip/refs/main",
                        "engines/mmaudio/hf/hub/models--apple--clip/snapshots/rev1/open_clip_model.safetensors",
                        "engines/mmaudio/weights/mmaudio_large_44k_v2.pth"]
        assert seed_r2.seed(s3, "vf-models", "mmaudio", eng, dry=False, log=lambda m: None) == (0, 0)   # once
        # a new pod pulls it back from R2
        dest = tmp_path / "pod" / "mmaudio"
        mf = tmp_path / "models.yaml"
        mf.write_text(f"bucket: vf-models\ncomfy: []\nengines:\n  mmaudio:\n    features: [sfx]\n    prefix: engines/mmaudio/\n    dest: {dest}\n    check: weights/mmaudio_large_44k_v2.pth\n")
        rep = pull.run(Settings(token="t" * 40, data_dir=tmp_path / "d", models_file=mf), {"sfx"}, s3=s3, log=lambda m: None)
        assert rep["errors"] == []
        assert (dest / "hf/hub/models--apple--clip/snapshots/rev1/open_clip_model.safetensors").read_bytes() == b"c" * 50
