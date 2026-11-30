"""Локальный перенос части данных Яндекс.Браузера в Brave на том же компьютере.

Этап 1. Инструмент не отправляет данные в сеть и не объявляет перенос истории
успешным, пока пара схем не внесена в проверенный список.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

__version__ = "0.1.0"

def source_revision() -> str:
    """Короткий хеш исходников пакета. Это не git-коммит и не версия браузера."""
    digest = hashlib.sha256()
    root = Path(__file__).resolve().parent
    for path in sorted(root.glob("*.py")):
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()[:16]
