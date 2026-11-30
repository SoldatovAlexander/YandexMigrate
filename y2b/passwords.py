"""Преобразование CSV паролей к заголовкам импорта Chromium/Brave.

Исходный файл не изменяется и не удаляется. Значения полей в отчёт не попадают.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

from y2b.backup import sha256_file
from y2b.errors import TransferError
from y2b.paths import ensure_safe_output
from y2b.permissions import write_private_text

CANONICAL = ("name", "url", "username", "password", "note")
ALIASES = {
    "url": "url",
    "website": "url",
    "origin": "url",
    "hostname": "url",
    "login_uri": "url",
    "адрес": "url",
    "сайт": "url",
    "ссылка": "url",
    "username": "username",
    "user": "username",
    "login": "username",
    "account": "username",
    "login_username": "username",
    "логин": "username",
    "имя пользователя": "username",
    "пользователь": "username",
    "password": "password",
    "login_password": "password",
    "пароль": "password",
    "name": "name",
    "название": "name",
    "имя": "name",
    "note": "note",
    "notes": "note",
    "comment": "note",
    "comments": "note",
    "заметка": "note",
    "комментарий": "note",
}


def _norm_header(value: str) -> str:
    return " ".join(value.strip().casefold().split())


def _detect_delimiter(header: str) -> str:
    counts = {sep: 0 for sep in (",", ";", "\t")}
    quoted = False
    for char in header:
        if char == '"':
            quoted = not quoted
        elif char in counts and not quoted:
            counts[char] += 1
    best = max(counts.values())
    winners = [sep for sep, count in counts.items() if count == best and best > 0]
    if len(winners) != 1:
        if best == 0:
            return ","
        raise TransferError(
            "Не удалось однозначно определить разделитель CSV. Результат не создан, исходный не изменён."
        )
    return winners[0]


def _malformed_quote_record(text: str, delimiter: str) -> int | None:
    """Находит номер записи с нарушенной расстановкой кавычек. Значения не возвращаются.

    Кавычка допустима только в начале поля (открывает поле) и парой "" внутри него.
    После закрывающей кавычки допускаются только разделитель, конец строки или конец файла.
    Незакрытая кавычка в конце файла тоже считается ошибкой.
    """
    record = 1
    field_start = True
    in_quoted = False
    after_quote = False
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if in_quoted:
            if char == '"':
                if index + 1 < length and text[index + 1] == '"':
                    index += 2
                    continue
                in_quoted = False
                after_quote = True
            index += 1
            continue
        if after_quote:
            if char == delimiter:
                after_quote = False
                field_start = True
                index += 1
                continue
            if char in "\r\n":
                after_quote = False
                field_start = True
                if char == "\r" and index + 1 < length and text[index + 1] == "\n":
                    index += 1
                record += 1
                index += 1
                continue
            return record
        if char == '"':
            if not field_start:
                return record
            in_quoted = True
            field_start = False
            index += 1
            continue
        if char == delimiter:
            field_start = True
            index += 1
            continue
        if char in "\r\n":
            field_start = True
            if char == "\r" and index + 1 < length and text[index + 1] == "\n":
                index += 1
            record += 1
            index += 1
            continue
        field_start = False
        index += 1
    if in_quoted:
        return record
    return None


def _duplicated_columns(header: list[str]) -> list[str]:
    """Нормализованные имена столбцов, встречающиеся более одного раза."""
    counts: dict[str, int] = {}
    for original in header:
        counts[_norm_header(original)] = counts.get(_norm_header(original), 0) + 1
    return [name for name, count in counts.items() if count > 1]


def _decode(path: Path, encoding: str) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            return raw.decode("utf-8-sig")
        except UnicodeError as exc:
            raise TransferError("Файл с BOM не является UTF-8. Результат не создан.") from exc
    try:
        return raw.decode(encoding)
    except UnicodeError as exc:
        raise TransferError(
            f"Файл не декодируется как {encoding}. Результат не создан, исходный не изменён. "
            "Повторите с --encoding cp1251, если экспорт был в кодировке Windows."
        ) from exc


def convert_csv(source: Path, output: Path, *, encoding: str = "utf-8", overwrite: bool = False) -> dict:
    if not source.is_file():
        raise TransferError(f"CSV не найден: {source}")
    if source.is_symlink() or output.is_symlink():
        raise TransferError("Символические ссылки для CSV не принимаются.")
    ensure_safe_output(source, output, label="CSV")
    source_digest = sha256_file(source)
    text = _decode(source, encoding)
    if not text.strip():
        raise TransferError("CSV пуст. Результат не создан, исходный не изменён.")
    delimiter = _detect_delimiter(text.splitlines()[0])
    broken_record = _malformed_quote_record(text, delimiter)
    if broken_record is not None:
        raise TransferError(
            f"Запись {broken_record} содержит незакрытую или неверно расставленную кавычку. "
            "Значения полей не выводятся. Исправьте исходный CSV или переэкспортируйте его. "
            "Результат не создан, исходный файл не изменён."
        )
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter, strict=True))
    except csv.Error as exc:
        raise TransferError(
            "Синтаксическая ошибка CSV (строгий разбор). Значения полей не выводятся. "
            "Результат не создан, исходный файл не изменён."
        ) from exc
    if not rows:
        raise TransferError("CSV без заголовка. Результат не создан.")
    header, data_rows = rows[0], rows[1:]
    duplicated = _duplicated_columns(header)
    if duplicated:
        raise TransferError(
            "Неоднозначные повторяющиеся заголовки столбцов: "
            + ", ".join(duplicated)
            + ". Значения дублирующихся столбцов нельзя разнести без риска потери "
            "данных. Переименуйте столбцы в исходном CSV. "
            "Результат не создан, исходный файл не изменён."
        )
    ragged = [index for index, row in enumerate(data_rows, start=2) if len(row) != len(header)]
    if ragged:
        raise TransferError(
            "Строки с числом полей, не совпадающим с заголовком "
            f"({len(header)} столбцов): {', '.join(str(n) for n in ragged[:10])}. "
            "Обычно причина — запятая или кавычка внутри значения без кавычек вокруг поля. "
            "Исправьте исходный CSV или переэкспортируйте с экранированием. "
            "Результат не создан, исходный не изменён."
        )
    mapping: dict[str, str] = {}
    extras: list[str] = []
    seen: dict[str, str] = {}
    for original in header:
        canon = ALIASES.get(_norm_header(original))
        if canon is None:
            extras.append(original)
            continue
        if canon in seen:
            raise TransferError(
                f"Столбцы «{seen[canon]}» и «{original}» претендуют на одно поле {canon}. "
                "Ни один не отброшен. Результат не создан, исходный не изменён."
            )
        seen[canon] = original
        mapping[original] = canon
    missing = [name for name in ("url", "password") if name not in seen]
    if missing:
        raise TransferError(
            "Нет обязательных столбцов: " + ", ".join(missing) + ". Результат не создан, исходный не изменён."
        )
    added = [name for name in CANONICAL if name not in seen]
    out_header = list(CANONICAL) + extras
    prepared: list[dict[str, str]] = []
    empty_password = 0
    for row in data_rows:
        source_row = {header[pos]: row[pos] for pos in range(len(header))}
        item = {name: "" for name in out_header}
        for original, canon in mapping.items():
            item[canon] = source_row.get(original, "")
        for original in extras:
            item[original] = source_row.get(original, "")
        if item.get("password", "") == "":
            empty_password += 1
        prepared.append(item)
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=out_header, lineterminator="\n")
    writer.writeheader()
    writer.writerows(prepared)
    try:
        rights = write_private_text(output, buffer.getvalue(), overwrite=overwrite)
    except FileExistsError as exc:
        raise TransferError(f"Файл уже существует: {exc}. Укажите другой путь или --force.") from exc
    except OSError as exc:
        raise TransferError(f"CSV не записан ({exc.__class__.__name__}). Исходный не изменён.") from exc
    if sha256_file(source) != source_digest:
        try:
            output.unlink()
        except OSError:
            pass
        raise TransferError(
            "Исходный CSV изменился во время преобразования. Выходной файл удалён как недостоверный."
        )
    return {
        "status": "prepared",
        "import_confirmed": False,
        "rows_in": len(prepared),
        "rows_out": len(prepared),
        "empty_password_rows": empty_password,
        "renamed_columns": sorted(set(mapping)),
        "preserved_extra_columns": extras,
        "added_empty_columns": added,
        "delimiter": {",": "comma", ";": "semicolon", "\t": "tab"}[delimiter],
        "output": str(output),
        "source": str(source),
        "source_preserved": True,
        "source_verified": True,
        "permissions": {key: value for key, value in rights.items() if key != "path"},
    }
