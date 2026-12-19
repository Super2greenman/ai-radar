"""Fetch only public data files. Verify bytes before replacing the active model."""

import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen

parser = argparse.ArgumentParser()
parser.add_argument("--mirror", action="store_true")
host = "hf-mirror.com" if parser.parse_args().mirror else "huggingface.co"
root = Path("data/e5")
root.mkdir(parents=True, exist_ok=True)
for filename, digest in {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
}.items():
    path = root / Path(filename).name
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
        continue
    tmp = path.with_suffix(".part")
    with (
        urlopen(
            f"https://{host}/Xenova/multilingual-e5-small/resolve/main/{filename}",
            timeout=120,
        ) as r,
        tmp.open("wb") as f,
    ):
        while data := r.read(1048576):
            f.write(data)
    if hashlib.sha256(tmp.read_bytes()).hexdigest() != digest:
        raise ValueError("模型校验失败")
    tmp.replace(path)
print("E5 文件校验完成")
