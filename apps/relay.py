"""Независимые процессы публикации, чтения и отправки."""

import sys
import time

from apps.events import consume, publish, supervise
from apps.hooks import dispatch, route


def main(mode: str) -> None:
    if mode == "publish":
        supervise(publish)
        return
    target = route()
    if mode == "consume":
        supervise(
            lambda: (
                consume(target.department, target.destination, target.since)
                if target
                else consume(None, None, None)
            )
        )
    elif mode == "hooks":
        if target:
            supervise(lambda: dispatch(target))
        else:
            print("Внешняя отправка отключена")
            while True:
                time.sleep(3600)
    else:
        raise ValueError("Неизвестный режим доставки")


if __name__ == "__main__":
    main(sys.argv[1])
