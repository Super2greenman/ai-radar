import hashlib
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from app.config import cfg

root = Path("data/e5")


def remote():
    return bool(
        cfg.embedding_model != "local-e5"
        and cfg.allow_remote_embedding
        and cfg.embedding_base_url
        and cfg.embedding_api_key.get_secret_value()
    )


def version():
    if cfg.embedding_model == "local-e5" and all(
        (root / f).is_file() for f in ["tokenizer.json", "model_quantized.onnx"]
    ):
        return "e5-small:f80102d3:384:v1"
    if remote():
        host = hashlib.sha256(cfg.embedding_base_url.encode()).hexdigest()[:10]
        return f"{host}:{cfg.embedding_model}:{cfg.embedding_dim}:v1"
    return "text-only"


@lru_cache(maxsize=1)
def local():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(root / "tokenizer.json"))
    tok.enable_truncation(max_length=512)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    return tok, ort.InferenceSession(
        str(root / "model_quantized.onnx"), options, providers=["CPUExecutionProvider"]
    )


def split(title, text):
    text = title + "\n" + text
    if version().startswith("e5-small:"):
        offsets = full_tokenizer().encode(text, add_special_tokens=False).offsets
    else:
        offsets = [m.span() for m in re.finditer(r"[A-Za-z0-9_]{1,5}|[^\s]", text)]
    start = 0
    while start < len(offsets):
        end = min(start + 480, len(offsets))
        if end < len(offsets):
            for i in range(end - 1, start + 399, -1):
                if text[offsets[i][1] - 1] in ".!?。！？\n":
                    end = i + 1
                    break
        yield text[offsets[start][0] : offsets[end - 1][1]]
        if end == len(offsets):
            break
        start = end - 80


@lru_cache(maxsize=1)
def full_tokenizer():
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(root / "tokenizer.json"))
    tok.no_truncation()
    return tok


def encode(texts, query=False):
    if version() == "text-only":
        return [None] * len(texts)
    if remote():
        from openai import OpenAI

        with OpenAI(
            base_url=cfg.embedding_base_url,
            api_key=cfg.embedding_api_key.get_secret_value(),
            timeout=18,
            max_retries=1,
        ) as api:
            values = [
                d.embedding
                for d in api.embeddings.create(
                    model=cfg.embedding_model, input=texts
                ).data
            ]
        if len(values) != len(texts) or any(
            len(v) != cfg.embedding_dim for v in values
        ):
            raise ValueError("向量维度异常")
    else:
        tokenizer, session = local()
        values = []
        for text in texts:
            enc = tokenizer.encode(("query: " if query else "passage: ") + text)
            inputs = {
                "input_ids": enc.ids,
                "attention_mask": enc.attention_mask,
                "token_type_ids": enc.type_ids,
            }
            output = session.run(
                None, {k: np.asarray([v], dtype=np.int64) for k, v in inputs.items()}
            )[0][0]
            values.append(output.mean(axis=0))
    return [
        (v / np.maximum(np.linalg.norm(v), 1e-9)).tolist()
        for v in np.asarray(values, dtype="float32")
    ]
