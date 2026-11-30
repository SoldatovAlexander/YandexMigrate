"""Проверка, что браузер не держит каталог профиля.

Процессы не завершаются. Если состояние замка непонятно, запись запрещается.
На Windows отсутствие SingletonLock не считается доказательством закрытого
браузера: реализация Chromium на Windows использует и другие механизмы
(lockfile, системные объекты). До живой проверки на реальной Windows
операции, изменяющие историю, там блокируются.
"""

from __future__ import annotations

import os
from pathlib import Path

from y2b.errors import BrowserBusyError

WINDOWS_VERIFIED = False  # живая проверка на Windows не проводилась


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def interpret_lock(
    *,
    exists: bool,
    is_symlink: bool,
    link_target: str | None,
    os_name: str,
    pid_is_alive,
) -> tuple[str, str]:
    """Возвращает (absent|stale|busy|unknown, пояснение)."""
    if os_name == "nt":
        if exists:
            return (
                "busy",
                "Найден SingletonLock. Закройте браузер обычным выходом (Файл → Выход "
                "или крестик окна) и повторите. Процесс не будет закрыт принудительно. "
                "Проверка pid на Windows этой версией на живой системе не подтверждалась: "
                "наличие замка само по себе блокирует запись.",
            )
        if not WINDOWS_VERIFIED:
            return (
                "unknown",
                "Windows: SingletonLock отсутствует, но это не доказывает, что браузер закрыт "
                "(Chromium использует и другие механизмы блокировки). До живой проверки на "
                "реальной Windows операции, изменяющие историю, блокируются.",
            )
        return ("absent", "SingletonLock нет — признака запущенного браузера по замку нет.")
    if not exists:
        return ("absent", "SingletonLock нет — признака запущенного браузера по замку нет.")
    if not is_symlink or not link_target:
        return (
            "unknown",
            "SingletonLock есть, но из него нельзя прочитать pid. Закройте браузер обычным способом и повторите.",
        )
    pid_part = link_target.rsplit("-", 1)[-1]
    if not pid_part.isdigit():
        return (
            "unknown",
            "SingletonLock есть, но pid не распознан. Закройте браузер обычным способом и повторите.",
        )
    pid = int(pid_part)
    if pid_is_alive(pid):
        return (
            "busy",
            f"Браузер, похоже, запущен (pid {pid}). Закройте его через меню выхода, "
            "не снимая процесс принудительно, и повторите.",
        )
    return (
        "stale",
        f"SingletonLock указывает на pid {pid}, процесс не найден. Запись не блокируется этим замком.",
    )


def user_data_dir_for(profile_dir: Path) -> Path:
    profile_dir = profile_dir.resolve()
    if (profile_dir / "Local State").is_file():
        return profile_dir
    parent = profile_dir.parent
    if (parent / "Local State").is_file():
        return parent
    return parent


def lock_status(user_data_dir: Path) -> tuple[str, str]:
    lock = user_data_dir / "SingletonLock"
    exists = lock.exists() or lock.is_symlink()
    is_link = lock.is_symlink()
    target = None
    if is_link:
        try:
            target = os.readlink(lock)
        except OSError:
            target = None
    return interpret_lock(
        exists=exists,
        is_symlink=is_link,
        link_target=target,
        os_name=os.name,
        pid_is_alive=pid_alive,
    )


def ensure_idle(profile_dir: Path) -> str:
    """Разрешает запись только при absent или stale. Возвращает пояснение."""
    status, message = lock_status(user_data_dir_for(profile_dir))
    if status in {"busy", "unknown"}:
        raise BrowserBusyError(message)
    return message
