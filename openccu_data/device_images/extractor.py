#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2021-2026
"""
Copy the CCU WebUI device images into the data tree.

The CCU WebUI renders every device with a PNG from
``config/img/devices/250/`` below the WebUI document root (the 250 px
variant). The filename per device model is recorded in the ``device_icons``
table of ``translation_extract.json.gz`` (parsed from ``DEVDB.tcl``). This extractor
copies those images byte-for-byte to ``data/device_images/250/`` so consumers
without a WebUI (for example a CCU replacement that serves no ``/config/img``)
can still show them. Subdirectories are kept: eleven ``device_icons`` entries
point at ``coupling/<name>.png``.

Images of the homebrew devices (``hb-*.png``) are not copied unless they are
Apache 2.0: per OpenCCU-Base's ``licenses/licenses.md`` the others come from
Icons8 and Flaticon and keep those licenses (see ``NOTICE.md``). The output tree
carries this project's own drawings under the same names instead; their sources
are in ``artwork/homebrew_device_images/`` and a run leaves them alone.

Before anything in the output tree changes, the source is checked: a symbolic
link (a linked directory included) and a ``*.png`` to copy that does not begin
with the PNG signature are listed, and the run fails with a non-zero exit code.

The same holds if a filename referenced by ``device_icons`` is neither in the
source nor one of the own drawings; a new homebrew image has to be drawn first.
An image that is gone upstream needs ``ALLOW_SHRINK=1``.

Usage:
    OPENCCUBASE_PATH=/path/to/OpenCCU-Base openccu-extract-device-images

    # Custom output directory
    OPENCCUBASE_PATH=/path/to/OpenCCU-Base OUTPUT_DIR=custom/path openccu-extract-device-images

Environment Variables:
    OPENCCUBASE_PATH  Path to local OpenCCU-Base checkout (required)
    OUTPUT_DIR        Output directory (default: openccu_data/data)
"""

from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
import sys

from openccu_data.extraction import refuse_shrunk, replace_file

# Image directory below the WebUI document root. Only the 250 px variant is
# extracted; the WebUI's device views use it as well.
_IMAGE_SUBDIR = "config/img/devices/250"

# Output directory below OUTPUT_DIR; keeps the size variant in the path so a
# later variant can be added without renaming.
_OUTPUT_SUBDIR = "device_images/250"

# Archive carrying the device model -> image filename table.
_TRANSLATION_ARCHIVE = "translation_extract.json.gz"
_DEVICE_ICONS_KEY = "device_icons"

# Images of the homebrew devices, and the ones among them that are Apache 2.0
# (OpenCCU-Base licenses/licenses.md, section "Third-party icons").
_THIRD_PARTY_PREFIX = "hb-"
_THIRD_PARTY_ALLOWED_PREFIXES = ("hb-lc-bl2-rd", "hb-cdl-6")

# The first eight bytes of every PNG file.
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# Default output directory (relative to project root)
_DEFAULT_OUTPUT_DIR = str(Path(__file__).resolve().parent.parent / "data")


def _load_dotenv(env_file: Path) -> None:
    """Load environment variables from a .env file (stdlib-only, no python-dotenv needed)."""
    if not env_file.is_file():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


def _resolve_www_root(base_path: Path) -> Path:
    """
    Return the WebUI document root inside a source checkout.

    Two layouts are in use: OpenCCU-Base keeps the document root at ``www/``,
    while an OCCU tree — including the patched one the OpenCCU firmware build
    produces — keeps it at ``WebUI/www/``. Pick whichever actually carries the
    ``config/`` directory the extractors read; fall back to ``www/`` so the
    caller reports a missing path against the modern layout.
    """
    for candidate in (base_path / "www", base_path / "WebUI" / "www"):
        if (candidate / "config").is_dir():
            return candidate
    return base_path / "www"


def is_excluded(filename: str) -> bool:
    """Return True for an upstream image that is not copied; the tree has an own drawing instead."""
    name = filename.rsplit("/", 1)[-1].lower()
    return name.startswith(_THIRD_PARTY_PREFIX) and not name.startswith(_THIRD_PARTY_ALLOWED_PREFIXES)


def _has_png_signature(path: Path) -> bool:
    """Return True if the file begins with the PNG signature."""
    with path.open("rb") as fh:
        return fh.read(len(_PNG_SIGNATURE)) == _PNG_SIGNATURE


def unexpected_entries(source_dir: Path) -> dict[str, str]:
    """
    Return the entries below ``source_dir`` that must not be copied, each with the reason.

    A symbolic link can point outside the checkout, so none is followed, whatever
    its name. The signature is checked for the images ``copy_images`` copies.
    """
    unexpected: dict[str, str] = {}
    for entry in sorted(source_dir.rglob("*")):
        rel = entry.relative_to(source_dir).as_posix()
        if entry.is_symlink():
            unexpected[rel] = "symbolic link"
        elif entry.suffix == ".png" and entry.is_file() and not is_excluded(rel) and not _has_png_signature(entry):
            unexpected[rel] = "not a PNG file"
    return unexpected


