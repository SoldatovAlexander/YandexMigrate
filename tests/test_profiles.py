"""Профили и замок браузера — только синтетические каталоги."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from y2b import process_guard, profiles
from y2b.errors import BrowserBusyError, ProfileError


def test_list_profiles_skips_system_dirs(tmp_path: Path) -> None:
    make = tmp_path / "User Data"
    for name in ("Default", "Profile 1", "System Profile", "Crashpad"):
        (make / name).mkdir(parents=True)
        (make / name / "Preferences").write_text("{}", encoding="utf-8")
    (make / "Local State").write_text(
        json.dumps({"profile": {"info_cache": {"Default": {"name": "Основной"}}}}),
        encoding="utf-8",
    )
    found = profiles.list_profiles(make)
    assert [item.directory_name for item in found] == ["Default", "Profile 1"]
    assert found[0].display_name == "Основной"


def test_list_profiles_errors(tmp_path: Path) -> None:
    with pytest.raises(ProfileError):
        profiles.list_profiles(tmp_path / "missing")
    (tmp_path / "file.txt").write_text("x")
    with pytest.raises(ProfileError):
        profiles.list_profiles(tmp_path / "file.txt")


def test_resolve_profile_rejects_wrong_paths(tmp_path: Path) -> None:
    with pytest.raises(ProfileError):
        profiles.resolve_profile(tmp_path / "nope")
    (tmp_path / "f.txt").write_text("x")
    with pytest.raises(ProfileError):
        profiles.resolve_profile(tmp_path / "f.txt")
    with pytest.raises(ProfileError):
        profiles.resolve_profile(tmp_path)


def test_resolve_profile_accepts_real_profile(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    (profile / "Bookmarks").write_text("{}", encoding="utf-8")
    ref = profiles.resolve_profile(profile)
    assert ref.directory_name == "Default"
    # Без Local State в родителе каталог данных совпадает с самим профилем.
    assert ref.user_data_dir == profile


def test_resolve_profile_reads_display_name_from_local_state(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    (profile / "Preferences").write_text("{}", encoding="utf-8")
    (tmp_path / "Local State").write_text(
        json.dumps({"profile": {"info_cache": {"Default": {"name": "Основной"}}}}),
        encoding="utf-8",
    )
    ref = profiles.resolve_profile(profile)
    assert ref.user_data_dir == tmp_path
    assert ref.display_name == "Основной"


def test_diagnose_user_data_lists_profiles(tmp_path: Path) -> None:
    user_data = tmp_path / "User Data"
    (user_data / "Default").mkdir(parents=True)
    (user_data / "Default" / "Preferences").write_text("{}", encoding="utf-8")
    (user_data / "Local State").write_text("{}", encoding="utf-8")
    message = profiles.diagnose_path(user_data)
    assert "Default" in message
    assert "каталог данных" in message


def test_default_status_known_platforms(tmp_path: Path) -> None:
    lines = profiles.default_status(home=tmp_path, platform="linux")
    assert lines == ["Этап 1 поддерживает каталоги по умолчанию только для macOS и Windows."]
    lines = profiles.default_status(home=tmp_path, platform="darwin")
    assert any("Яндекс.Браузер" in line for line in lines)
    assert any("Brave" in line for line in lines)


def test_guess_browser_detects_names(tmp_path: Path) -> None:
    assert profiles.guess_browser(tmp_path / "YandexBrowser") == "yandex"
    assert profiles.guess_browser(tmp_path / "Brave-Browser") == "brave"
    assert profiles.guess_browser(tmp_path / "SomethingElse") == "unknown"


def test_interpret_lock_states() -> None:
    assert process_guard.interpret_lock(
        exists=False, is_symlink=False, link_target=None, os_name="posix", pid_is_alive=lambda p: True
    )[0] == "absent"
    assert process_guard.interpret_lock(
        exists=True, is_symlink=True, link_target="host-123456", os_name="posix", pid_is_alive=lambda p: False
    )[0] == "stale"
    assert process_guard.interpret_lock(
        exists=True, is_symlink=True, link_target="host-999999999", os_name="posix", pid_is_alive=lambda p: True
    )[0] == "busy"
    assert process_guard.interpret_lock(
        exists=True, is_symlink=True, link_target="garbage", os_name="posix", pid_is_alive=lambda p: False
    )[0] == "unknown"
    assert process_guard.interpret_lock(
        exists=True, is_symlink=False, link_target=None, os_name="posix", pid_is_alive=lambda p: False
    )[0] == "unknown"
    assert process_guard.interpret_lock(
        exists=True, is_symlink=False, link_target=None, os_name="nt", pid_is_alive=lambda p: False
    )[0] == "busy"


def test_ensure_idle_blocks_on_live_lock(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    lock = tmp_path / "SingletonLock"
    os.symlink(f"host-{os.getpid()}", lock)
    with pytest.raises(BrowserBusyError):
        process_guard.ensure_idle(profile)
    lock.unlink()
    assert "нет" in process_guard.ensure_idle(profile).lower()
def test_list_profiles_tolerates_broken_local_state(tmp_path: Path) -> None:
    """Любой некорректный Local State не роняет поиск профилей."""
    make = tmp_path / "User Data"
    profile = make / "Default"
    profile.mkdir(parents=True)
    (profile / "Preferences").write_text("{}", encoding="utf-8")
    for broken in ('[]', 'null', '{"profile": []}', '{"profile": {"info_cache": []}}', "{broken"):
        (make / "Local State").write_text(broken, encoding="utf-8")
        found = profiles.list_profiles(make)
        assert [item.directory_name for item in found] == ["Default"], broken
        assert found[0].display_name == "Default"


def test_interpret_lock_windows_without_lock_is_unknown() -> None:
    """На Windows отсутствие SingletonLock не доказывает закрытый браузер."""
    status, message = process_guard.interpret_lock(
        exists=False, is_symlink=False, link_target=None, os_name="nt", pid_is_alive=lambda pid: False
    )
    assert status == "unknown"
    assert "Windows" in message
