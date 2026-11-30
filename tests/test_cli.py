"""CLI: smoke-проверки подкоманд на синтетических профилях."""

from __future__ import annotations

import json
from pathlib import Path

from y2b.cli import main
from conftest import make_history, make_profile


def test_cli_status_reports_missing_dirs(capsys, tmp_path: Path) -> None:
    assert main(["status"]) == 0
    out = capsys.readouterr().out
    assert "Яндекс.Браузер" in out


def test_cli_bookmarks_and_passwords(tmp_path: Path, capsys) -> None:
    profile = make_profile(tmp_path / "Yandex")
    (profile / "Bookmarks").write_text(
        json.dumps(
            {
                "roots": {
                    "bookmark_bar": {
                        "type": "folder",
                        "name": "Корень",
                        "children": [
                            {"type": "url", "name": "A", "url": "https://a.test/"}
                        ],
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    html_out = tmp_path / "bookmarks.html"
    assert main(["bookmarks", "--source", str(profile), "--output", str(html_out)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["urls"] == 1

    csv_in = tmp_path / "in.csv"
    csv_in.write_text("url,password\nhttps://a.test,p\n", encoding="utf-8")
    csv_out = tmp_path / "out.csv"
    assert main(["passwords", "--source", str(csv_in), "--output", str(csv_out)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["rows_out"] == 1


def test_cli_history_check_on_synthetic_pair(tmp_path: Path, capsys) -> None:
    yandex = make_profile(tmp_path / "Yandex")
    brave = make_profile(tmp_path / "Brave")
    make_history(
        yandex / "History",
        urls=[(1, "https://a.test/", "A", 100)],
        visits=[(1, 1, 100, 0, 5)],
    )
    make_history(brave / "History", urls=[], visits=[])
    assert main(["history-check", "--source", str(yandex), "--brave", str(brave)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "unverified"
    assert report["files_changed"] is False


def test_cli_merge_refuses_without_apply(tmp_path: Path, capsys) -> None:
    yandex = make_profile(tmp_path / "Yandex")
    brave = make_profile(tmp_path / "Brave")
    make_history(yandex / "History", urls=[], visits=[])
    make_history(brave / "History", urls=[], visits=[])
    assert (
        main(
            [
                "history-merge",
                "--source", str(yandex),
                "--brave", str(brave),
                "--backup-dir", str(tmp_path / "backup"),
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["files_changed"] is False


def test_rollback_reports_error_when_no_state(tmp_path: Path, capsys) -> None:
    brave = make_profile(tmp_path / "Brave")
    make_history(brave / "History", urls=[], visits=[])
    assert (
        main(["rollback", "--brave", str(brave), "--backup-dir", str(tmp_path / "backup")]) == 1
    )
    assert "Ошибка" in capsys.readouterr().err


def test_cli_broken_history_reports_error(tmp_path: Path, capsys) -> None:
    yandex = make_profile(tmp_path / "Yandex")
    brave = make_profile(tmp_path / "Brave")
    (yandex / "History").write_bytes(b"not sqlite")
    make_history(brave / "History", urls=[], visits=[])
    assert main(["history-check", "--source", str(yandex), "--brave", str(brave)]) == 1
    captured = capsys.readouterr()
    assert "Ошибка" in captured.err
    assert "Traceback" not in captured.err


def test_cli_rollback_success(tmp_path: Path, capsys) -> None:
    brave = make_profile(tmp_path / "Brave")
    make_history(brave / "History", urls=[], visits=[])
    original = (brave / "History").read_bytes()
    backup_dir = tmp_path / "backup"
    from y2b import backup

    backup.snapshot(brave, backup_dir)
    (brave / "History").write_bytes(b"damaged")
    backup.write_state(brave, {"phase": "replacing", "backup": str(backup_dir)})
    assert main(["rollback", "--brave", str(brave), "--backup-dir", str(backup_dir)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "rolled_back"
    assert (brave / "History").read_bytes() == original


def test_cli_rollback_requires_force_for_completed(tmp_path: Path, capsys) -> None:
    brave = make_profile(tmp_path / "Brave")
    make_history(brave / "History", urls=[], visits=[])
    original = (brave / "History").read_bytes()
    backup_dir = tmp_path / "backup"
    from y2b import backup

    backup.snapshot(brave, backup_dir)
    (brave / "History").write_bytes(b"changed after transfer")
    assert main(["rollback", "--brave", str(brave), "--backup-dir", str(backup_dir)]) == 1
    assert "--force" in capsys.readouterr().err
    assert main(
        ["rollback", "--brave", str(brave), "--backup-dir", str(backup_dir), "--force"]
    ) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "rolled_back"
    assert report["warning"]
    assert (brave / "History").read_bytes() == original


def test_cli_error_is_reported_not_raised(tmp_path: Path, capsys) -> None:
    assert main(["bookmarks", "--source", str(tmp_path / "none"), "--output", str(tmp_path / "o.html")]) == 1
    assert "Ошибка" in capsys.readouterr().err