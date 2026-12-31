"""Tests for the device image extractor and the committed image tree."""

from __future__ import annotations

from collections.abc import Callable
import gzip
import json
from pathlib import Path

import pytest

from openccu_data.device_images import extractor as _EXTRACTOR

_DATA_DIR = Path(_EXTRACTOR._DEFAULT_OUTPUT_DIR)
_IMAGE_DIR = _DATA_DIR / _EXTRACTOR._OUTPUT_SUBDIR

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def test_copy_images_is_byte_identical_and_keeps_subdirectories(tmp_path: Path) -> None:
    """Every PNG is copied unchanged, subdirectories survive, other files are skipped."""
    src = tmp_path / "src"
    (src / "coupling").mkdir(parents=True)
    (src / "a.png").write_bytes(_PNG_MAGIC + b"a")
    (src / "coupling" / "b.png").write_bytes(_PNG_MAGIC + b"b")
    (src / "readme.txt").write_text("not an image")
    dst = tmp_path / "dst"
    (dst / "stale.png").parent.mkdir(parents=True)
    (dst / "stale.png").write_bytes(b"old")

    copied = _EXTRACTOR.copy_images(src, dst)

    assert copied == ["a.png", "coupling/b.png"]
    assert (dst / "a.png").read_bytes() == _PNG_MAGIC + b"a"
    assert (dst / "coupling" / "b.png").read_bytes() == _PNG_MAGIC + b"b"
    assert not (dst / "readme.txt").exists()
    assert not (dst / "stale.png").exists()


def test_missing_images_lists_every_referencing_model() -> None:
    """A missing filename is reported with all models that reference it."""
    icons = {"M1": "x.png", "M2": "x.png", "M3": "coupling/y.png", "M4": "z.png"}
    missing = _EXTRACTOR.missing_images(icons, {"z.png"})
    assert missing == {"x.png": ["M1", "M2"], "coupling/y.png": ["M3"]}


def test_own_drawings_replace_third_party_images(tmp_path: Path) -> None:
    """Upstream homebrew images are not copied, except the Apache 2.0 ones; own drawings survive a run."""
    src = tmp_path / "src"
    src.mkdir()
    for name in ("hb-uni-sensor1.png", "hb-cdl-6.png", "hb-lc-bl2-rd.png", "a.png"):
        (src / name).write_bytes(_PNG_MAGIC)
    dst = tmp_path / "dst"
    dst.mkdir()
    (dst / "hb-uni-sensor1.png").write_bytes(b"own drawing")
    assert _EXTRACTOR.copy_images(src, dst) == ["a.png", "hb-cdl-6.png", "hb-lc-bl2-rd.png"]
    assert (dst / "hb-uni-sensor1.png").read_bytes() == b"own drawing"


def test_every_homebrew_image_has_a_drawing_source() -> None:
    """A committed homebrew image without an SVG source could be a third-party file."""
    sources = {p.stem for p in (Path(__file__).parent.parent / "artwork" / "homebrew_device_images").glob("*.svg")}
    images = {p.stem for p in _IMAGE_DIR.glob("*.png") if _EXTRACTOR.is_excluded(p.name)}
    assert sources
    assert images == sources


def test_committed_tree_covers_every_device_icon() -> None:
    """Every filename in the committed device_icons table exists as a PNG in the committed tree."""
    icons = _EXTRACTOR.load_device_icons(_DATA_DIR / _EXTRACTOR._TRANSLATION_ARCHIVE)
    assert icons, "device_icons table is empty"
    available = {p.relative_to(_IMAGE_DIR).as_posix() for p in _IMAGE_DIR.rglob("*.png")}
    assert _EXTRACTOR.missing_images(icons, available) == {}
    assert any(name.startswith("coupling/") for name in icons.values())
    for name in set(icons.values()):
        assert (_IMAGE_DIR / name).read_bytes()[:8] == _PNG_MAGIC, name


