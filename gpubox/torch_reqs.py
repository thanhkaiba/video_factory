"""Build helper (Dockerfile): what an environment's PyTorch still needs, as requirement lines.

    python torch_reqs.py first  > part1.txt     the biggest NVIDIA libraries (cuDNN, cuSPARSELt, NCCL)
    python torch_reqs.py rest   > part2.txt     every other requirement of torch, torchvision and torchaudio

PyTorch is installed in three layers (torch itself without its requirements, then these two parts) so that no layer
of the image is much over 1.5 GB: GHCR's download links live about nine minutes, and a rented machine that cannot
fetch a layer in that time retries it from the start forever (a single 6.9 GB layer never came down on Vast)."""
import importlib.metadata as md
import re
import sys

FIRST = ("nvidia-cudnn", "nvidia-cusparselt", "nvidia-nccl")


def reqs() -> list[str]:
    out: list[str] = []
    for dist in ("torch", "torchvision", "torchaudio"):
        try:
            got = md.requires(dist) or []
        except md.PackageNotFoundError:
            continue
        for r in got:
            if "extra ==" in r.replace('"', "'").replace("extra=='", "extra == '"):
                continue   # optional extras are not installed
            if re.match(r"^(torch|torchvision|torchaudio)\b", r):
                continue   # the three are installed already
            out.append(r)
    return sorted(set(out))


if __name__ == "__main__":
    part = sys.argv[1] if len(sys.argv) > 1 else "rest"
    for r in reqs():
        big = r.startswith(FIRST)
        if (part == "first") == big:
            print(r)
