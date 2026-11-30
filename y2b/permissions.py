"""Ограничение прав на файлы с паролями и резервные копии.

На POSIX права проверяются после chmod. На Windows вызывается icacls.
verified=False, если в ACL есть другие участники или команду выполнить нельзя.
Живая проверка Windows здесь не выполнялась.
"""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path


def restrict_private_file(path: Path) -> dict:
    return _restrict(path, directory=False)


def restrict_private_dir(path: Path) -> dict:
    return _restrict(path, directory=True)


def _restrict(path: Path, *, directory: bool) -> dict:
    if os.name == "posix":
        mode = 0o700 if directory else 0o600
        os.chmod(path, mode)
        actual = stat.S_IMODE(path.stat().st_mode)
        return {
            "method": "chmod",
            "requested": oct(mode),
            "actual": oct(actual),
            "verified": actual == mode,
            "note": "",
        }
    if os.name == "nt":
        return _restrict_windows(path, directory=directory)
    return {
        "method": "none",
        "requested": None,
        "actual": None,
        "verified": False,
        "note": "Ограничение прав для этой ОС не реализовано. Храните файл в личной папке.",
    }


def _restrict_windows(path: Path, *, directory: bool) -> dict:
    user = os.environ.get("USERNAME")
    if not user:
        return _acl_result(
            None,
            False,
            "USERNAME пуста. Права не проверены. Выберите папку, доступную только вам.",
        )
    grant = "(OI)(CI)(R,W)" if directory else "(R,W)"
    try:
        subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:{grant}"],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        shown = subprocess.run(
            ["icacls", str(path)],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _acl_result(
            grant,
            False,
            f"icacls не выполнен ({exc.__class__.__name__}). Файл наследует права папки.",
        )
    parsed = parse_icacls(shown.stdout, user)
    note = parsed["note"]
    if shown.returncode != 0:
        note = "icacls вернул ненулевой код. " + note
    result = _acl_result(grant, bool(parsed["only_user"]) and shown.returncode == 0, note)
    result["actual"] = parsed["principals"]
    return result


def _acl_result(requested, verified: bool, note: str) -> dict:
    return {
        "method": "icacls",
        "requested": requested,
        "actual": None,
        "verified": verified,
        "note": note,
    }


def parse_icacls(output: str, user: str) -> dict:
    """Разбор вывода icacls. Возвращает имена участников, не содержимое файла."""
    principals: list[str] = []
    for raw in output.splitlines():
        line = raw.strip()
        lowered = line.lower()
        if not line or lowered.startswith("successfully processed"):
            continue
        if lowered.startswith("processed file"):
            continue
        if ":(" not in line:
            continue
        left = line.split(":(")[0].strip()
        token = left.split()[-1] if left else ""
        if token:
            principals.append(token)
    user_fold = user.casefold()
    only_user = bool(principals) and all(
        item.casefold() == user_fold or item.casefold().endswith("\\" + user_fold)
        for item in principals
    )
    if not principals:
        note = (
            "ACL не разобран. Доступ не считаем ограниченным. "
            "На Windows файл может наследовать права папки."
        )
    elif only_user:
        note = "В разобранном выводе указан только текущий пользователь."
    else:
        note = (
            "В ACL есть другие участники. Исключительный доступ не подтверждён. "
            "Сохраните CSV в каталог без лишнего наследования."
        )
    return {"principals": principals, "only_user": only_user, "note": note}


def write_private_text(path: Path, text: str, *, overwrite: bool) -> dict:
    """Атомарная запись: временный файл на том же томе, затем замена.

    При любой ошибке (создание, запись, fsync, замена, ограничение прав)
    прежний файл остаётся на месте. Прежний файл заменяется только после
    полной проверки нового.
    """
    if path.is_symlink():
        raise OSError("Путь является символической ссылкой. Укажите обычный файл.")
    if path.exists() and not overwrite:
        raise FileExistsError(str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.parent / f".{path.name}.y2b-tmp"
    if temporary.exists() or temporary.is_symlink():
        temporary.unlink()
    fd = os.open(str(temporary), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        result = restrict_private_file(temporary)
        if not result.get("verified"):
            raise OSError(
                "Не удалось подтвердить ограничение прав временного файла: "
                f"{result.get('note') or 'права не подтверждены'}."
            )
        if os.path.exists(str(path)) and os.path.samefile(temporary, path):
            raise OSError("Временный файл совпал с целевым. Запись остановлена.")
        os.replace(temporary, path)
    except Exception:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise
    result["path"] = str(path)
    result["atomic"] = True
    return result


def platform_note() -> str:
    if sys.platform == "darwin":
        return "macOS: новый файл создаётся с режимом 0600, режим затем проверяется."
    if sys.platform == "win32":
        return "Windows: вызывается icacls. Чужие записи в ACL не считаются успехом."
    return "Текущая ОС вне основной поддержки этапа 1."
