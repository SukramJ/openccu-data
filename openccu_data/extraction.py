"""
Shared by the extractors: reading the sources and replacing the artifacts.

An extraction that reads an incomplete or changed source ends with less data and no error of
its own. So the result is compared with the artifacts it would replace, and is refused if
an entry is missing. Nothing is written before that, and each file is replaced as a whole.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
import gzip
import os
from pathlib import Path
import sys
from typing import Final
from urllib.parse import unquote_to_bytes

# Set to 1 to take a result that misses entries of the former one
ALLOW_SHRINK: Final = "ALLOW_SHRINK"
# So many missing entries are named for each table
_NAMED: Final = 5


def decode(raw: bytes) -> str:
    """
    Decode a text of the WebUI: UTF-8, or else Windows-1252.

    The sources hold quotation marks and apostrophes of Windows-1252, which ISO-8859-1 turns
    into control characters; all other characters are the same in both. The five bytes
    Windows-1252 does not define are kept as ISO-8859-1 has them.
    """
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return _decode_windows(raw)


def read_text(path: Path) -> str:
    """Read a source file, with the line ends of every platform as a line feed."""
    return decode(path.read_bytes()).replace("\r\n", "\n").replace("\r", "\n")


def unquote_windows(value: str) -> str:
    """Decode the percent escapes of a text, one byte each, with the encoding of ``decode``."""
    if "%" not in value:
        return value
    parts: list[str] = []
    for index, part in enumerate(value.split("%")):
        if index and len(part) >= 2 and (raw := unquote_to_bytes(f"%{part[:2]}")) != f"%{part[:2]}".encode():
            parts.append(_decode_windows(raw) + part[2:])
        else:
            parts.append(f"%{part}" if index else part)
    return "".join(parts)


def _decode_windows(raw: bytes) -> str:
    return "".join(bytes([byte]).decode("cp1252", errors="ignore") or chr(byte) for byte in raw)


def shrunk(*, former: Mapping[str, Collection[str]], new: Mapping[str, Collection[str]]) -> list[str]:
    """Return which entries of the former result the new one does not have, as lines for a person."""
    lines: list[str] = []
    for name, entries in sorted(former.items()):
        if missing := sorted(set(entries) - set(new.get(name, ()))):
            more = ", ..." if len(missing) > _NAMED else ""
            lines.append(f"{name}: {len(missing)} of {len(entries)} missing: {', '.join(missing[:_NAMED])}{more}")
    return lines


def refuse_shrunk(*, former: Mapping[str, Collection[str]], new: Mapping[str, Collection[str]]) -> bool:
    """Report entries the new result does not have, and return whether it has to be refused."""
    if not (lines := shrunk(former=former, new=new)):
        return False
    allowed = os.environ.get(ALLOW_SHRINK) == "1"
    print(
        f"{'NOTICE' if allowed else 'ERROR'}: the source does not give everything the artifacts hold"
        f"{'' if allowed else f'; nothing was changed. If that is right, set {ALLOW_SHRINK}=1'}:",
        file=sys.stderr,
    )
    for line in lines:
        print(f"  {line}", file=sys.stderr)
    return not allowed


def compress(raw: bytes) -> bytes:
    """Compress reproducibly: an unchanged input must not produce a different file."""
    return gzip.compress(raw, compresslevel=9, mtime=0)


def replace_file(path: Path, content: bytes) -> None:
    """Write a file so that an interruption leaves the former one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.new")
    try:
        temporary.write_bytes(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
