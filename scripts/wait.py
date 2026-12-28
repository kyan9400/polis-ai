"""Дождаться всех зависимостей, включая необязательные."""

import json
import os
import time
from urllib.request import urlopen

url = f"http://127.0.0.1:{os.getenv('POLIS_PORT', '8113')}/ready"
deadline = time.monotonic() + 240
while time.monotonic() < deadline:
    try:
        with urlopen(url, timeout=6) as response:
            status = json.load(response)
        if (
            status["состояние"] == "готов"
            and len(status["сервисы"]) == 5
            and all(status["сервисы"].values())
        ):
            print("Все пять сервисов доступны.")
            break
    except (OSError, ValueError):
        pass
    time.sleep(3)
else:
    raise SystemExit("Стенд не готов. Проверьте docker compose ps -a и журналы migrate и api.")
