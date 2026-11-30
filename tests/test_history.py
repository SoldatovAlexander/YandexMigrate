"""История: сверка схем, объединение рабочей копии, откат."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from y2b import backup, history, history_apply
from y2b.errors import BrowserBusyError, TransferError, UnverifiedHistoryError
from conftest import make_history, make_profile

SRC = Path("src/History")
DST = Path("dst/History")


def _allowlist(src: Path, dst: Path) -> tuple[dict, ...]:
    source_fp = history.fingerprint(src)
    target_fp = history.fingerprint(dst)
    return (
        {
            "source": history._public_fingerprint(source_fp),
            "target": history._public_fingerprint(target_fp),
            "evidence_id": "EV-SYNTH-TEST",
        },
    )


def _build_pair(tmp_path: Path) -> tuple[Path, Path]:
    yandex = make_profile(tmp_path / "Yandex", "Default")
    brave = make_profile(tmp_path / "Brave", "Default")
    make_history(
        yandex / "History",
        urls=[
            (1, "https://shared.test/", "Shared", 200),
            (2, "https://new.test/", "New", 300),
        ],
        visits=[
            (1, 1, 100, 0, 10),
            (2, 1, 200, 1, 20),
            (3, 2, 300, 0, 30),
        ],
    )
    make_history(
        brave / "History",
        urls=[(1, "https://shared.test/", "Shared", 100)],
        visits=[(1, 1, 100, 0, 10)],
    )
    return yandex, brave


def _rows(path: Path, sql: str) -> list[tuple]:
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def test_check_history_reports_unverified_by_default(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    report = history_apply.check_history(yandex, brave)
    assert report["status"] == "unverified"
    assert report["files_changed"] is False
    assert report["source"]["visit_column_count"] > 0


def test_check_history_accepts_only_exact_fingerprint_pair(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    assert history_apply.check_history(yandex, brave, allow)["status"] == "allowed"
    # Тот же источник, но другая схема цели — пары нет.
    mismatched = dict(allow[0]["target"])
    mismatched["meta_version"] = "unexpected"
    other = ({"source": allow[0]["source"], "target": mismatched, "evidence_id": "EV"},)
    assert history_apply.check_history(yandex, brave, other)["status"] == "unverified"
    blanks = ({"source": allow[0]["source"], "target": allow[0]["target"], "evidence_id": ""},)
    assert history_apply.check_history(yandex, brave, blanks)["status"] == "unverified"


def test_merge_refuses_unverified_without_touching_files(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    before = (brave / "History").read_bytes()
    with pytest.raises(UnverifiedHistoryError):
        history_apply.merge_history(
            yandex, brave, tmp_path / "backup", apply=True, allowlist=()
        )
    assert (brave / "History").read_bytes() == before
    assert not (tmp_path / "backup").exists()


def test_merge_dedups_visits_and_counts_urls(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    report = history_apply.merge_history(
        yandex, brave, tmp_path / "backup", apply=True, allowlist=allow
    )
    assert report["status"] == "merged"
    assert report["inserted_visits"] == 2
    assert report["skipped_duplicates"] == 1
    assert report["inserted_urls"] == 1
    assert report["files_changed"] is True
    assert report["requirement_done"] is False

    visits = _rows(
        brave / "History",
        "SELECT u.url, v.visit_time FROM visits v JOIN urls u ON u.id = v.url ORDER BY v.visit_time",
    )
    assert visits == [
        ("https://shared.test/", 100),
        ("https://shared.test/", 200),
        ("https://new.test/", 300),
    ]
    counters = _rows(
        brave / "History",
        "SELECT url, visit_count, last_visit_time FROM urls ORDER BY id",
    )
    assert counters == [
        ("https://shared.test/", 2, 200),
        ("https://new.test/", 1, 300),
    ]
    assert (tmp_path / "backup" / "manifest.json").is_file()
    assert not (brave / ".y2b-work").exists()
    assert backup.read_state(brave) is None


def test_merge_rolls_back_when_replace_fails(tmp_path: Path, monkeypatch) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    original = (brave / "History").read_bytes()
    with pytest.raises(OSError):
        history_apply.merge_history(
            yandex, brave, tmp_path / "backup", apply=True, allowlist=allow,
            fail_at="after_replace",
        )
    assert (brave / "History").read_bytes() == original
    assert backup.read_state(brave) is None
    assert not (brave / ".y2b-work").exists()


def test_merge_stops_on_live_lock_before_backup(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    import os

    os.symlink(f"host-{os.getpid()}", brave.parent / "SingletonLock")
    before = (brave / "History").read_bytes()
    with pytest.raises(BrowserBusyError):
        history_apply.merge_history(
            yandex, brave, tmp_path / "backup", apply=True, allowlist=allow
        )
    assert (brave / "History").read_bytes() == before
    assert not (tmp_path / "backup").exists()


def test_check_history_refuses_when_browser_open(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    import os

    os.symlink(f"host-{os.getpid()}", brave.parent / "SingletonLock")
    with pytest.raises(BrowserBusyError):
        history_apply.check_history(yandex, brave)


def test_merge_stops_on_disk_full_before_copy(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    before = (brave / "History").read_bytes()
    with pytest.raises(OSError):
        history_apply.merge_history(
            yandex, brave, tmp_path / "backup", apply=True, allowlist=allow,
            fail_at="before_copy",
        )
    assert (brave / "History").read_bytes() == before


def test_rollback_restores_after_incomplete_merge(tmp_path: Path, monkeypatch) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    original = (brave / "History").read_bytes()
    with pytest.raises(OSError):
        history_apply.merge_history(
            yandex, brave, tmp_path / "backup", apply=True, allowlist=allow,
            fail_at="after_replace",
        )
    # Снимок остался: предыдущее слияние восстановило файлы, но state-файл
    # уже очищен восстановлением, поэтому повторная запись разрешена.
    report = history_apply.merge_history(
        yandex, brave, tmp_path / "backup2", apply=True, allowlist=allow
    )
    assert report["status"] == "merged"


def test_rollback_requires_explicit_consent_for_completed(tmp_path: Path) -> None:
    brave = make_profile(tmp_path / "Brave")
    make_history(brave / "History", urls=[], visits=[])
    with pytest.raises(TransferError) as exc:
        history_apply.rollback_history(brave, tmp_path / "backup")
    assert "--force" in str(exc.value)


def test_rollback_rejects_wrong_backup_dir(tmp_path: Path) -> None:
    brave = make_profile(tmp_path / "Brave")
    make_history(brave / "History", urls=[], visits=[])
    backup.write_state(brave, {"phase": "replacing", "backup": "/somewhere/else"})
    with pytest.raises(TransferError) as exc:
        history_apply.rollback_history(brave, tmp_path / "other")
    assert "не совпадает" in str(exc.value)


def test_rollback_history_restores_snapshot(tmp_path: Path) -> None:
    brave = make_profile(tmp_path / "Brave")
    make_history(brave / "History", urls=[], visits=[])
    original = (brave / "History").read_bytes()
    backup_dir = tmp_path / "backup"
    backup.snapshot(brave, backup_dir)
    (brave / "History").write_bytes(b"damaged")
    backup.write_state(brave, {"phase": "replacing", "backup": str(backup_dir)})
    report = history_apply.rollback_history(brave, backup_dir)
    assert report["status"] == "rolled_back"
    assert report["files_changed"] is True
    assert "History" in report["restored"]
    assert (brave / "History").read_bytes() == original
    assert backup.read_state(brave) is None


def test_restore_after_completed_merge_returns_snapshot(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    original = (brave / "History").read_bytes()
    history_apply.merge_history(
        yandex, brave, tmp_path / "backup", apply=True, allowlist=allow
    )
    assert (brave / "History").read_bytes() != original
    report = history_apply.rollback_history(
        brave, tmp_path / "backup", allow_completed=True
    )
    assert report["status"] == "rolled_back"
    assert report["files_changed"] is True
    assert "History" in report["restored"]
    assert report["warning"] and "потеряны" in report["warning"]
    assert (brave / "History").read_bytes() == original


def test_restore_corrupt_completed_copy_changes_nothing(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    history_apply.merge_history(
        yandex, brave, tmp_path / "backup", apply=True, allowlist=allow
    )
    merged = (brave / "History").read_bytes()
    copy = tmp_path / "backup" / "original" / "History"
    copy.write_bytes(copy.read_bytes() + b"corruption")
    with pytest.raises(TransferError):
        history_apply.rollback_history(brave, tmp_path / "backup", allow_completed=True)
    assert (brave / "History").read_bytes() == merged


def test_restore_interrupted_mid_replace_rolls_back(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    history_apply.merge_history(
        yandex, brave, tmp_path / "backup", apply=True, allowlist=allow
    )
    merged = (brave / "History").read_bytes()
    with pytest.raises(TransferError) as exc:
        history_apply.rollback_history(
            brave, tmp_path / "backup", allow_completed=True, fail_at="mid_replace"
        )
    assert "прервано" in str(exc.value)
    assert (brave / "History").read_bytes() == merged
    assert not (tmp_path / "backup" / "pre-restore").exists()


def test_restore_refuses_when_browser_open(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    history_apply.merge_history(
        yandex, brave, tmp_path / "backup", apply=True, allowlist=allow
    )
    merged = (brave / "History").read_bytes()
    import os

    os.symlink(f"host-{os.getpid()}", brave.parent / "SingletonLock")
    with pytest.raises(BrowserBusyError):
        history_apply.rollback_history(brave, tmp_path / "backup", allow_completed=True)
    assert (brave / "History").read_bytes() == merged


def test_restore_refuses_backup_of_other_profile(tmp_path: Path) -> None:
    brave_a = make_profile(tmp_path / "BraveA")
    brave_b = make_profile(tmp_path / "BraveB")
    make_history(brave_a / "History", urls=[(1, "https://a.test/", "A", 100)], visits=[(1, 1, 100, 0, 5)])
    make_history(brave_b / "History", urls=[(1, "https://b.test/", "B", 200)], visits=[(1, 1, 200, 0, 5)])
    backup_dir = tmp_path / "backup"
    backup.snapshot(brave_a, backup_dir)
    before_b = (brave_b / "History").read_bytes()
    with pytest.raises(TransferError) as exc:
        history_apply.rollback_history(brave_b, backup_dir, allow_completed=True)
    assert "другого профиля" in str(exc.value)
    assert (brave_b / "History").read_bytes() == before_b
    assert not (backup_dir / "pre-restore").exists()


def test_restore_refuses_backup_of_other_profile_after_merge(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    other = make_profile(tmp_path / "Other", "Default")
    make_history(other / "History", urls=[], visits=[])
    allow = _allowlist(yandex / "History", brave / "History")
    history_apply.merge_history(
        yandex, brave, tmp_path / "backup", apply=True, allowlist=allow
    )
    before_other = (other / "History").read_bytes()
    with pytest.raises(TransferError) as exc:
        history_apply.rollback_history(other, tmp_path / "backup", allow_completed=True)
    assert "другого профиля" in str(exc.value)
    assert (other / "History").read_bytes() == before_other


def test_fingerprint_rejects_broken_history(tmp_path: Path) -> None:
    broken = tmp_path / "History"
    broken.write_bytes(b"not sqlite")
    with pytest.raises(TransferError) as exc:
        history.fingerprint(broken)
    assert "History" in str(exc.value)


def test_merge_refuses_when_source_browser_is_open(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    import os

    os.symlink(f"host-{os.getpid()}", yandex.parent / "SingletonLock")
    before = (brave / "History").read_bytes()
    with pytest.raises(BrowserBusyError):
        history_apply.merge_history(
            yandex, brave, tmp_path / "backup", apply=True, allowlist=allow
        )
    assert (brave / "History").read_bytes() == before


def test_fingerprint_distinguishes_column_types_and_versions(tmp_path: Path) -> None:
    """Схемы с одинаковыми именами столбцов, но разными типами/версиями различаются."""
    base = tmp_path / "base"
    other = tmp_path / "other"
    make_profile(base, "Default")
    make_profile(other, "Default")
    make_history(base / "History", urls=[(1, "https://a.test/", "A", 100)], visits=[(1, 1, 100, 0, 10)])
    make_history(other / "History", urls=[(1, "https://a.test/", "A", 100)], visits=[(1, 1, 100, 0, 10)])
    base_fp = history._public_fingerprint(history.fingerprint(base / "History"))
    other_fp = history._public_fingerprint(history.fingerprint(other / "History"))
    assert base_fp == other_fp  # одинаковые схемы совпадают

    # другая PRAGMA user_version
    conn = sqlite3.connect(other / "History")
    conn.execute("PRAGMA user_version=7")
    conn.commit()
    conn.close()
    changed = history._public_fingerprint(history.fingerprint(other / "History"))
    assert changed != base_fp

    # другой тип столбца visits при тех же именах
    typed = tmp_path / "typed"
    make_profile(typed, "Default")
    conn = sqlite3.connect(typed / "History")
    conn.executescript(
        """
        CREATE TABLE urls (id INTEGER PRIMARY KEY, url LONGVARCHAR, title LONGVARCHAR,
            visit_count INTEGER DEFAULT 0 NOT NULL, typed_count INTEGER DEFAULT 0 NOT NULL,
            last_visit_time INTEGER NOT NULL, hidden INTEGER DEFAULT 0 NOT NULL);
        CREATE TABLE visits (id INTEGER PRIMARY KEY, url INTEGER NOT NULL, visit_time TEXT NOT NULL,
            from_visit INTEGER, transition INTEGER DEFAULT 0 NOT NULL, segment_id INTEGER,
            visit_duration INTEGER DEFAULT 0 NOT NULL,
            incremented_omnibox_typed_score INTEGER DEFAULT 0 NOT NULL, opener_visit INTEGER);
        CREATE TABLE meta (key LONGVARCHAR NOT NULL UNIQUE PRIMARY KEY, value LONGVARCHAR);
        INSERT INTO meta VALUES ('version', '1');
        """
    )
    conn.commit()
    conn.close()
    typed_fp = history._public_fingerprint(history.fingerprint(typed / "History"))
    assert typed_fp != base_fp


def test_public_fingerprint_pair_requires_evidence(tmp_path: Path) -> None:
    """Совпадение отпечатков без evidence_id не разрешает пару."""
    src, dst = _build_pair(tmp_path)
    source_fp = history.fingerprint(src / "History")
    target_fp = history.fingerprint(dst / "History")
    no_evidence = ({"source": history._public_fingerprint(source_fp), "target": history._public_fingerprint(target_fp), "evidence_id": ""},)
    assert history.pair_allowed(source_fp, target_fp, no_evidence) is False
    assert not (tmp_path / "backup").exists()
def test_merge_refuses_existing_work_dir_and_keeps_contents(tmp_path: Path) -> None:
    """Существующий .y2b-work не удаляется: посторонние файлы сохраняются."""
    yandex, brave = _build_pair(tmp_path)
    allow = _allowlist(yandex / "History", brave / "History")
    work = brave / ".y2b-work"
    work.mkdir()
    note = work / "чужой-файл.txt"
    note.write_text("не удалять", encoding="utf-8")
    before = (brave / "History").read_bytes()
    with pytest.raises(TransferError):
        history_apply.merge_history(
            yandex, brave, tmp_path / "backup", apply=True, allowlist=allow
        )
    assert note.read_text(encoding="utf-8") == "не удалять"
    assert (brave / "History").read_bytes() == before


def test_rollback_refuses_broken_state(tmp_path: Path) -> None:
    yandex, brave = _build_pair(tmp_path)
    backup_dir = tmp_path / "backup"
    allow = _allowlist(yandex / "History", brave / "History")
    history_apply.merge_history(yandex, brave, backup_dir, apply=True, allowlist=allow)
    (brave / backup.STATE_NAME).write_text("{broken", encoding="utf-8")
    before = (brave / "History").read_bytes()
    with pytest.raises(TransferError):
        history_apply.rollback_history(brave, backup_dir, allow_completed=True)
    assert (brave / "History").read_bytes() == before