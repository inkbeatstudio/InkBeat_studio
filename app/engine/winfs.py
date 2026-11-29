from __future__ import annotations

import os
import shutil
import sys
import time

BUSY = (5, 32, 33)


def _retry(fn):
    def wrapped(*a, **k):
        delay = 0.04
        for _ in range(40):
            try:
                return fn(*a, **k)
            except PermissionError as e:
                if getattr(e, "winerror", None) not in BUSY:
                    raise
                time.sleep(delay)
                delay = min(0.3, delay * 1.5)
        return fn(*a, **k)

    wrapped.__wrapped__ = fn
    return wrapped


def install() -> None:
    if sys.platform != "win32" or getattr(os, "_inkbeat_retry", False):
        return
    os.replace = _retry(os.replace)
    os.rename = _retry(os.rename)
    os.remove = _retry(os.remove)
    os.unlink = _retry(os.unlink)
    shutil.copyfile = _retry(shutil.copyfile)
    os._inkbeat_retry = True


def busy_message(e: BaseException) -> str | None:
    if isinstance(e, PermissionError) and getattr(e, "winerror", None) in BUSY:
        return ("Файл зараз зайнятий іншою програмою: можливо, він відкритий у плеєрі, у другому вікні InkBeat "
                "або його саме перевіряє антивірус. Закрийте його і повторіть дію.")
    return None
