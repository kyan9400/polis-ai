"""Создать локальные пароли без перезаписи существующих файлов."""

import json
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1] / ".secrets"
root.mkdir(mode=0o700, exist_ok=True)
for name in (
    "admin",
    "reader",
    "storage",
    "web",
    "jwt",
    "files_key",
    "ocr",
    "ocr_key",
    "grafana",
    "metrics",
    "relay",
    "hook_key",
    "restic",
    "restore_admin",
    "restore_storage",
):
    path = root / name
    if not path.exists():
        with path.open("x", encoding="ascii") as f:
            path.chmod(0o444)
            f.write(secrets.token_hex(32))
    if len(path.read_text().strip()) != 64:
        raise SystemExit(f"Проверьте длину секрета {name}")
print("Секреты стенда подготовлены.")


# Учебные пароли видит только контейнер подготовки базы.

accounts = root / "accounts.json"
if not accounts.exists():
    with accounts.open("x", encoding="utf-8") as out:
        accounts.chmod(0o444)
        json.dump(
            {
                role + suffix: secrets.token_urlsafe(18)
                for suffix in ("", "2")
                for role in (
                    "operator",
                    "specialist",
                    "expert",
                    "lead",
                    "auditor",
                    "admin",
                    "engineer",
                    "second",
                    "third",
                )
            },
            out,
            indent=2,
        )
