"""Внутренний сервис векторизации. Содержимое запросов не журналируется."""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

root = Path(os.environ.get("POLIS_MODEL", "/model"))
options = ort.SessionOptions()
options.intra_op_num_threads = 1
options.inter_op_num_threads = 1
options.enable_cpu_mem_arena = False
model = ort.InferenceSession(
    (root / "model_quantized.onnx").read_bytes(), options, providers=["CPUExecutionProvider"]
)
tokenizer = Tokenizer.from_buffer((root / "tokenizer.json").read_bytes())
tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
tokenizer.enable_truncation(max_length=512)


def encode(texts: list[str]) -> list[list[float]]:
    batch = tokenizer.encode_batch(texts)
    ids = np.asarray([item.ids for item in batch], dtype=np.int64)
    mask = np.asarray([item.attention_mask for item in batch], dtype=np.int64)
    features = model.run(
        None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
    )[0]
    means = (features * mask[:, :, None]).sum(1) / mask.sum(1, keepdims=True)
    return (means / np.linalg.norm(means, axis=1, keepdims=True)).tolist()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(204 if self.path == "/ready" else 404)
        self.end_headers()

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.path != "/encode" or not 1 <= length <= 64000:
                raise ValueError
            texts = json.loads(self.rfile.read(length))
            if (
                not isinstance(texts, list)
                or not 1 <= len(texts) <= 8
                or not all(isinstance(t, str) and 1 <= len(t) <= 1800 for t in texts)
            ):
                raise ValueError
            data = json.dumps(encode(texts), allow_nan=False).encode()
        except (ValueError, TypeError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
