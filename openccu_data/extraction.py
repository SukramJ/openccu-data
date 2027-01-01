"""
Shared by the extractors: reading the sources and replacing the artifacts.

An extraction that reads an incomplete or changed source ends with less data and no error of
its own. So the result is compared with the artifacts it would replace, and is refused if
something became smaller. Nothing is written before that, and each file is replaced as a whole.
"""

from __future__ import annotations

from collections.abc import Mapping
import gzip
import os
from pathlib import Path
import sys
from typing import Final
from urllib.parse import unquote_to_bytes

# Set to 1 to take a result that is smaller than the former one
ALLOW_SHRINK: Final = "ALLOW_SHRINK"
# A revision of the source removes single texts; more than this share is a source that was not read
_TOLERANCE: Final = 0.02


def decode(raw: bytes) -> str:
    """
    Decode a text of the WebUI: UTF-8, or else the encoding a browser reads the page with.

    That is Windows-1252 also where the page says ISO-8859-1. The two differ in quotation marks
    and dashes, which ISO-8859-1 turns into control characters. The five bytes Windows-1252 does
    not define are kept as ISO-8859-1 has them.
    """
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return _decode_windows(raw)


def read_text(path: Path) -> str:
    """Read a source file, with the line ends of every platform as a line feed."""
    return decode(path.read_bytes()).replace("\r\n", "\n").replace("\r", "\n")


def unquote_windows(value: str) -> str:
    """Decode the percent escapes of a text, which the WebUI writes in Windows-1252."""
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


def shrunk(*, former: Mapping[str, int], new: Mapping[str, int], tolerance: float = _TOLERANCE) -> list[str]:
    """Return what the new result has less of than the former one, as lines for a person."""
    return [
        f"{name}: {count} -> {new.get(name, 0)}"
        for name, count in sorted(former.items())
        if new.get(name, 0) < count * (1 - tolerance)
    ]


def refuse_shrunk(*, former: Mapping[str, int], new: Mapping[str, int], tolerance: float = _TOLERANCE) -> bool:
    """Report a result that is smaller than the former one, and return whether it has to be refused."""
    if not (lines := shrunk(former=former, new=new, tolerance=tolerance)):
        return False
    allowed = os.environ.get(ALLOW_SHRINK) == "1"
    print(
        f"{'NOTICE' if allowed else 'ERROR'}: the source gives less than the artifacts hold"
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
