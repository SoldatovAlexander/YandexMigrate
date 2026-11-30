"""Подготовка закладок Netscape HTML. Профиль Brave не изменяется."""

from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path

from y2b.backup import sha256_file
from y2b.errors import TransferError
from y2b.paths import ensure_safe_output
from y2b.permissions import write_private_text

CHROME_EPOCH_OFFSET = 11644473600
PUBLIC_SCHEMES = {"http", "https", "ftp", "file", "about", "chrome", "edge", "brave"}
DANGEROUS_SCHEMES = {"javascript", "data", "vbscript"}
ROOT_ORDER = ("bookmark_bar", "other", "synced")


def chrome_to_unix(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        micros = int(str(value))
    except (TypeError, ValueError):
        return None
    if micros <= 0:
        return None
    return micros // 1_000_000 - CHROME_EPOCH_OFFSET


def _attr(name: str, value) -> str:
    unix = chrome_to_unix(value)
    if unix is None:
        return ""
    return f' {name}="{unix}"'


def _scheme(url: str) -> str:
    if ":" not in url:
        return ""
    return url.split(":", 1)[0].casefold()


def _render_node(node: dict, lines: list[str], depth: int, stats: Counter) -> None:
    kind = node.get("type")
    name = html.escape(str(node.get("name") or ""), quote=True)
    pad = "    " * depth
    if kind == "folder":
        stats["folders"] += 1
        lines.append(f"{pad}<DT><H3{_attr('ADD_DATE', node.get('date_added'))}{_attr('LAST_MODIFIED', node.get('date_modified'))}>{name}</H3>")
        lines.append(f"{pad}<DL><p>")
        for child in node.get("children") or []:
            if isinstance(child, dict):
                _render_node(child, lines, depth + 1, stats)
            else:
                stats["skipped_unknown"] += 1
        lines.append(f"{pad}</DL><p>")
        return
    if kind == "url":
        url = str(node.get("url") or "")
        scheme = _scheme(url)
        if scheme in DANGEROUS_SCHEMES:
            stats["skipped_dangerous"] += 1
            return
        stats["urls"] += 1
        stats["schemes:" + (scheme if scheme in PUBLIC_SCHEMES else "other")] += 1
        href = html.escape(url, quote=True)
        lines.append(f"{pad}<DT><A HREF=\"{href}\"{_attr('ADD_DATE', node.get('date_added'))}>{name}</A>")
        return
    stats["skipped_unknown"] += 1


def bookmarks_to_html(data: dict) -> tuple[str, dict]:
    roots = data.get("roots")
    if not isinstance(roots, dict):
        raise TransferError("В Bookmarks нет объекта roots. Файл не подготовлен.")
    stats: Counter = Counter()
    lines = [
        "<!DOCTYPE NETSCAPE-Bookmark-file-1>",
        '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">',
        "<TITLE>Bookmarks</TITLE>",
        "<H1>Bookmarks</H1>",
        "<DL><p>",
    ]
    names = [name for name in ROOT_ORDER if name in roots]
    names.extend(name for name in roots if name not in names)
    for name in names:
        node = roots[name]
        if isinstance(node, dict):
            _render_node(node, lines, 1, stats)
        else:
            stats["skipped_unknown"] += 1
    lines.append("</DL><p>")
    lines.append("")
    return "\n".join(lines), dict(stats)


def prepare_bookmarks(profile: Path, output: Path, *, overwrite: bool = False) -> dict:
    source = profile / "Bookmarks"
    if not source.is_file():
        raise TransferError(f"Файл закладок не найден: {source}")
    ensure_safe_output(source, output, label="HTML")
    source_digest = sha256_file(source)
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TransferError(f"Bookmarks не прочитан ({exc.__class__.__name__}). Исходный профиль не изменён.") from exc
    if not isinstance(data, dict):
        raise TransferError("Bookmarks имеет неожиданный формат. HTML не создан.")
    text, stats = bookmarks_to_html(data)
    try:
        rights = write_private_text(output, text, overwrite=overwrite)
    except FileExistsError as exc:
        raise TransferError(f"Файл уже существует: {exc}. Укажите другой путь или --force. Исходный профиль не изменён.") from exc
    except OSError as exc:
        raise TransferError(f"HTML не записан ({exc}). Исходный профиль не изменён.") from exc
    if sha256_file(source) != source_digest:
        try:
            output.unlink()
        except OSError:
            pass
        raise TransferError(
            "Исходный Bookmarks изменился во время экспорта. HTML удалён как недостоверный. "
            "Закройте браузер и повторите."
        )
    schemes = {key.split(":", 1)[1]: value for key, value in stats.items() if key.startswith("schemes:")}
    return {
        "status": "prepared",
        "import_confirmed": False,
        "folders": int(stats.get("folders", 0)),
        "urls": int(stats.get("urls", 0)),
        "skipped_dangerous": int(stats.get("skipped_dangerous", 0)),
        "skipped_unknown": int(stats.get("skipped_unknown", 0)),
        "schemes": schemes,
        "output": str(output),
        "permissions": {key: value for key, value in rights.items() if key != "path"},
        "source_modified": False,
        "source_verified": True,
    }
