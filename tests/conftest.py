"""Построение синтетических профилей Chromium. Реальные данные не используются."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

URLS_SCHEMA = """
CREATE TABLE urls (
    id INTEGER PRIMARY KEY,
    url LONGVARCHAR,
    title LONGVARCHAR,
    visit_count INTEGER DEFAULT 0 NOT NULL,
    typed_count INTEGER DEFAULT 0 NOT NULL,
    last_visit_time INTEGER NOT NULL,
    hidden INTEGER DEFAULT 0 NOT NULL
)
"""

VISITS_SCHEMA = """
CREATE TABLE visits (
    id INTEGER PRIMARY KEY,
    url INTEGER NOT NULL,
    visit_time INTEGER NOT NULL,
    from_visit INTEGER,
    transition INTEGER DEFAULT 0 NOT NULL,
    segment_id INTEGER,
    visit_duration INTEGER DEFAULT 0 NOT NULL,
    incremented_omnibox_typed_score INTEGER DEFAULT 0 NOT NULL,
    opener_visit INTEGER
)
"""

META_SCHEMA = """
CREATE TABLE meta (key LONGVARCHAR NOT NULL UNIQUE PRIMARY KEY, value LONGVARCHAR)
"""


def make_history(
    path: Path,
    *,
    urls: list[tuple[int, str, str, int]],
    visits: list[tuple[int, int, int, int, int]],
    meta_version: str = "1",
) -> Path:
    """urls: (id, url, title, last_visit_time); visits: (id, url_id, visit_time, transition, duration)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(";\n".join([URLS_SCHEMA, VISITS_SCHEMA, META_SCHEMA]))
        conn.execute("INSERT INTO meta (key, value) VALUES ('version', ?)", (meta_version,))
        for url_id, url, title, last_visit in urls:
            conn.execute(
                "INSERT INTO urls (id, url, title, visit_count, typed_count, last_visit_time, hidden)"
                " VALUES (?, ?, ?, ?, ?, ?, 0)",
                (url_id, url, title, 1, 0, last_visit),
            )
        for visit_id, url_id, visit_time, transition, duration in visits:
            conn.execute(
                "INSERT INTO visits (id, url, visit_time, from_visit, transition, segment_id,"
                " visit_duration, incremented_omnibox_typed_score, opener_visit)"
                " VALUES (?, ?, ?, NULL, ?, NULL, ?, 0, NULL)",
                (visit_id, url_id, visit_time, transition, duration),
            )
        conn.commit()
    finally:
        conn.close()
    return path


def make_profile(root: Path, name: str = "Default", *, local_state: bool = True) -> Path:
    profile = root / name
    profile.mkdir(parents=True, exist_ok=True)
    (profile / "Preferences").write_text("{}", encoding="utf-8")
    if local_state:
        (root / "Local State").write_text(
            json.dumps({"profile": {"info_cache": {name: {"name": f"Синтетика {name}"}}}}),
            encoding="utf-8",
        )
    return profile