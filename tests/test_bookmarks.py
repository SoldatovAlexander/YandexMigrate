"""Закладки: синтетический Bookmarks → Netscape HTML."""

from __future__ import annotations

import html
import json
import os
import stat
from pathlib import Path

import pytest

from y2b import bookmarks


def _bookmarks_file(tmp_path: Path, payload: dict) -> Path:
    profile = tmp_path / "Default"
    profile.mkdir()
    (profile / "Bookmarks").write_text(json.dumps(payload), encoding="utf-8")
    return profile


PAYLOAD = {
    "roots": {
        "bookmark_bar": {
            "type": "folder",
            "name": "Панель <тест>",
            "date_added": "13300000000000000",
            "children": [
                {"type": "url", "name": "A & B", "url": "https://a.test/?x=1&y=2", "date_added": "13300000001000000"},
                {"type": "url", "name": "Скрипт", "url": "javascript:alert(1)"},
                {
                    "type": "folder",
                    "name": "Вложенная",
                    "date_added": "13300000002000000",
                    "children": [{"type": "url", "name": "FTP", "url": "ftp://files.test/"}],
                },
            ],
        },
        "other": {"type": "folder", "name": "Другие", "children": []},
    }
}


def test_html_escapes_names_and_filters_javascript(tmp_path: Path) -> None:
    text, stats = bookmarks.bookmarks_to_html(PAYLOAD)
    assert "<!DOCTYPE NETSCAPE-Bookmark-file-1>" in text
    assert "Панель &lt;тест&gt;" in text
    assert 'HREF="https://a.test/?x=1&amp;y=2"' in text
    assert 'ADD_DATE="1655526400"' in text
    assert "javascript:" not in text
    assert stats["folders"] == 3
    assert stats["urls"] == 2
    assert stats["skipped_dangerous"] == 1
    assert stats["schemes:https"] == 1
    assert stats["schemes:ftp"] == 1


