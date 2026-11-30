"""Решение о записи истории: проверка схемы, снимок, замена, откат."""

from __future__ import annotations

import os
import shutil
import sqlite3
from pathlib import Path

from y2b import backup
from y2b.errors import CancelledError, TransferError, UnverifiedHistoryError
from y2b.history import VERIFIED_HISTORY_PAIRS, _dedup_fields, fingerprint, pair_allowed
from y2b.history_merge import merge_into
from y2b.process_guard import ensure_idle


def check_history(source_profile: Path, target_profile: Path, allowlist=None) -> dict:
    source = source_profile / "History"
    target = target_profile / "History"
    for label, path in (("источнике", source), ("Brave", target)):
        if not path.is_file():
            raise TransferError(f"Файл History не найден в {label}: {path}")
    # Открытые браузеры могут держать WAL: сверка схем была бы недостоверной.
    ensure_idle(source_profile)
    ensure_idle(target_profile)
    source_fp = fingerprint(source)
    target_fp = fingerprint(target)
    if not source_fp["integrity_ok"] or not target_fp["integrity_ok"]:
        raise TransferError("Проверка целостности истории не пройдена. Файлы не изменялись.")
    chosen = VERIFIED_HISTORY_PAIRS if allowlist is None else allowlist
    allowed = pair_allowed(source_fp, target_fp, chosen)
    return {
        "status": "allowed" if allowed else "unverified",
        "requirement_done": False,
        "source": _brief(source_fp),
        "target": _brief(target_fp),
        "files_changed": False,
    }


def _brief(fp: dict) -> dict:
    return {
        "meta_version": fp["meta_version"],
        "url_column_count": len(fp["urls_columns"]),
        "visit_column_count": len(fp["visits_columns"]),
        "visit_columns": fp["visits_columns"],
    }
def merge_history(
    source_profile: Path,
    target_profile: Path,
    backup_dir: Path,
    *,
    apply: bool,
    allowlist=None,
    fail_at: str | None = None,
    free_bytes=None,
) -> dict:
    if apply:
        # Источник тоже мог быть открыт в браузере: отказываем до любых изменений.
        ensure_idle(source_profile)
    state = backup.state_status(target_profile)
    if state == "broken":
        raise TransferError(
            "Файл состояния прошлой записи истории повреждён или недоступен. "
            "Неясно, завершилась ли запись. Запись и обычный откат запрещены до ручной проверки. "
            "Сейчас файлы не изменялись."
        )
    if state == "ok":
        raise TransferError(
            "Прошлая запись истории не завершена. Сначала выполните rollback. Сейчас файлы не изменялись."
        )
    work = target_profile / ".y2b-work"
    if work.exists():
        raise TransferError(
            f"Найден рабочий каталог прошлой операции: {work}. "
            "Посторонние файлы не удаляются. Проверьте содержимое вручную и уберите каталог "
            "или выполните откат к резервной копии. Сейчас файлы не изменялись."
        )
    report = check_history(source_profile, target_profile, allowlist)
    if not apply or report["status"] != "allowed":
        if apply and report["status"] != "allowed":
            src = report["source"]
            dst = report["target"]
            raise UnverifiedHistoryError(
                "Объединение истории остановлено: нет подтверждённой проверки на реальном Brave. "
                f"Источник meta={src['meta_version']}, столбцов visits={src['visit_column_count']}; "
                f"Brave meta={dst['meta_version']}, столбцов visits={dst['visit_column_count']}. "
                "Файлы не изменялись. Требование истории не выполнено."
            )
        report["status"] = "dry_run" if report["status"] == "allowed" else "unverified"
        return report
    note = ensure_idle(target_profile)
    _need_space(target_profile, source_profile, free_bytes)
    if backup_dir.exists():
        raise TransferError(f"Каталог резервной копии уже существует: {backup_dir}")
    backup.snapshot(target_profile, backup_dir)
    work = target_profile / ".y2b-work"
    work_created = False
    phase = "backed_up"
    try:
        if fail_at == "before_copy":
            raise OSError(28, "No space left on device")
        _prepare_work(target_profile, work)
        work_created = True
        fields = _dedup_fields(
            fingerprint(source_profile / "History"),
            fingerprint(target_profile / "History"),
        )
        counts = merge_into(work, source_profile / "History", fields=fields)
        backup.write_state(target_profile, {"phase": "replacing", "backup": str(backup_dir)})
        phase = "wal_moved"
        _move_sidecars(target_profile, backup_dir)
        if fail_at == "before_replace":
            raise CancelledError("Прервано до замены файла истории. Выполняется откат.")
        os.replace(work / "History", target_profile / "History")
        os.chmod(target_profile / "History", 0o600)
        phase = "replaced"
        if fail_at == "after_replace":
            raise OSError(28, "No space left on device")
        if work_created:
            shutil.rmtree(work, ignore_errors=True)
        backup.clear_state(target_profile)
        counts["status"] = "merged"
        counts["requirement_done"] = False
        counts["backup"] = str(backup_dir)
        counts["browser_note"] = note
        counts["files_changed"] = True
        return counts
    except sqlite3.Error as exc:
        if phase in {"wal_moved", "replaced"}:
            backup.restore_snapshot(target_profile, backup_dir)
        if work_created:
            shutil.rmtree(work, ignore_errors=True)
        raise TransferError(
            "SQLite не смог объединить историю. Замена отменена, снимок сохранён."
        ) from exc
    except Exception:
        if phase in {"wal_moved", "replaced"}:
            backup.restore_snapshot(target_profile, backup_dir)
        if work_created:
            shutil.rmtree(work, ignore_errors=True)
        raise


