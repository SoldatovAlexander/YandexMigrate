"""Объединение истории Chromium. Запись закрыта пустым списком проверенных пар.

Посещения копируются с исходными метками времени. Текущее время не подставляется.
Источник не изменяется. При сбое после начала замены выполняется откат снимка.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from pathlib import Path

from y2b.errors import TransferError, UnverifiedHistoryError

# Пусто, пока нет проверки на реальных Яндекс.Браузере и Brave.
# Элемент: {"source": fingerprint, "target": fingerprint, "evidence_id": "EV-..."}.
VERIFIED_HISTORY_PAIRS: tuple[dict, ...] = ()

FORCE_VISIT = {
    "from_visit": 0,
    "opener_visit": 0,
    "originator_cache_guid": "",
    "originator_visit_id": 0,
    "originator_from_visit": 0,
    "originator_opener_visit": 0,
    "is_known_to_sync": 0,
    "visited_link_id": 0,
    "segment_id": 0,
}


def _connect(path: Path, *, readonly: bool) -> sqlite3.Connection:
    if path.is_symlink():
        raise TransferError(f"{path.name} является ссылкой. Операция остановлена.")
    if readonly:
        uri = path.resolve().as_uri() + "?mode=ro"
        try:
            return sqlite3.connect(uri, uri=True, timeout=2)
        except sqlite3.Error as exc:
            raise TransferError(
                f"{path.name} не открылся только для чтения (SQLite). Файлы не изменялись."
            ) from exc
    try:
        return sqlite3.connect(path, timeout=2)
    except sqlite3.Error as exc:
        raise TransferError(
            f"{path.name} не открылся для записи (SQLite). Файлы не изменялись."
        ) from exc


def _columns(conn: sqlite3.Connection, table: str) -> list[dict]:
    if table not in {"urls", "visits", "meta"}:
        raise TransferError("Внутренняя ошибка схемы.")
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return [
        {
            "name": row[1],
            "type": row[2] or "",
            "notnull": bool(row[3]),
            "default": row[4],
            "pk": bool(row[5]),
        }
        for row in rows
    ]


def _meta(conn: sqlite3.Connection) -> str | None:
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "meta" not in tables:
        return None
    row = conn.execute("SELECT value FROM meta WHERE key='version'").fetchone()
    return None if row is None else str(row[0])


def fingerprint(path: Path) -> dict:
    conn = _connect(path, readonly=True)
    try:
        return _fingerprint_conn(conn, path)
    except sqlite3.Error as exc:
        raise TransferError(
            f"{path.name} не похож на историю Chromium (SQLite). Файлы не изменялись."
        ) from exc
    finally:
        conn.close()


def _fingerprint_conn(conn: sqlite3.Connection, path: Path) -> dict:
    integrity = conn.execute("PRAGMA integrity_check").fetchone()
    urls = _columns(conn, "urls")
    visits = _columns(conn, "visits")
    if not urls or not visits:
        raise TransferError(f"В {path.name} нет таблиц urls и visits.")
    return {
        "meta_version": _meta(conn),
        "user_version": int(conn.execute("PRAGMA user_version").fetchone()[0]),
        "urls": urls,
        "visits": visits,
        "urls_columns": [item["name"] for item in urls],
        "visits_columns": [item["name"] for item in visits],
        "integrity_ok": bool(integrity and integrity[0] == "ok"),
    }


def _public_fingerprint(fp: dict) -> dict:
    """Контракт пары схем: имена, типы, ограничения, версии.

    Имена столбцов без типов и версий не различают фактически разные схемы.
    """
    def columns(info: list[dict]) -> list[dict]:
        return [
            {"name": item["name"], "type": item.get("type", ""), "notnull": item["notnull"], "default": item["default"], "pk": item["pk"]}
            for item in info
        ]

    return {
        "meta_version": fp["meta_version"],
        "user_version": fp["user_version"],
        "urls_columns": columns(fp["urls"]),
        "visits_columns": columns(fp["visits"]),
    }


def pair_allowed(source_fp: dict, target_fp: dict, allowlist: tuple[dict, ...]) -> bool:
    source = _public_fingerprint(source_fp)
    target = _public_fingerprint(target_fp)
    for item in allowlist:
        if item.get("source") == source and item.get("target") == target and item.get("evidence_id"):
            return True
    return False


def _rows(conn: sqlite3.Connection, sql: str) -> list[dict]:
    cursor = conn.execute(sql)
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _multiset(conn: sqlite3.Connection, fields: list[str]) -> Counter:
    selected = ", ".join(["u.url"] + [f"v.{name}" for name in fields])
    counter: Counter = Counter()
    for row in conn.execute(f"SELECT {selected} FROM visits v JOIN urls u ON u.id = v.url"):
        counter[tuple(row)] += 1
    return counter


def _plan(source_cols: list[str], target_info: list[dict]) -> list[str]:
    source = set(source_cols)
    chosen = []
    for column in target_info:
        name = column["name"]
        if name == "id":
            continue
        if name in FORCE_VISIT or name in source:
            chosen.append(name)
            continue
        if column["notnull"] and column["default"] is None and not column["pk"]:
            raise UnverifiedHistoryError(
                f"В целевой истории столбец {name} обязателен и не имеет значения по умолчанию. "
                "Запись остановлена, файлы не изменены."
            )
    for required in ("url", "visit_time"):
        if required not in chosen:
            raise UnverifiedHistoryError(
                f"В схеме нет столбца {required}. Запись остановлена, файлы не изменены."
            )
    return chosen


def _insert(conn: sqlite3.Connection, table: str, values: dict) -> int:
    names = list(values)
    marks = ",".join("?" for _ in names)
    cursor = conn.execute(
        f"INSERT INTO {table} ({','.join(names)}) VALUES ({marks})",
        [values[name] for name in names],
    )
    return int(cursor.lastrowid)


def _url_of(url_to_target: dict, target_id: int) -> str:
    for url, row in url_to_target.items():
        if row["id"] == target_id:
            return url
    raise TransferError("Внутренняя ошибка сопоставления адреса.")


def _dedup_fields(source_fp: dict, target_fp: dict) -> list[str]:
    fields = ["visit_time"]
    for name in ("transition", "visit_duration"):
        if name in source_fp["visits_columns"] and name in target_fp["visits_columns"]:
            fields.append(name)
    return fields
