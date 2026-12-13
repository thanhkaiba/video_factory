"""No setup banner on a machine whose pictures are drawn by other machines (comfy_helpers), as with rented GPU."""
import os
import tempfile

os.environ["VF_DATA_DIR"] = tempfile.mkdtemp(prefix="vf_faces_")

from app import config  # noqa: E402
from app.setup import faces  # noqa: E402


def test_helpers_mean_nothing_to_set_up():
    weak = {"changes": [], "missing": [], "api_needed": True, "face_key": ""}   # a weak card, nothing drawn yet
    config.save_settings({"comfy_helpers": ""})
    assert faces.pending(weak), "a weak card with no helper still needs a picture source"
    config.save_settings({"comfy_helpers": "http://100.101.197.27:8188"})
    assert not faces.pending(weak), "the helpers draw: nothing to set up here"


if __name__ == "__main__":
    test_helpers_mean_nothing_to_set_up()
    print("PASS test_helpers_mean_nothing_to_set_up")
