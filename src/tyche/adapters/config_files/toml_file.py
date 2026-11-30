"""Change values in a TOML file without disturbing anything else (ADR-0047).

A file the template wrote explains each setting in comments; rewriting it from scratch
would lose them. tomlkit parses the text into a document that keeps comments, blank
lines and key order, and writes it back unchanged except for the values set.
"""

import shutil
from collections.abc import Iterable, Mapping
from datetime import datetime
from pathlib import Path

import tomlkit
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import Table

Value = str | int | bool | list[Mapping[str, str]]
"""A value the console writes: decimals as strings, as the loader requires; a list of
tables, such as a strategy's instruments, is written one inline table per line."""


class TomlEditError(Exception):
    """The text is not valid TOML, or a table named is not a table."""


def set_values(
    text: str,
    values: Mapping[str, Value],
    *,
    table: str | None = None,
    remove: Iterable[str] = (),
) -> str:
    """``text`` with each key in ``values`` set, at the top or in ``[table]``, and each key
    in ``remove`` taken out of it (with its own line's comment; a key not there is fine).

    A key already there keeps its place and its comments, and one whose value is already
    equal is left exactly as written; a new key is added at the end of its table. A
    table that does not exist is added at the end of the file.

    Raises:
        TomlEditError: ``text`` is not valid TOML, or ``table`` is a value, not a table.
    """
    try:
        document = tomlkit.parse(text)
    except TOMLKitError as error:
        raise TomlEditError(f"not valid TOML: {error}") from None
    target: Table | tomlkit.TOMLDocument = document
    if table is not None:
        if table not in document:
            document.add(table, tomlkit.table())
        found = document[table]
        if not isinstance(found, Table):
            raise TomlEditError(f"{table} is not a table")
        target = found
    for key in remove:
        if key in target:
            del target[key]
    for key, value in values.items():
        current = target.get(key)
        if current is not None and _plain(current) == _plain(value):
            continue
        target[key] = _item(value)
    return tomlkit.dumps(document)


def _plain(value: object) -> object:
    """``value`` as plain Python, to compare a file's value with a new one."""
    unwrap = getattr(value, "unwrap", None)
    plain = unwrap() if callable(unwrap) else value
    if isinstance(plain, list):
        return [dict(entry) if isinstance(entry, Mapping) else entry for entry in plain]
    return plain


def _item(value: Value) -> object:
    if not isinstance(value, list):
        return value
    array = tomlkit.array()
    for entry in value:
        table = tomlkit.inline_table()
        table.update(entry)
        array.append(table)
    return array.multiline(True)


def replace_with_backup(path: Path, text: str, history: Path, at: datetime) -> Path | None:
    """Write ``text`` to ``path``, first copying the file as it was into ``history``.

    The copy is named ``<UTC time>-<parent folder>-<file name>``, so backups sort by
    time and say what they were. The new text goes to a temporary file in the same
    folder, then is renamed over ``path``: a crash leaves the old file or the new one,
    never half of one. Returns the backup's path, or ``None`` for a new file.
    """
    backup = None
    if path.exists():
        history.mkdir(parents=True, exist_ok=True)
        backup = history / f"{at:%Y%m%dT%H%M%S%fZ}-{path.parent.name}-{path.name}"
        shutil.copy2(path, backup)
    temporary = path.with_name(f".{path.name}.writing")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)
    return backup