def rollback_history(
    target_profile: Path,
    backup_dir: Path,
    *,
    allow_completed: bool = False,
    fail_at: str | None = None,
) -> dict:
    """Возвращает историю из выбранной копии: после сбоя или после успешного переноса.

    Копия проверяется целиком до любых изменений. Для копии завершённого переноса
    нужен явный allow_completed: изменения Brave после снимка будут потеряны.
    """
    state = backup.state_status(target_profile)
    if state == "broken":
        raise TransferError(
            "Файл состояния прошлой записи повреждён или недоступен. "
            "Неясно, завершилась ли запись и какой снимок является последним. "
            "Обычный откат запрещён до ручной проверки; файлы не изменялись."
        )
    completed = state == "absent"
    if completed and not allow_completed:
        raise TransferError(
            "Незавершённой записи нет. Чтобы вернуть историю к завершённой резервной копии, "
            "повторите с --force: изменения Brave после переноса будут потеряны."
        )
    if not completed:
        stored = backup.read_state(target_profile) or {}
        recorded = stored.get("backup")
        if recorded and str(backup_dir) != recorded:
            raise TransferError(
                f"Каталог копии не совпадает с записанным в состоянии: {recorded}. "
                "Укажите тот же каталог, что и при записи."
            )
    snapshot = backup.verify_snapshot(backup_dir, expected_profile=target_profile)
    ensure_idle(target_profile)
    restored = backup.restore_snapshot(
        target_profile, backup_dir, verified=True, fail_at=fail_at
    )
    backup.clear_state(target_profile)
    warning = None
    if completed:
        warning = (
            "История Brave могла измениться после снимка. Восстановление вернуло её "
            f"к состоянию {snapshot.get('created') or 'выбранной копии'}; "
            "новые посещения после переноса потеряны."
        )
    return {
        "status": "rolled_back",
        "requirement_done": False,
        "files_changed": True,
        "restored": restored["restored"],
        "removed": restored.get("removed", []),
        "backup": str(backup_dir),
        "profile": snapshot.get("profile"),
        "snapshot_created": snapshot.get("created"),
        "warning": warning,
    }


def _prepare_work(profile: Path, work: Path) -> None:
    """Создаёт пустой рабочий каталог. Существующий каталог не трогаем (см. merge_history)."""
    if work.exists():
        raise TransferError(
            f"Рабочий каталог уже существует: {work}. Содержимое не удаляется."
        )
    work.mkdir()
    os.chmod(work, 0o700)
    for name in backup.HISTORY_FILENAMES:
        source = profile / name
        if source.is_file() and not source.is_symlink():
            shutil.copy2(source, work / name)
    conn = sqlite3.connect(work / "History")
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.commit()
    finally:
        conn.close()
    for name in ("History-wal", "History-shm", "History-journal"):
        sidecar = work / name
        if sidecar.exists() and not sidecar.is_symlink():
            sidecar.unlink()


def _move_sidecars(profile: Path, backup_dir: Path) -> None:
    aside = backup_dir / "aside"
    aside.mkdir(exist_ok=True)
    for name in ("History-wal", "History-shm", "History-journal"):
        path = profile / name
        if path.is_symlink():
            raise TransferError(f"{name} является ссылкой. Замена остановлена.")
        if path.exists():
            os.replace(path, aside / name)


def _need_space(target: Path, source: Path, free_bytes) -> None:
    needed = 0
    for folder in (target, source):
        for name in backup.HISTORY_FILENAMES:
            path = folder / name
            if path.is_file():
                needed += path.stat().st_size
    needed = needed * 4 + 50 * 1024 * 1024
    free = free_bytes(target) if free_bytes else shutil.disk_usage(target).free
    if free < needed:
        raise TransferError("Недостаточно свободного места. Файлы не изменялись.")

