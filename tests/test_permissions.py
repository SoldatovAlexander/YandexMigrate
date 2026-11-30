"""Права на файлы: режим 0600, отказ от перезаписи, разбор icacls."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from y2b import permissions


def test_write_private_text_creates_0600(tmp_path: Path) -> None:
    target = tmp_path / "sub" / "file.txt"
    result = permissions.write_private_text(target, "данные", overwrite=False)
    assert result["verified"] is True
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert target.read_text(encoding="utf-8") == "данные"


def test_write_private_text_no_overwrite_without_flag(tmp_path: Path) -> None:
    target = tmp_path / "file.txt"
    permissions.write_private_text(target, "первый", overwrite=False)
    with pytest.raises(FileExistsError):
        permissions.write_private_text(target, "второй", overwrite=False)
    assert target.read_text(encoding="utf-8") == "первый"
    permissions.write_private_text(target, "второй", overwrite=True)
    assert target.read_text(encoding="utf-8") == "второй"


def test_write_private_text_rejects_symlink(tmp_path: Path) -> None:
    link = tmp_path / "link.txt"
    os.symlink(tmp_path / "elsewhere.txt", link)
    with pytest.raises(OSError):
        permissions.write_private_text(link, "x", overwrite=False)


def test_restrict_private_dir_mode(tmp_path: Path) -> None:
    folder = tmp_path / "private"
    folder.mkdir()
    result = permissions.restrict_private_dir(folder)
    assert result["verified"] is True
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700


def test_parse_icacls_only_user() -> None:
    assert permissions.parse_icacls("file.txt DESKTOP\\alice:(R,W)", "alice")["only_user"] is True
    twice = "file.txt DESKTOP\\alice:(R,W)\nfile.txt alice:(F)\n"
    assert permissions.parse_icacls(twice, "alice")["only_user"] is True
    mixed = "file.txt ANONYMOUS:(R,W)\nfile.txt DESKTOP\\alice:(R,W)\n"
    assert permissions.parse_icacls(mixed, "alice")["only_user"] is False
    assert permissions.parse_icacls("file.txt DESKTOP\\bob:(R,W)", "alice")["only_user"] is False
    assert permissions.parse_icacls("", "alice")["only_user"] is False


def test_platform_note_mentions_current_os() -> None:
    assert permissions.platform_note()


def test_write_private_text_keeps_previous_on_write_failure(
    tmp_path: Path, monkeypatch
) -> None:
    """Сбой записи не должен уничтожать существующий файл (атомарная замена)."""
    target = tmp_path / "file.txt"
    target.write_text("ПРЕЖНИЙ", encoding="utf-8")

    def failing_fsync(fd):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "fsync", failing_fsync)
    with pytest.raises(OSError):
        permissions.write_private_text(target, "новый", overwrite=True)
    assert target.read_text(encoding="utf-8") == "ПРЕЖНИЙ"
    assert not (tmp_path / ".file.txt.y2b-tmp").exists()


def test_write_private_text_keeps_previous_on_replace_failure(
    tmp_path: Path, monkeypatch
) -> None:
    target = tmp_path / "file.txt"
    target.write_text("ПРЕЖНИЙ", encoding="utf-8")

    def failing_replace(src, dst):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", failing_replace)
    with pytest.raises(OSError):
        permissions.write_private_text(target, "новый", overwrite=True)
    assert target.read_text(encoding="utf-8") == "ПРЕЖНИЙ"


def test_write_private_text_refuses_unverified_permissions(
    tmp_path: Path, monkeypatch
) -> None:
    target = tmp_path / "file.txt"
    target.write_text("ПРЕЖНИЙ", encoding="utf-8")
    monkeypatch.setattr(
        permissions,
        "restrict_private_file",
        lambda path: {"verified": False, "note": "ACL не подтверждён"},
    )
    with pytest.raises(OSError):
        permissions.write_private_text(target, "новый", overwrite=True)
    assert target.read_text(encoding="utf-8") == "ПРЕЖНИЙ"
    assert permissions.platform_note()