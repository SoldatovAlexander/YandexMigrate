"""Поиск локальных профилей. Читается только имя профиля, не почта и не история."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from y2b.errors import ProfileError

PROFILE_MARKERS = ("Preferences", "Bookmarks", "History", "Login Data")


@dataclass(frozen=True)
class ProfileRef:
    profile_dir: Path
    user_data_dir: Path
    directory_name: str
    display_name: str
    browser_guess: str


def default_user_data_dirs(
    *,
    home: Path | None = None,
    platform: str | None = None,
    localappdata: str | None = None,
) -> dict[str, Path | None]:
    system = platform or sys.platform
    base_home = home if home is not None else Path.home()
    if system == "darwin":
        return {
            "yandex": base_home / "Library/Application Support/Yandex/YandexBrowser",
            "brave": base_home / "Library/Application Support/BraveSoftware/Brave-Browser",
        }
    if system == "win32":
        local = localappdata if localappdata is not None else os.environ.get("LOCALAPPDATA")
        if not local:
            return {"yandex": None, "brave": None}
        root = Path(local)
        return {
            "yandex": root / "Yandex" / "YandexBrowser" / "User Data",
            "brave": root / "BraveSoftware" / "Brave-Browser" / "User Data",
        }
    return {"yandex": None, "brave": None}


def guess_browser(path: Path) -> str:
    text = str(path).casefold()
    if "yandex" in text or "яндекс" in text:
        return "yandex"
    if "brave" in text:
        return "brave"
    return "unknown"


def _display_names(user_data: Path) -> dict[str, str]:
    path = user_data / "Local State"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    profile_field = data.get("profile")
    if not isinstance(profile_field, dict):
        return {}
    cache = profile_field.get("info_cache", {})
    if not isinstance(cache, dict):
        return {}
    names: dict[str, str] = {}
    for dirname, info in cache.items():
        if isinstance(info, dict) and isinstance(info.get("name"), str) and info["name"].strip():
            names[str(dirname)] = info["name"].strip()
    return names


def list_profiles(user_data: Path) -> list[ProfileRef]:
    if not user_data.exists():
        raise ProfileError(f"Каталог не найден: {user_data}")
    if not user_data.is_dir():
        raise ProfileError(f"Это не каталог: {user_data}")
    try:
        children = sorted(item for item in user_data.iterdir() if item.is_dir())
    except OSError as exc:
        raise ProfileError(
            f"Нет доступа к каталогу: {user_data} ({exc.strerror or exc.__class__.__name__})"
        ) from exc
    names = _display_names(user_data) if _is_user_data_dir(user_data) else {}
    found: list[ProfileRef] = []
    for child in children:
        if child.name in {"System Profile", "Guest Profile", "Crashpad", "ShaderCache"}:
            continue
        if not _is_profile_dir(child):
            continue
        found.append(
            ProfileRef(
                profile_dir=child,
                user_data_dir=user_data,
                directory_name=child.name,
                display_name=names.get(child.name, child.name),
                browser_guess=guess_browser(user_data),
            )
        )
    return found


def diagnose_path(path: Path) -> str:
    if _is_app_bundle(path):
        return "Указан пакет приложения (.app), а не папка профиля."
    if _is_user_data_dir(path):
        profiles = list_profiles(path)
        if not profiles:
            return "Это каталог данных браузера, но готовых профилей в нём не найдено."
        lines = ["Это каталог данных браузера, а не один профиль. Укажите одну из папок:"]
        lines.extend(f"- {item.display_name} — {item.profile_dir}" for item in profiles)
        return "\n".join(lines)
    markers = ", ".join(PROFILE_MARKERS)
    return (
        f"В каталоге нет признаков профиля ({markers}). "
        "Укажите папку профиля, обычно Default или Profile 1."
    )


def resolve_profile(path: Path) -> ProfileRef:
    raw = path.expanduser()
    if not raw.exists():
        raise ProfileError(
            f"Путь не найден: {raw}. Профиль не создаётся автоматически. Проверьте путь."
        )
    if not raw.is_dir():
        raise ProfileError(f"Нужна папка профиля, а это файл: {raw}")
    if _is_app_bundle(raw) or not _is_profile_dir(raw):
        raise ProfileError(diagnose_path(raw))
    user_data = raw.parent if (raw.parent / "Local State").is_file() else raw
    names = _display_names(user_data) if (user_data / "Local State").is_file() else {}
    return ProfileRef(
        profile_dir=raw,
        user_data_dir=user_data,
        directory_name=raw.name,
        display_name=names.get(raw.name, raw.name),
        browser_guess=guess_browser(raw),
    )


def format_profile(profile: ProfileRef) -> str:
    return f"{profile.display_name} [{profile.directory_name}] — {profile.profile_dir}"


def default_status(
    *,
    home: Path | None = None,
    platform: str | None = None,
    localappdata: str | None = None,
) -> list[str]:
    system = platform or sys.platform
    if system not in {"darwin", "win32"}:
        return ["Этап 1 поддерживает каталоги по умолчанию только для macOS и Windows."]
    lines = []
    titles = {"yandex": "Яндекс.Браузер", "brave": "Brave"}
    for browser, path in default_user_data_dirs(
        home=home, platform=system, localappdata=localappdata
    ).items():
        title = titles[browser]
        if path is None:
            lines.append(f"{title}: путь по умолчанию не задан (нет LOCALAPPDATA).")
        elif path.exists():
            lines.append(f"{title}: каталог данных найден: {path}")
        else:
            lines.append(f"{title}: каталог по умолчанию не найден: {path}")
    return lines


def _is_app_bundle(path: Path) -> bool:
    return path.suffix == ".app" or (path / "Contents" / "Info.plist").is_file()


def _is_profile_dir(path: Path) -> bool:
    return any((path / name).exists() for name in PROFILE_MARKERS)


def _is_user_data_dir(path: Path) -> bool:
    return (path / "Local State").is_file()
