"""Побайтовые снимки файлов истории и восстановление по манифесту."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from y2b.errors import TransferError
from y2b.permissions import restrict_private_dir, restrict_private_file

HISTORY_FILENAMES = ("History", "History-wal", "History-shm", "History-journal")
STATE_NAME = "History.y2b-state.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_facts(path: Path) -> dict:
    if path.is_symlink():
        raise TransferError(f"Файл истории является ссылкой и не копируется: {path.name}")
    if not path.exists():
        return {"present": False, "sha256": None, "bytes": 0}
    return {"present": True, "sha256": sha256_file(path), "bytes": path.stat().st_size}


def _require_private(path: Path, *, directory: bool, label: str) -> None:
    """Ограничивает доступ и требует подтверждения. Иначе операция останавливается."""
    result = restrict_private_dir(path) if directory else restrict_private_file(path)
    if not result.get("verified"):
        raise TransferError(
            f"Не удалось подтвердить ограничение доступа ({label}): "
            f"{result.get('note') or 'права не подтверждены'}. Операция остановлена."
        )


def snapshot(profile: Path, backup_dir: Path) -> dict:
    original = backup_dir / "original"
    try:
        original.mkdir(parents=True, exist_ok=False)
        _require_private(backup_dir, directory=True, label="каталог копии")
        _require_private(original, directory=True, label="каталог original")
    except TransferError:
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise
    except OSError as exc:
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise TransferError(f"Каталог копии не создан ({exc.strerror or exc.__class__.__name__}).") from exc
    files = {}
    for name in HISTORY_FILENAMES:
        source = profile / name
        facts = file_facts(source)
        files[name] = facts
        if not facts["present"]:
            continue
        target = original / name
        shutil.copy2(source, target)
        _require_private(target, directory=False, label=f"копия {name}")
        if sha256_file(target) != facts["sha256"]:
            raise TransferError(f"Копия {name} не совпала с источником. Живые файлы не изменялись.")
    manifest = {
        "created": datetime.now(timezone.utc).isoformat(),
        "profile": str(profile.resolve()),
        "files": files,
    }
    manifest_path = backup_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    _require_private(manifest_path, directory=False, label="manifest.json")
    return manifest


def _valid_sha256(value) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    return all(char in "0123456789abcdef" for char in value.lower())


def _validate_files(manifest: dict) -> None:
    """Полная проверка состава манифеста до любых изменений файлов.

    Неполный или неоднозначный манифест полностью блокирует восстановление:
    запись без признака present нельзя считать отсутствовавшим файлом.
    """
    files = manifest["files"]
    if not files:
        raise TransferError(
            "В манифесте нет сведений о файлах. Действие остановлено, живые файлы не изменялись."
        )
    if "History" not in files:
        raise TransferError(
            "В манифесте нет записи для History. Действие остановлено, живые файлы не изменялись."
        )
    for name, facts in files.items():
        if name not in HISTORY_FILENAMES:
            raise TransferError(
                f"Манифест содержит неожиданное имя файла: {name}. Действие остановлено."
            )
        if not isinstance(facts, dict):
            raise TransferError(
                f"Запись {name} в манифесте имеет неожиданный формат. Действие остановлено."
            )
        present = facts.get("present")
        if not isinstance(present, bool):
            raise TransferError(
                f"Запись {name} не содержит логического признака present. "
                "Нельзя считать файл отсутствовавшим. Действие остановлено."
            )
        if present:
            if not _valid_sha256(facts.get("sha256")):
                raise TransferError(
                    f"Запись {name} не содержит корректной контрольной суммы SHA-256. "
                    "Действие остановлено, живые файлы не изменялись."
                )
            size = facts.get("bytes")
            if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                raise TransferError(
                    f"Запись {name} содержит некорректный размер файла. Действие остановлено."
                )
        elif facts.get("sha256") is not None:
            raise TransferError(
                f"Запись {name} помечена отсутствующей, но содержит контрольную сумму. "
                "Манифест неоднозначен. Действие остановлено."
            )


def _profiles_match(recorded, target: Path) -> bool:
    if not recorded or not isinstance(recorded, str):
        return False
    rec = Path(recorded)
    try:
        if rec.exists() and target.exists() and os.path.samefile(rec, target):
            return True
    except OSError:
        pass
    try:
        return rec.resolve() == target.resolve()
    except OSError:
        return str(rec) == str(target)


def _load_manifest(backup_dir: Path, *, expected_profile: Path | None = None) -> dict:
    manifest_path = backup_dir / "manifest.json"
    if not manifest_path.is_file():
        raise TransferError(f"В резервной копии нет manifest.json: {backup_dir}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TransferError(
            "manifest.json повреждён. Действие остановлено, живые файлы не изменялись."
        ) from exc
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        raise TransferError("manifest.json имеет неожиданный формат. Действие остановлено.")
    _validate_files(manifest)
    if expected_profile is not None:
        recorded = manifest.get("profile")
        if not _profiles_match(recorded, expected_profile):
            raise TransferError(
                "Резервная копия создана для другого профиля: "
                f"{recorded or 'профиль в манифесте не указан'}. "
                f"Восстановление в {expected_profile} запрещено. "
                "Укажите каталог копии, созданный для этого профиля."
            )
    return manifest


def _verify_files(backup_dir: Path, manifest: dict) -> list[dict]:
    """Проверяет наличие и SHA-256 всех файлов копии до любых изменений."""
    original = backup_dir / "original"
    checked: list[dict] = []
    for name, facts in manifest["files"].items():
        if not facts.get("present"):
            checked.append({"name": name, "present": False})
            continue
        source = original / name
        if source.is_symlink() or not source.is_file():
            raise TransferError(f"В копии нет файла {name}. Действие остановлено.")
        if sha256_file(source) != facts.get("sha256"):
            raise TransferError(f"Файл {name} в копии повреждён. Действие остановлено.")
        checked.append({"name": name, "present": True, "bytes": source.stat().st_size})
    return checked


def verify_snapshot(backup_dir: Path, *, expected_profile: Path | None = None) -> dict:
    """Проверка копии без изменения целевого профиля."""
    manifest = _load_manifest(backup_dir, expected_profile=expected_profile)
    files = _verify_files(backup_dir, manifest)
    return {
        "created": manifest.get("created"),
        "profile": manifest.get("profile"),
        "files": files,
        "backup": str(backup_dir),
    }


def restore_snapshot(
    profile: Path,
    backup_dir: Path,
    *,
    verified: bool = False,
    fail_at: str | None = None,
) -> dict:
    """Восстанавливает снимок. Сначала проверяет всю копию, затем меняет файлы.

    При сбое посередине возвращает уже заменённые файлы к состоянию до отката.
    """
    manifest = _load_manifest(backup_dir, expected_profile=profile)
    original = backup_dir / "original"
    if not verified:
        _verify_files(backup_dir, manifest)
    if fail_at == "after_verify":
        raise TransferError("Копия проверена, запись отменена. Целевые файлы не изменялись.")
    if profile.is_symlink() or not profile.is_dir():
        raise TransferError(f"Целевой профиль недоступен: {profile}")
    undo_dir = backup_dir / "pre-restore"
    if undo_dir.exists():
        raise TransferError(
            f"Найден след прерванного восстановления: {undo_dir}. "
            "Проверьте файлы профиля вручную и удалите этот каталог перед повтором."
        )
    for name in HISTORY_FILENAMES:
        if (profile / name).is_symlink():
            raise TransferError(f"{name} является ссылкой. Восстановление остановлено.")
    present = [name for name in HISTORY_FILENAMES if (profile / name).is_file()]
    undo_dir.mkdir(parents=True, exist_ok=False)
    try:
        _require_private(undo_dir, directory=True, label="каталог отмены")
        for name in present:
            shutil.copy2(profile / name, undo_dir / name)
            _require_private(undo_dir / name, directory=False, label=f"копия для отмены {name}")
    except OSError as exc:
        shutil.rmtree(undo_dir, ignore_errors=True)
        raise TransferError(
            "Не удалось сохранить текущие файлы для отмены. Восстановление не начиналось."
        ) from exc
    except TransferError:
        shutil.rmtree(undo_dir, ignore_errors=True)
        raise

    temporary: dict[str, Path] = {}
    replaced: list[str] = []
    removed: list[str] = []
    try:
        for name, facts in manifest["files"].items():
            if not facts.get("present"):
                continue
            temp = profile / f".{name}.y2b-restore"
            shutil.copy2(original / name, temp)
            _require_private(temp, directory=False, label=f"временный файл {name}")
            temporary[name] = temp
            if sha256_file(temp) != facts.get("sha256"):
                raise TransferError(
                    f"Копия {name} не совпала при подготовке. Восстановление остановлено."
                )
        for name, temp in temporary.items():
            os.replace(temp, profile / name)
            replaced.append(name)
            if fail_at == "mid_replace" and len(replaced) == 1:
                raise OSError(28, "No space left on device")
        for name, facts in manifest["files"].items():
            if facts.get("present"):
                continue
            target = profile / name
            if target.exists():
                target.unlink()
                removed.append(name)
    except Exception as exc:
        failures = _undo_restore(profile, undo_dir, present)
        if failures:
            raise TransferError(
                "Восстановление прервано, отмена неполная: "
                + ", ".join(failures)
                + f". Копия для отмены сохранена: {undo_dir}"
            ) from exc
        shutil.rmtree(undo_dir, ignore_errors=True)
        raise TransferError(
            "Восстановление прервано. Файлы возвращены к состоянию до отката."
        ) from exc
    finally:
        for temp in temporary.values():
            if temp.exists():
                temp.unlink()
    shutil.rmtree(undo_dir, ignore_errors=True)
    state = profile / STATE_NAME
    if state.is_file() and not state.is_symlink():
        state.unlink()
    return {"restored": replaced, "removed": removed, "backup": str(backup_dir)}


def _undo_restore(profile: Path, undo_dir: Path, present: list[str]) -> list[str]:
    """Возвращает файлы профиля к состоянию до восстановления. Возвращает имена сбоев."""
    failures: list[str] = []
    for name in HISTORY_FILENAMES:
        target = profile / name
        saved = undo_dir / name
        try:
            if name in present and saved.is_file():
                temp = profile / f".{name}.y2b-undo"
                shutil.copy2(saved, temp)
                os.chmod(temp, 0o600)
                os.replace(temp, target)
            elif name not in present and target.exists() and not target.is_symlink():
                target.unlink()
        except OSError:
            failures.append(name)
    return failures


def write_state(profile: Path, payload: dict) -> None:
    path = profile / STATE_NAME
    if path.is_symlink():
        raise TransferError("Файл состояния является ссылкой. Запись остановлена.")
    temporary = profile / f".{STATE_NAME}.tmp"
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def read_state(profile: Path) -> dict | None:
    path = profile / STATE_NAME
    if not path.is_file() or path.is_symlink():
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return state if isinstance(state, dict) else None


def state_status(profile: Path) -> str:
    """Возвращает absent | ok | broken. broken не считается отсутствием операции.

    Повреждённое состояние нельзя игнорировать: неизвестно, завершилась ли
    прошлые записи истории и существует ли снимок для отката.
    """
    path = profile / STATE_NAME
    if path.is_symlink():
        return "broken"
    if not path.is_file():
        return "absent"
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return "broken"
    try:
        state = json.loads(raw)
    except json.JSONDecodeError:
        return "broken"
    return "ok" if isinstance(state, dict) and state.get("phase") else "broken"


def clear_state(profile: Path) -> None:
    path = profile / STATE_NAME
    if path.is_file() and not path.is_symlink():
        path.unlink()
