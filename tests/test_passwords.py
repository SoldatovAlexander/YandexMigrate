"""CSV паролей: синтетические строки, никаких реальных учётных данных."""

from __future__ import annotations

import csv
import os
import stat
from pathlib import Path

import pytest

from y2b import passwords
from y2b.errors import TransferError


def _write_csv(path: Path, rows: list[list[str]], *, encoding: str = "utf-8") -> Path:
    path.write_text(
        "\n".join(",".join(row) for row in rows) + "\n", encoding=encoding
    )
    return path


def test_renames_russian_headers_and_preserves_extras(tmp_path: Path) -> None:
    source = _write_csv(
        tmp_path / "in.csv",
        [
            ["адрес", "логин", "пароль", "заметка", "группа"],
            ["https://x.test", "user1", "pw1", "заметка", "работа"],
        ],
    )
    output = tmp_path / "out.csv"
    report = passwords.convert_csv(source, output)
    assert report["rows_in"] == report["rows_out"] == 1
    assert report["empty_password_rows"] == 0
    assert report["delimiter"] == "comma"
    assert sorted(report["added_empty_columns"]) == ["name"]
    assert report["preserved_extra_columns"] == ["группа"]
    with output.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["url"] == "https://x.test"
    assert rows[0]["username"] == "user1"
    assert rows[0]["password"] == "pw1"
    assert rows[0]["note"] == "заметка"
    assert rows[0]["группа"] == "работа"
    assert rows[0]["name"] == ""
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert source.read_text(encoding="utf-8").startswith("адрес")


def test_semicolon_and_tab_delimiters_detected(tmp_path: Path) -> None:
    semicolon = tmp_path / "semi.csv"
    semicolon.write_text("url;username;password\nhttps://a.test;u;p\n", encoding="utf-8")
    assert passwords.convert_csv(semicolon, tmp_path / "o1.csv")["delimiter"] == "semicolon"
    tabbed = tmp_path / "tab.csv"
    tabbed.write_text("url\tusername\tpassword\nhttps://a.test\tu\tp\n", encoding="utf-8")
    assert passwords.convert_csv(tabbed, tmp_path / "o2.csv")["delimiter"] == "tab"


def test_ambiguous_delimiter_rejected(tmp_path: Path) -> None:
    source = tmp_path / "amb.csv"
    source.write_text("url,username;password\nhttps://a.test,u,p\n", encoding="utf-8")
    with pytest.raises(TransferError):
        passwords.convert_csv(source, tmp_path / "o.csv")


def test_missing_required_columns_rejected(tmp_path: Path) -> None:
    source = _write_csv(tmp_path / "bad.csv", [["url", "username"], ["https://a.test", "u"]])
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, tmp_path / "o.csv")
    assert "password" in str(exc.value)


def test_duplicate_canonical_columns_rejected(tmp_path: Path) -> None:
    source = _write_csv(
        tmp_path / "dup.csv",
        [["url", "сайт", "password"], ["https://a.test", "https://b.test", "p"]],
    )
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, tmp_path / "o.csv")
    assert "одно поле" in str(exc.value)


def test_empty_password_counted(tmp_path: Path) -> None:
    source = _write_csv(
        tmp_path / "empty.csv",
        [["url", "password"], ["https://a.test", "p"], ["https://b.test", ""]],
    )
    report = passwords.convert_csv(source, tmp_path / "o.csv")
    assert report["empty_password_rows"] == 1
    assert report["rows_out"] == 2


def test_output_equals_source_is_rejected_even_with_overwrite(tmp_path: Path) -> None:
    source = _write_csv(tmp_path / "same.csv", [["url", "password"], ["https://a.test", "p"]])
    original = source.read_bytes()
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, source, overwrite=True)
    assert "совпадает" in str(exc.value)
    assert source.read_bytes() == original


def test_hardlink_output_is_rejected(tmp_path: Path) -> None:
    source = _write_csv(tmp_path / "link.csv", [["url", "password"], ["https://a.test", "p"]])
    link = tmp_path / "alias.csv"
    try:
        os.link(source, link)
    except OSError:
        pytest.skip("жёсткие ссылки недоступны на этой файловой системе")
    original = source.read_bytes()
    with pytest.raises(TransferError):
        passwords.convert_csv(source, link, overwrite=True)
    assert source.read_bytes() == original


def test_same_source_and_output_rejected(tmp_path: Path) -> None:
    source = _write_csv(tmp_path / "same.csv", [["url", "password"], ["https://a.test", "p"]])
    with pytest.raises(TransferError):
        passwords.convert_csv(source, source)


def test_extra_fields_rejected_without_value_leak(tmp_path: Path) -> None:
    source = _write_csv(
        tmp_path / "extra.csv",
        [["url", "username", "password"], ["https://example.test", "user", "first", "second"]],
    )
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, tmp_path / "o.csv")
    message = str(exc.value)
    assert "2" in message  # номер записи
    assert "second" not in message
    assert "first" not in message
    assert not (tmp_path / "o.csv").exists()
    assert source.read_text(encoding="utf-8").splitlines()[1].endswith("first,second")


