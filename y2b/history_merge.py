"""Объединение истории в рабочей копии. Меняет только файлы внутри work-каталога."""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from y2b.errors import TransferError
from y2b.history import (
    FORCE_VISIT,
    _columns,
    _connect,
    _insert,
    _plan,
    _rows,
    _url_of,
)


def _multiset(conn: sqlite3.Connection, fields: list[str]) -> Counter:
    selected = ", ".join(["u.url"] + [f"v.{name}" for name in fields])
    counter: Counter = Counter()
    for row in conn.execute(f"SELECT {selected} FROM visits v JOIN urls u ON u.id = v.url"):
        counter[tuple(row)] += 1
    return counter


def merge_into(
    work: Path,
    source: Path,
    *,
    fields: list[str] | None = None,
) -> dict:
    """Вставляет историю из source в рабочую копию work/History.

    work — каталог с копией файлов истории целевого профиля.
    source — файл History источника (читается только).
    """
    src = _connect(source, readonly=True)
    dst = _connect(work / "History", readonly=False)
    try:
        if fields is None:
            fields = ["visit_time"]
        before = _multiset(dst, fields)
        source_counts = _multiset(src, fields)
        src_urls = _rows(src, "SELECT * FROM urls ORDER BY id")
        url_to_target = {row["url"]: row for row in _rows(dst, "SELECT id, url, typed_count FROM urls")}
        old_url = {}
        inserted_urls = 0
        for row in src_urls:
            if not row.get("url"):
                continue
            known = url_to_target.get(row["url"])
            if known:
                old_url[row["id"]] = known["id"]
                continue
            new_id = _insert(dst, "urls", {
                "url": row["url"],
                "title": row.get("title") or "",
                "visit_count": 0,
                "typed_count": 0,
                "last_visit_time": row.get("last_visit_time") or 0,
                "hidden": row.get("hidden") or 0,
            })
            old_url[row["id"]] = new_id
            url_to_target[row["url"]] = {"id": new_id, "url": row["url"], "typed_count": 0}
            inserted_urls += 1
        return _visits(
            src, dst, fields, before, source_counts, old_url, url_to_target, inserted_urls
        )
    except Exception:
        dst.rollback()
        raise
    finally:
        src.close()
        dst.close()


def _visits(src, dst, fields, before, source_counts, old_url, url_to_target, inserted_urls) -> dict:
    plan = _plan([item["name"] for item in _columns(src, "visits")], _columns(dst, "visits"))
    pools = defaultdict(list)
    selected = ", ".join(["v.id", "u.url"] + [f"v.{name}" for name in fields])
    for row in dst.execute(f"SELECT {selected} FROM visits v JOIN urls u ON u.id = v.url ORDER BY v.id"):
        pools[tuple(row[1:])].append(int(row[0]))
    old_visit = {}
    pending = []
    inserted = skipped = skipped_empty = 0
    touched = defaultdict(int)
    added_typed = defaultdict(int)
    for visit in _rows(src, "SELECT * FROM visits ORDER BY id"):
        target_url = old_url.get(visit.get("url"))
        if target_url is None:
            skipped_empty += 1
            continue
        key = tuple([_url_of(url_to_target, target_url)] + [visit.get(name) or 0 for name in fields])
        pool = pools.get(key) or []
        if pool:
            old_visit[visit["id"]] = pool.pop(0)
            skipped += 1
            continue
        values = {}
        for name in plan:
            if name == "url":
                values[name] = target_url
            elif name in FORCE_VISIT:
                values[name] = FORCE_VISIT[name]
            else:
                values[name] = visit.get(name)
        new_id = _insert(dst, "visits", values)
        old_visit[visit["id"]] = new_id
        pending.append((new_id, visit.get("from_visit") or 0, visit.get("opener_visit") or 0))
        inserted += 1
        touched[target_url] += 1
        if (int(visit.get("transition") or 0) & 255) == 1:
            added_typed[target_url] += 1
    _relink(dst, plan, pending, old_visit)
    _counters(dst, touched, added_typed)
    after = _multiset(dst, fields)
    expected = dict(before)
    for key, count in source_counts.items():
        expected[key] = max(expected.get(key, 0), count)
    if dict(after) != expected:
        raise TransferError("Проверка набора посещений не сошлась. Замена профиля отменена.")
    integrity = dst.execute("PRAGMA integrity_check").fetchone()
    if not integrity or integrity[0] != "ok":
        raise TransferError("Проверка целостности копии не пройдена. Замена профиля отменена.")
    dst.commit()
    return {
        "inserted_visits": inserted,
        "skipped_duplicates": skipped,
        "skipped_empty_url": skipped_empty,
        "inserted_urls": inserted_urls,
        "urls_updated": len(touched),
    }


def _relink(dst, plan, pending, old_visit) -> None:
    for new_id, from_visit, opener in pending:
        sets, args = [], []
        if "from_visit" in plan:
            sets.append("from_visit=?")
            args.append(old_visit.get(from_visit, 0) if from_visit else 0)
        if "opener_visit" in plan:
            sets.append("opener_visit=?")
            args.append(old_visit.get(opener, 0) if opener else 0)
        if sets:
            args.append(new_id)
            dst.execute(f"UPDATE visits SET {', '.join(sets)} WHERE id=?", args)


def _counters(dst, touched, added_typed) -> None:
    for url_id, added in touched.items():
        count, typed, last = dst.execute(
            "SELECT visit_count, typed_count, last_visit_time FROM urls WHERE id=?",
            (url_id,),
        ).fetchone()
        maximum = dst.execute("SELECT MAX(visit_time) FROM visits WHERE url=?", (url_id,)).fetchone()[0]
        dst.execute(
            "UPDATE urls SET visit_count=?, typed_count=?, last_visit_time=? WHERE id=?",
            (int(count or 0) + added, int(typed or 0) + added_typed[url_id], maximum if maximum is not None else last, url_id),
        )