def test_prepare_writes_private_html(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    output = tmp_path / "out" / "bookmarks.html"
    report = bookmarks.prepare_bookmarks(profile, output)
    assert report["status"] == "prepared"
    assert report["import_confirmed"] is False
    assert report["folders"] == 3
    assert report["urls"] == 2
    assert report["skipped_dangerous"] == 1
    assert report["permissions"]["verified"] is True
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert "javascript:" not in output.read_text(encoding="utf-8")


def test_prepare_refuses_overwrite_without_force(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    output = tmp_path / "bookmarks.html"
    bookmarks.prepare_bookmarks(profile, output)
    try:
        bookmarks.prepare_bookmarks(profile, output)
    except Exception as exc:
        assert "--force" in str(exc)
    else:
        raise AssertionError("перезапись без --force не отклонена")
    bookmarks.prepare_bookmarks(profile, output, overwrite=True)


def test_prepare_reports_missing_source(tmp_path: Path) -> None:
    profile = tmp_path / "Empty"
    profile.mkdir()
    try:
        bookmarks.prepare_bookmarks(profile, tmp_path / "x.html")
    except Exception as exc:
        assert "Bookmarks" in str(exc)
    else:
        raise AssertionError("отсутствующий Bookmarks не вызвал ошибку")


def test_roots_required(tmp_path: Path) -> None:
    try:
        bookmarks.bookmarks_to_html({"version": 1})
    except Exception as exc:
        assert "roots" in str(exc)
    else:
        raise AssertionError("файл без roots принят")


def test_bookmarks_output_over_source_rejected(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    source = profile / "Bookmarks"
    original = source.read_bytes()
    with pytest.raises(Exception) as exc:
        bookmarks.prepare_bookmarks(profile, source, overwrite=True)
    assert "совпадает" in str(exc.value)
    assert source.read_bytes() == original


def test_bookmarks_hardlink_output_rejected(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    source = profile / "Bookmarks"
    alias = tmp_path / "alias.html"
    try:
        os.link(source, alias)
    except OSError:
        pytest.skip("жёсткие ссылки недоступны на этой файловой системе")
    original = source.read_bytes()
    with pytest.raises(Exception):
        bookmarks.prepare_bookmarks(profile, alias, overwrite=True)
    assert source.read_bytes() == original


def test_bookmarks_output_into_profile_rejected(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    target_profile = tmp_path / "BraveProfile"
    target_profile.mkdir()
    (target_profile / "Preferences").write_text("{}", encoding="utf-8")
    output = target_profile / "Bookmarks"
    with pytest.raises(Exception) as exc:
        bookmarks.prepare_bookmarks(profile, output)
    assert "профиля" in str(exc.value)
    assert not output.exists()


def test_bookmarks_output_into_profile_subfolder_rejected(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    target_profile = tmp_path / "BraveProfile"
    target_profile.mkdir()
    (target_profile / "Preferences").write_text("{}", encoding="utf-8")
    nested = target_profile / "Extensions" / "state"
    nested.mkdir(parents=True)
    output = nested / "Favicons"
    with pytest.raises(Exception) as exc:
        bookmarks.prepare_bookmarks(profile, output)
    assert "профиля" in str(exc.value)
    assert not output.exists()


def test_bookmarks_output_with_arbitrary_name_in_profile_rejected(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    target_profile = tmp_path / "BraveProfile"
    target_profile.mkdir()
    (target_profile / "Preferences").write_text("{}", encoding="utf-8")
    output = target_profile / "Favicons"
    with pytest.raises(Exception):
        bookmarks.prepare_bookmarks(profile, output, overwrite=True)
    assert not output.exists()


def test_bookmarks_output_next_to_profile_allowed(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    output = tmp_path / "out" / "bookmarks.html"
    report = bookmarks.prepare_bookmarks(profile, output, overwrite=True)
    assert report["status"] == "prepared"


def test_bookmarks_output_via_symlink_into_profile_rejected(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    user_data = tmp_path / "User Data"
    user_data.mkdir()
    real_profile = user_data / "Default"
    real_profile.mkdir()
    (real_profile / "Cookies").write_bytes(b"cookies-db")
    (real_profile / "Preferences").write_text("{}", encoding="utf-8")
    (user_data / "Local State").write_text("{}", encoding="utf-8")
    # Ссылка на вложенную папку профиля без признаков профиля в самой папке.
    real_network = real_profile / "Network"
    real_network.mkdir()
    link = tmp_path / "outside-link"
    os.symlink(real_network, link)
    output = link / "Cookies"
    with pytest.raises(Exception) as exc:
        bookmarks.prepare_bookmarks(profile, output)
    assert "профиля" in str(exc.value) or "данных браузера" in str(exc.value)
    assert (real_profile / "Cookies").read_bytes() == b"cookies-db"


def test_bookmarks_output_via_symlink_chain_rejected(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    target_profile = tmp_path / "BraveProfile"
    target_profile.mkdir()
    (target_profile / "Preferences").write_text("{}", encoding="utf-8")
    (target_profile / "Network").mkdir()
    (target_profile / "Network" / "Cookies").write_bytes(b"cookies-db")
    hop = tmp_path / "hop"
    hop.mkdir()
    # Второе звено цепочки лежит внутри каталога, на который смотрит первое звено.
    os.symlink(target_profile / "Network", hop / "nested")
    first = tmp_path / "first"
    os.symlink(hop, first)
    output = first / "nested" / "Cookies"
    with pytest.raises(Exception) as exc:
        bookmarks.prepare_bookmarks(profile, output)
    assert "профиля" in str(exc.value) or "данных браузера" in str(exc.value)
    assert (target_profile / "Network" / "Cookies").read_bytes() == b"cookies-db"


def test_bookmarks_output_into_user_data_dir_rejected(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    user_data = tmp_path / "User Data"
    user_data.mkdir()
    (user_data / "Local State").write_text("{}", encoding="utf-8")
    local_state = user_data / "Local State"
    output = user_data / "Local State"  # общий файл данных браузера
    with pytest.raises(Exception) as exc:
        bookmarks.prepare_bookmarks(profile, output, overwrite=True)
    assert "данных браузера" in str(exc.value)
    assert local_state.read_text(encoding="utf-8") == "{}"


def test_bookmarks_output_next_to_user_data_allowed(tmp_path: Path) -> None:
    profile = _bookmarks_file(tmp_path, PAYLOAD)
    user_data = tmp_path / "User Data"
    user_data.mkdir()
    (user_data / "Local State").write_text("{}", encoding="utf-8")
    output = tmp_path / "out" / "bookmarks.html"
    report = bookmarks.prepare_bookmarks(profile, output)
    assert report["status"] == "prepared"


def test_chrome_to_unix_is_pure() -> None:
    assert bookmarks.chrome_to_unix("13300000000000000") == 1655526400
    assert bookmarks.chrome_to_unix("0") is None
    assert bookmarks.chrome_to_unix("") is None
    assert bookmarks.chrome_to_unix(None) is None
    assert bookmarks.chrome_to_unix("abc") is None