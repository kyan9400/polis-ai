"""Загрузка фиксированной версии модели без отправки документов."""

import hashlib
import shutil
import urllib.request
from pathlib import Path

BASE = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/"
FILES = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
}


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare() -> None:
    root = Path(__file__).resolve().parents[1] / ".models" / "e5-v1"
    root.mkdir(exist_ok=True, parents=True)
    for name, expected in FILES.items():
        dest = root / Path(name).name
        if not dest.exists() or digest(dest) != expected:
            temp = dest.with_suffix(".part")
            with urllib.request.urlopen(BASE + name, timeout=120) as src, temp.open("wb") as target:
                shutil.copyfileobj(src, target)
            if digest(temp) != expected:
                raise RuntimeError("Не совпадает контрольная сумма модели")
            temp.replace(dest)
        print("Проверено", name, flush=True)


if __name__ == "__main__":
    prepare()