def test_short_row_rejected(tmp_path: Path) -> None:
    source = _write_csv(tmp_path / "short.csv", [["url", "password", "note"], ["https://a.test", "p"]])
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, tmp_path / "o.csv")
    assert "2" in str(exc.value)
    assert not (tmp_path / "o.csv").exists()


def test_quoted_comma_in_password_preserved(tmp_path: Path) -> None:
    source = tmp_path / "quoted.csv"
    source.write_text(
        'url,username,password,note\nhttps://a.test,user,"first,second","заметка, с запятой"\n',
        encoding="utf-8",
    )
    output = tmp_path / "o.csv"
    report = passwords.convert_csv(source, output)
    assert report["rows_out"] == 1
    with output.open(newline="", encoding="utf-8") as handle:
        row = next(csv.DictReader(handle))
    assert row["password"] == "first,second"
    assert row["note"] == "заметка, с запятой"


def test_unclosed_quote_rejected_without_output(tmp_path: Path) -> None:
    source = tmp_path / "broken.csv"
    source.write_text('url,password\nhttps://a.test,"secret\n', encoding="utf-8")
    original = source.read_bytes()
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, tmp_path / "o.csv")
    message = str(exc.value)
    assert "2" in message  # номер записи
    assert "secret" not in message
    assert not (tmp_path / "o.csv").exists()
    assert source.read_bytes() == original


def test_unclosed_quote_with_trailing_text_rejected(tmp_path: Path) -> None:
    source = tmp_path / "broken2.csv"
    source.write_text('url,password\nhttps://a.test,"secret"x\n', encoding="utf-8")
    with pytest.raises(TransferError):
        passwords.convert_csv(source, tmp_path / "o.csv")
    assert not (tmp_path / "o.csv").exists()


def test_quote_inside_unquoted_field_rejected(tmp_path: Path) -> None:
    source = tmp_path / "inner.csv"
    source.write_text('url,password\nhttps://a.test,pa"ss\n', encoding="utf-8")
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, tmp_path / "o.csv")
    assert 'pa"ss' not in str(exc.value)
    assert not (tmp_path / "o.csv").exists()


def test_duplicate_extra_headers_rejected_before_output(tmp_path: Path) -> None:
    source = _write_csv(
        tmp_path / "dup-extra.csv",
        [["url", "password", "extra", "extra"], ["https://a.test", "p", "one", "two"]],
    )
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, tmp_path / "o.csv")
    message = str(exc.value)
    assert "extra" in message
    assert "one" not in message and "two" not in message
    assert not (tmp_path / "o.csv").exists()
    assert source.read_text(encoding="utf-8").strip().endswith("one,two")


def test_duplicate_headers_after_normalization_rejected(tmp_path: Path) -> None:
    source = _write_csv(
        tmp_path / "dup-norm.csv",
        [["URL", "Password", "url"], ["https://a.test", "p", "https://b.test"]],
    )
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, tmp_path / "o.csv")
    assert "url" in str(exc.value)
    assert not (tmp_path / "o.csv").exists()


def test_embedded_quotes_preserved(tmp_path: Path) -> None:
    source = tmp_path / "quotes.csv"
    source.write_text(
        'url,password,note\nhttps://a.test,"pa""ss","он сказал ""да"""\n',
        encoding="utf-8",
    )
    output = tmp_path / "o.csv"
    passwords.convert_csv(source, output)
    with output.open(newline="", encoding="utf-8") as handle:
        row = next(csv.DictReader(handle))
    assert row["password"] == 'pa"ss'
    assert row["note"] == 'он сказал "да"'


def test_multiline_and_unicode_fields_preserved(tmp_path: Path) -> None:
    source = tmp_path / "multi.csv"
    source.write_text(
        'url,password,note\nhttps://a.test,"pä ss","первая строка\nвторая строка"\n',
        encoding="utf-8",
    )
    output = tmp_path / "o.csv"
    passwords.convert_csv(source, output)
    with output.open(newline="", encoding="utf-8") as handle:
        row = next(csv.DictReader(handle))
    assert row["password"] == "pä ss"
    assert row["note"] == "первая строка\nвторая строка"


def test_cp1251_requires_explicit_encoding(tmp_path: Path) -> None:
    source = tmp_path / "cp1251.csv"
    source.write_bytes("url,password\nhttps://a.test,пароль\n".encode("cp1251"))
    with pytest.raises(TransferError) as exc:
        passwords.convert_csv(source, tmp_path / "o.csv")
    assert "cp1251" in str(exc.value)
    report = passwords.convert_csv(source, tmp_path / "o2.csv", encoding="cp1251")
    assert report["rows_out"] == 1
    with (tmp_path / "o2.csv").open(newline="", encoding="utf-8") as handle:
        assert next(csv.DictReader(handle))["password"] == "пароль"


def test_bom_utf8_handled(tmp_path: Path) -> None:
    source = tmp_path / "bom.csv"
    source.write_bytes("url,password\nhttps://a.test,p\n".encode("utf-8-sig"))
    report = passwords.convert_csv(source, tmp_path / "o.csv")
    assert report["rows_in"] == 1