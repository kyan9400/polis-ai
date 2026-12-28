"""Создать локальные пароли без перезаписи существующих файлов."""

import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1] / ".secrets"
root.mkdir(mode=0o700, exist_ok=True)
for name in ("admin", "reader", "storage"):
    path = root / name
    if not path.exists():
        with path.open("x", encoding="ascii") as f:
            path.chmod(0o444)
            f.write(secrets.token_hex(32))
    if len(path.read_text().strip()) != 64:
        raise SystemExit(f"Проверьте длину секрета {name}")
print("Секреты стенда подготовлены.")
