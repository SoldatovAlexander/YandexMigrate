"""Проверки выходных путей: не перезаписать источник и файлы профиля.

Проверки выполняются до открытия выходного файла. Совпадение определяется
через os.path.samefile (жёсткие ссылки) и resolve (разные записи пути).
Каталоги профилей запрещены целиком, включая вложенные папки.
"""

from __future__ import annotations

import os
from pathlib import Path

from y2b.errors import TransferError

PROFILE_MARKERS = ("Preferences", "Bookmarks", "History", "Login Data")


def _resolved(path: Path) -> Path:
    try:
        return path.resolve()
    except OSError:
        return path.absolute()


def looks_like_profile_dir(folder: Path) -> bool:
    """Каталог похож на профиль браузера по типичным файлам."""
    return any((folder / name).exists() for name in PROFILE_MARKERS)


def _is_browser_data_dir(folder: Path) -> bool:
    """Каталог данных браузера: общий Local State лежит рядом с папками профилей."""
    return (folder / "Local State").is_file()


def enclosing_protected_dir(path: Path) -> Path | None:
    """Каталог профиля или данных браузера для разрешённого пути.

    Путь разрешается через symlinks: защита не обходится ссылкой на вложенную
    папку профиля. Проверяются родители разрешённого пути и сам путь-каталог.
    """
    try:
        resolved = path.resolve()
    except OSError:
        resolved = path.absolute()
    folder = resolved if resolved.is_dir() else resolved.parent
    while True:
        if looks_like_profile_dir(folder) or _is_browser_data_dir(folder):
            return folder
        parent = folder.parent
        if parent == folder:
            return None
        folder = parent


def ensure_safe_output(source: Path, output: Path, *, label: str) -> None:
    """Отклоняет вывод поверх источника или внутрь каталога профиля/данных браузера."""
    if output.is_symlink():
        raise TransferError(
            f"Путь для файла {label} является символической ссылкой. Укажите обычный файл."
        )
    if output.exists() and output.is_dir():
        raise TransferError(f"Путь для файла {label} указывает на каталог: {output}")
    if source.exists() and output.exists():
        try:
            same = os.path.samefile(source, output)
        except OSError:
            same = False
        if same:
            raise TransferError(
                f"Выходной файл {label} совпадает с исходным файлом (включая жёсткую ссылку): "
                f"{output}. Выберите другой путь, например отдельную папку для экспорта."
            )
    if _resolved(source) == _resolved(output):
        raise TransferError(
            f"Выходной файл {label} совпадает с исходным путём: {output}. "
            "Выберите другой путь, например отдельную папку для экспорта."
        )
    protected = enclosing_protected_dir(output)
    if protected is not None:
        kind = "данных браузера" if _is_browser_data_dir(protected) else "профиля браузера"
        raise TransferError(
            f"Нельзя записывать файл {label} внутрь каталога {kind}: {protected}. "
            "Каталоги профилей и общие файлы браузера защищены целиком, включая "
            "вложенные папки и пути через символические ссылки. "
            "Выберите папку вне профилей, например ~/y2b-out."
        )