def _checkout_with_images(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Set up a checkout with one image and a target with an older one; return both image directories."""
    src = tmp_path / "checkout" / "www" / _EXTRACTOR._IMAGE_SUBDIR
    src.mkdir(parents=True)
    (src / "a.png").write_bytes(_PNG_MAGIC + b"new")
    out = tmp_path / "out"
    dst = out / _EXTRACTOR._OUTPUT_SUBDIR
    dst.mkdir(parents=True)
    (dst / "a.png").write_bytes(_PNG_MAGIC + b"old")
    with gzip.open(out / _EXTRACTOR._TRANSLATION_ARCHIVE, "wb") as fh:
        fh.write(json.dumps({"device_icons": {"m": "a.png"}}).encode())
    monkeypatch.setattr(_EXTRACTOR, "_load_dotenv", lambda _path: None)
    monkeypatch.setenv("OPENCCUBASE_PATH", str(tmp_path / "checkout"))
    monkeypatch.setenv("OUTPUT_DIR", str(out))
    return src, dst


def _link_to_file(src: Path, outside: Path) -> str:
    (src / "link.png").symlink_to(outside / "x.png")
    return "link.png"


def _link_with_other_suffix(src: Path, outside: Path) -> str:
    (src / "link.txt").symlink_to(outside / "x.png")
    return "link.txt"


def _broken_link(src: Path, outside: Path) -> str:
    (src / "gone.png").symlink_to(outside / "gone.png")
    return "gone.png"


def _linked_directory(src: Path, outside: Path) -> str:
    (src / "coupling").symlink_to(outside, target_is_directory=True)
    return "coupling"


def _linked_homebrew_image(src: Path, outside: Path) -> str:
    (src / "hb-x.png").symlink_to(outside / "x.png")
    return "hb-x.png"


def _svg_named_png(src: Path, _outside: Path) -> str:
    (src / "coupling").mkdir()
    (src / "coupling" / "b.png").write_text("<svg/>")
    return "coupling/b.png"


def _empty_file(src: Path, _outside: Path) -> str:
    (src / "empty.png").touch()
    return "empty.png"


@pytest.mark.parametrize(
    "add",
    [
        _link_to_file,
        _link_with_other_suffix,
        _broken_link,
        _linked_directory,
        _linked_homebrew_image,
        _svg_named_png,
        _empty_file,
    ],
)
def test_unexpected_source_entry_stops_the_run(
    add: Callable[[Path, Path], str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A symbolic link or a file that is no PNG is listed, and the target keeps its content."""
    src, dst = _checkout_with_images(tmp_path, monkeypatch)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.png").write_bytes(_PNG_MAGIC)
    name = add(src, outside)

    assert _EXTRACTOR.main() == 1
    assert f"  {name}  (" in capsys.readouterr().err
    assert (dst / "a.png").read_bytes() == _PNG_MAGIC + b"old"
    assert [p.name for p in dst.rglob("*")] == ["a.png"]


@pytest.mark.parametrize("linked", [_EXTRACTOR._IMAGE_SUBDIR, "config/img", "config", "."])
def test_linked_image_directory_stops_the_run(
    linked: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No directory from the document root down to the images may be a symbolic link."""
    _src, dst = _checkout_with_images(tmp_path, monkeypatch)
    directory = tmp_path / "checkout" / "www" / linked
    directory.rename(tmp_path / "elsewhere")
    directory.symlink_to(tmp_path / "elsewhere", target_is_directory=True)

    assert _EXTRACTOR.main() == 1
    assert "symbolic link" in capsys.readouterr().err
    assert (dst / "a.png").read_bytes() == _PNG_MAGIC + b"old"


def test_linked_checkout_is_accepted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """OPENCCUBASE_PATH itself may name a link: it is the folder the caller chose."""
    _src, dst = _checkout_with_images(tmp_path, monkeypatch)
    (tmp_path / "link").symlink_to(tmp_path / "checkout", target_is_directory=True)
    monkeypatch.setenv("OPENCCUBASE_PATH", str(tmp_path / "link"))
    assert _EXTRACTOR.main() == 0
    assert (dst / "a.png").read_bytes() == _PNG_MAGIC + b"new"


def test_expected_source_is_copied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same set-up without an unexpected entry succeeds and replaces the older image."""
    _src, dst = _checkout_with_images(tmp_path, monkeypatch)
    assert _EXTRACTOR.main() == 0
    assert (dst / "a.png").read_bytes() == _PNG_MAGIC + b"new"
