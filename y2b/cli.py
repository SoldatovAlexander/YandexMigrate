"""Командная строка инструмента. Только подготовка файлов и проверка истории.

Готовые HTML и CSV импортируются в браузерах вручную. Прямая запись истории
закрыта пустым списком проверенных пар схем.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from y2b import __version__, bookmarks, history_apply, passwords, profiles
from y2b.errors import TransferError


def _print(report: dict) -> None:
    print(json.dumps(report, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="y2b",
        description="Подготовка данных Яндекс.Браузера для ручного импорта в Brave.",
    )
    parser.add_argument("--version", action="version", version=f"y2b {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Показать найденные каталоги и профили.")
    p_status.add_argument("--yandex", type=Path, default=None, help="Папка профиля-источника.")
    p_status.add_argument("--brave", type=Path, default=None, help="Папка профиля Brave.")

    p_bm = sub.add_parser("bookmarks", help="Подготовить HTML закладок для импорта.")
    p_bm.add_argument("--source", type=Path, required=True, help="Папка профиля-источника.")
    p_bm.add_argument("--output", type=Path, required=True, help="Куда записать HTML.")
    p_bm.add_argument("--force", action="store_true", help="Разрешить перезапись выходного файла.")

    p_pw = sub.add_parser("passwords", help="Привести CSV паролей к виду импорта Chromium.")
    p_pw.add_argument("--source", type=Path, required=True, help="Исходный CSV.")
    p_pw.add_argument("--output", type=Path, required=True, help="Куда записать CSV.")
    p_pw.add_argument("--encoding", default="utf-8", help="Кодировка исходного CSV (utf-8, cp1251).")
    p_pw.add_argument("--force", action="store_true", help="Разрешить перезапись выходного файла.")

    p_hist = sub.add_parser("history-check", help="Сверить схемы истории без изменения файлов.")
    p_hist.add_argument("--source", type=Path, required=True, help="Папка профиля-источника.")
    p_hist.add_argument("--brave", type=Path, required=True, help="Папка профиля Brave.")

    p_merge = sub.add_parser("history-merge", help="Объединение истории. Запись закрыта до проверки пары схем.")
    p_merge.add_argument("--source", type=Path, required=True)
    p_merge.add_argument("--brave", type=Path, required=True)
    p_merge.add_argument("--backup-dir", type=Path, required=True)
    p_merge.add_argument("--apply", action="store_true", help="Выполнить запись. Без флага — только сверка.")

    p_rollback = sub.add_parser("rollback", help="Вернуть файлы истории из снимка незавершённой записи.")
    p_rollback.add_argument("--brave", type=Path, required=True, help="Папка профиля Brave.")
    p_rollback.add_argument("--backup-dir", type=Path, required=True, help="Каталог резервной копии.")
    p_rollback.add_argument(
        "--force",
        action="store_true",
        help="Разрешить восстановление копии завершённого переноса (изменения после снимка потеряются).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            lines: list[str] = []
            if args.yandex is not None:
                try:
                    ref = profiles.resolve_profile(args.yandex)
                    lines.append(f"Яндекс.Браузер: {profiles.format_profile(ref)}")
                except TransferError as exc:
                    lines.append(f"Яндекс.Браузер: {exc}")
            if args.brave is not None:
                try:
                    ref = profiles.resolve_profile(args.brave)
                    lines.append(f"Brave: {profiles.format_profile(ref)}")
                except TransferError as exc:
                    lines.append(f"Brave: {exc}")
            for line in profiles.default_status():
                lines.append(line)
            print("\n".join(lines))
            return 0
        if args.command == "bookmarks":
            report = bookmarks.prepare_bookmarks(args.source, args.output, overwrite=args.force)
            _print(report)
            return 0
        if args.command == "passwords":
            report = passwords.convert_csv(
                args.source, args.output, encoding=args.encoding, overwrite=args.force
            )
            _print(report)
            return 0
        if args.command == "history-check":
            report = history_apply.check_history(args.source, args.brave)
            _print(report)
            return 0
        if args.command == "history-merge":
            report = history_apply.merge_history(
                args.source, args.brave, args.backup_dir, apply=args.apply
            )
            _print(report)
            return 0
        if args.command == "rollback":
            # Откат вызывается только по явному запросу и только при наличии state-файла.
            report = history_apply.rollback_history(
                args.brave, args.backup_dir, allow_completed=args.force
            )
            _print(report)
            return 0
    except TransferError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Ошибка файловой системы: {exc.strerror or exc.__class__.__name__}", file=sys.stderr)
        return 1
    return 2