def copy_images(source_dir: Path, target_dir: Path) -> list[str]:
    """
    Copy the ``*.png`` files below ``source_dir`` to ``target_dir``, byte-identical.

    Images for which ``is_excluded`` holds are skipped, and the own drawings of
    those names in ``target_dir`` are kept.

    An image that is gone upstream is removed last, so an interruption never leaves fewer images.
    Return the copied paths relative to ``target_dir`` (POSIX separators, sorted).
    """
    names = {src.relative_to(source_dir).as_posix() for src in source_dir.rglob("*.png")}
    folded = {name.casefold() for name in names}
    for old in list(target_dir.rglob("*.png")):
        # A file system that ignores case would keep the former name
        if (rel_old := old.relative_to(target_dir).as_posix()) not in names and rel_old.casefold() in folded:
            old.unlink()
    copied: list[str] = []
    for src in sorted(source_dir.rglob("*.png")):
        rel = src.relative_to(source_dir)
        if not src.is_file() or is_excluded(rel.as_posix()):
            continue
        # Content only, no metadata, so the committed tree does not depend on
        # the checkout's timestamps or modes.
        replace_file(target_dir / rel, src.read_bytes())
        copied.append(rel.as_posix())
    for old in target_dir.rglob("*"):
        if old.is_file() and not is_excluded(old.name) and old.relative_to(target_dir).as_posix() not in copied:
            old.unlink()
    return copied


def load_device_icons(archive_path: Path) -> dict[str, str]:
    """Return the ``device_icons`` table (device model -> image filename) from the archive."""
    with gzip.open(archive_path, "rb") as fh:
        archive = json.loads(fh.read().decode("utf-8"))
    icons = archive.get(_DEVICE_ICONS_KEY)
    if not isinstance(icons, dict):
        raise ValueError(f"{archive_path}: no '{_DEVICE_ICONS_KEY}' table")
    return {str(model): str(filename) for model, filename in icons.items()}


def missing_images(device_icons: dict[str, str], available: set[str]) -> dict[str, list[str]]:
    """Return referenced filenames absent from ``available``, each with the models that reference it."""
    missing: dict[str, list[str]] = {}
    for model, filename in sorted(device_icons.items()):
        if filename not in available:
            missing.setdefault(filename, []).append(model)
    return missing


def main() -> int:
    """Run the extraction."""
    project_root = Path(__file__).resolve().parent.parent.parent
    _load_dotenv(project_root / ".env")

    openccubase_path = os.environ.get("OPENCCUBASE_PATH")
    output_dir_str = os.environ.get("OUTPUT_DIR", _DEFAULT_OUTPUT_DIR)

    if not openccubase_path:
        print("ERROR: Set OPENCCUBASE_PATH (local OpenCCU-Base checkout).", file=sys.stderr)
        return 1

    base = Path(openccubase_path)
    if not base.is_absolute():
        base = project_root / base
    www_root = _resolve_www_root(base.resolve())
    source_dir = www_root / _IMAGE_SUBDIR
    if not source_dir.is_dir():
        print(f"ERROR: image directory not found: {source_dir}", file=sys.stderr)
        return 1
    # base is resolved, so any difference is a link below the checkout, www included.
    if source_dir.resolve() != source_dir:
        print(f"ERROR: the path of the image directory holds a symbolic link: {source_dir}", file=sys.stderr)
        return 1
    if unexpected := unexpected_entries(source_dir):
        print(f"ERROR: {len(unexpected)} unexpected entries in {source_dir}, nothing was changed:", file=sys.stderr)
        for name, reason in unexpected.items():
            print(f"  {name}  ({reason})", file=sys.stderr)
        return 1

    output_dir = Path(output_dir_str)
    if not output_dir.is_absolute():
        output_dir = project_root / output_dir
    target_dir = output_dir / _OUTPUT_SUBDIR

    archive_path = output_dir / _TRANSLATION_ARCHIVE
    if not archive_path.is_file():
        print(f"ERROR: {archive_path} not found; run the translation extractor first.", file=sys.stderr)
        return 1
    device_icons = load_device_icons(archive_path)

    packaged_dir = Path(_DEFAULT_OUTPUT_DIR) / _OUTPUT_SUBDIR
    drawings = {path.name: path for path in packaged_dir.glob("*.png") if is_excluded(path.name)}
    former = {path.relative_to(target_dir).as_posix() for path in target_dir.rglob("*.png")}
    new = {path.relative_to(source_dir).as_posix() for path in source_dir.rglob("*.png")}
    new = {name for name in new if not is_excluded(name)}
    if missing := missing_images(device_icons, new | set(drawings) | {name for name in former if is_excluded(name)}):
        print(
            f"ERROR: {len(missing)} image(s) referenced by {_DEVICE_ICONS_KEY} are missing, nothing was changed:",
            file=sys.stderr,
        )
        for filename, models in missing.items():
            print(f"  {filename}  (models: {', '.join(models)})", file=sys.stderr)
        return 1
    if refuse_shrunk(former={"images": {name for name in former if not is_excluded(name)}}, new={"images": new}):
        return 1

    print(f"Copying device images from {source_dir} ...")
    copied = copy_images(source_dir, target_dir)
    for name, drawing in drawings.items():
        # A new output directory gets the own drawings, which the source does not have
        if not (target_dir / name).exists():
            replace_file(target_dir / name, drawing.read_bytes())
    total_bytes = sum((target_dir / rel).stat().st_size for rel in copied)
    print(f"  {len(copied)} images, {total_bytes / 1024:.0f} KB -> {target_dir}")

    referenced = set(device_icons.values())
    print(f"  all {len(referenced)} images referenced by {len(device_icons)} {_DEVICE_ICONS_KEY} entries present")
    print(f"  {sum(map(is_excluded, referenced))} of them are own drawings")
    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
