import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import torch
from safetensors import safe_open
from safetensors.torch import save_file

BASE = "https://huggingface.co/ACE-Step/acestep-v15-xl-turbo/resolve/main/"


def get(name: str, dst: Path) -> None:
    with urllib.request.urlopen(BASE + name, timeout=120) as r, open(dst, "wb") as f:
        while True:
            b = r.read(1 << 22)
            if not b:
                break
            f.write(b)


def light(x):
    if not x.is_floating_point():
        return x
    return x.to(torch.float8_e4m3fn if x.ndim == 2 and x.numel() > 100000 else torch.bfloat16)


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(1, 5):
        raw = out / "raw.bin"
        get(f"model-0000{i}-of-00004.safetensors", raw)
        with safe_open(str(raw), "pt") as f:
            got = {k: light(f.get_tensor(k)) for k in f.keys()}
        raw.unlink()
        dst = out / f"sound-{i}.safetensors"
        save_file(got, str(dst))
        del got
        h = hashlib.sha256()
        with open(dst, "rb") as f:
            while b := f.read(1 << 22):
                h.update(b)
        rows.append({"name": dst.name, "size": dst.stat().st_size, "sha256": h.hexdigest()})
        print(rows[-1], flush=True)
    (out / "files.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
