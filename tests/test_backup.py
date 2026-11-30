"""Резервные копии: снимок, восстановление, состояние."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from y2b import backup
from y2b.errors import TransferError


def _file(path: Path, size: int = 64) -> Path:
    path.write_bytes(os.urandom(size))
    return path


def test_snapshot_and_restore_roundtrip(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    history = _file(profile / "History")
    wal = _file(profile / "History-wal")
    digest = backup.sha256_file(history)
    wal_digest = backup.sha256_file(wal)
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    assert stat.S_IMODE((backup_dir / "manifest.json").stat().st_mode) == 0o600
    history.write_bytes(b"corrupted during apply")
    os.remove(wal)
    restored = backup.restore_snapshot(profile, backup_dir)
    assert sorted(restored["restored"]) == ["History", "History-wal"]
    assert backup.sha256_file(profile / "History") == digest
    assert backup.sha256_file(profile / "History-wal") == wal_digest
    assert stat.S_IMODE((profile / "History").stat().st_mode) == 0o600


def test_snapshot_records_missing_files(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    backup_dir = tmp_path / "backup"
    manifest = backup.snapshot(profile, backup_dir)
    assert manifest["files"]["History-wal"]["present"] is False
    assert not (backup_dir / "original" / "History-wal").exists()
    backup.restore_snapshot(profile, backup_dir)
    assert not (profile / "History-wal").exists()


def test_snapshot_rejects_symlink_history(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    os.symlink(tmp_path / "elsewhere", profile / "History")
    with pytest.raises(TransferError):
        backup.snapshot(profile, tmp_path / "backup")


def test_snapshot_detects_copy_mismatch(tmp_path: Path, monkeypatch) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    calls = {"n": 0}
    original = backup.sha256_file

    def flaky(path: Path) -> str:
        calls["n"] += 1
        if calls["n"] == 2:
            return "0" * 64
        return original(path)

    monkeypatch.setattr(backup, "sha256_file", flaky)
    with pytest.raises(TransferError):
        backup.snapshot(profile, tmp_path / "backup")


def test_restore_rejects_corrupt_backup(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["History"]["sha256"] = "0" * 64
    (backup_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, backup_dir)


def test_restore_rejects_unexpected_manifest_names(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["Bookmarks"] = manifest["files"]["History"]
    (backup_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, backup_dir)


def test_restore_rejects_corrupt_manifest_json(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    (backup_dir / "manifest.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, backup_dir)


def test_read_state_ignores_broken_json(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    (profile / backup.STATE_NAME).write_text("{broken", encoding="utf-8")
    assert backup.read_state(profile) is None


def test_snapshot_reports_verified_files(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    _file(profile / "History-wal")
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    report = backup.verify_snapshot(backup_dir)
    assert {item["name"] for item in report["files"] if item["present"]} == {
        "History",
        "History-wal",
    }
    assert report["created"]


def test_restore_undo_failure_keeps_undo_copy(tmp_path: Path, monkeypatch) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    (profile / "History").write_bytes(b"newer")
    monkeypatch.setattr(backup, "_undo_restore", lambda *args, **kwargs: ["History"])
    with pytest.raises(TransferError) as exc:
        backup.restore_snapshot(profile, backup_dir, fail_at="mid_replace")
    assert "отмена неполная" in str(exc.value)
    assert (backup_dir / "pre-restore").is_dir()


def test_restore_refuses_without_manifest(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, tmp_path / "backup")


def test_restore_refuses_after_verify(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    original = (profile / "History").read_bytes()
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, backup_dir, fail_at="after_verify")
    assert (profile / "History").read_bytes() == original


def test_verify_snapshot_checks_profile(tmp_path: Path) -> None:
    first = tmp_path / "First"
    second = tmp_path / "Second"
    for folder in (first, second):
        folder.mkdir()
        _file(folder / "History")
    backup_dir = tmp_path / "backup"
    backup.snapshot(first, backup_dir)
    assert backup.verify_snapshot(backup_dir, expected_profile=first)["profile"]
    with pytest.raises(TransferError) as exc:
        backup.verify_snapshot(backup_dir, expected_profile=second)
    assert "другого профиля" in str(exc.value)


def test_restore_refuses_manifest_without_profile(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    _file(profile / "History")
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest.pop("profile")
    (backup_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, backup_dir)


def test_state_roundtrip(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    assert backup.read_state(profile) is None
    backup.write_state(profile, {"phase": "replacing"})
    assert backup.read_state(profile) == {"phase": "replacing"}
    backup.clear_state(profile)
    assert backup.read_state(profile) is None


def test_restore_refuses_empty_facts_and_keeps_history(tmp_path: Path) -> None:
    """Пустой объект вместо сведений о файле блокирует восстановление (P0-манифест)."""
    profile = tmp_path / "Default"
    profile.mkdir()
    original = _file(profile / "History")
    before = original.read_bytes()
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["History"] = {}
    (backup_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, backup_dir)
    assert original.read_bytes() == before


def test_restore_refuses_manifest_without_history(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    original = _file(profile / "History")
    before = original.read_bytes()
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    del manifest["files"]["History"]
    (backup_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, backup_dir)
    assert original.read_bytes() == before


def test_restore_refuses_bad_present_type_and_missing_checksum(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    original = _file(profile / "History")
    before = original.read_bytes()
    backup_dir = tmp_path / "backup"
    backup.snapshot(profile, backup_dir)
    base = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
    bad_present = dict(base)
    bad_present["files"] = {"History": {"present": "yes"}}
    (backup_dir / "manifest.json").write_text(json.dumps(bad_present), encoding="utf-8")
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, backup_dir)
    no_checksum = dict(base)
    no_checksum["files"] = {"History": {"present": True, "bytes": 64}}
    (backup_dir / "manifest.json").write_text(json.dumps(no_checksum), encoding="utf-8")
    with pytest.raises(TransferError):
        backup.restore_snapshot(profile, backup_dir)
    assert original.read_bytes() == before


def test_state_status_distinguishes_broken(tmp_path: Path) -> None:
    profile = tmp_path / "Default"
    profile.mkdir()
    assert backup.state_status(profile) == "absent"
    (profile / backup.STATE_NAME).write_text("{broken", encoding="utf-8")
    assert backup.state_status(profile) == "broken"
    (profile / backup.STATE_NAME).write_text("", encoding="utf-8")
    assert backup.state_status(profile) == "broken"
    (profile / backup.STATE_NAME).write_text("[1, 2]", encoding="utf-8")
    assert backup.state_status(profile) == "broken"
    (profile / backup.STATE_NAME).write_text('{"phase": "replacing"}', encoding="utf-8")
    assert backup.state_status(profile) == "ok"
