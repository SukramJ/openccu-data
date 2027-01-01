"""A regeneration from an incomplete source, or one that is interrupted, leaves the artifacts as they are."""

from __future__ import annotations

from collections.abc import Callable
import gzip
import json
from pathlib import Path
import re
import shutil
from typing import Any

import pytest

from openccu_data.device_images import extractor as device_images
from openccu_data.easymodes import extractor as easymodes
from openccu_data.extraction import decode, refuse_shrunk, replace_file, shrunk, unquote_windows
from openccu_data.profiles import extractor as profiles
from openccu_data.translations import extractor as translations

_PNG = b"\x89PNG\r\n\x1a\n"
_DATA = Path(easymodes._DEFAULT_OUTPUT_DIR)

_DIALOGS = """
proc getFirst {chn p descr} {
    set param FIRST
}
  proc getSecond {chn p {url ""} {address ""}} {
    set param SECOND_A
    set param SECOND_B
}
proc _helper {x} {
    set param FOREIGN
}
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Name a small checkout and an output directory with the result of a first complete run."""
    config = tmp_path / "checkout" / "www" / "config"
    modes = config / "easymodes"
    _write(
        modes / "etc" / "options.tcl", '    "POWERUP_JUMPTARGET" {\n      set options(0) "\\${stringTableOff}"\n    }\n'
    )
    for receiver in ("DIMMER", "SWITCH"):
        _write(modes / receiver / "KEY.tcl", 'set PROFILES_MAP(1) "\\${profile_on}"\nset PROFILE_1(SHORT_ON_TIME) 1\n')
        for locale, name in (("en", "On"), ("de", "Ein")):
            _write(modes / receiver / "localization" / locale / "KEY.txt", f'"profile_on" : "{name}"\n')
    _write(modes / "etc" / "hmipChannelConfigDialogs.tcl", _DIALOGS)
    for channel_type, function in (("FIRST", "getFirst"), ("SECOND", "getSecond")):
        _write(modes / "hmip" / f"{channel_type}.tcl", f"append html [{function} $chn p descr]\n")
    _write(config / "stringtable_de.txt", "LEVEL\t${stringTableLevel}\n")
    for locale in ("de", "en"):
        for js_file in translations._JS_FILES:
            _write(
                tmp_path / "checkout" / "www" / translations._JS_LANG_DIR.format(locale=locale) / js_file,
                f'jQuery.extend(true, langJSON, {{"{locale}": {{"stringTableLevel": "L", "{js_file}": "x"}}}});\n',
            )
    images = tmp_path / "checkout" / "www" / device_images._IMAGE_SUBDIR
    images.mkdir(parents=True)
    for name in ("a.png", "b.png"):
        (images / name).write_bytes(_PNG + name.encode())

    for module in (easymodes, translations, profiles, device_images):
        monkeypatch.setattr(module, "_load_dotenv", lambda _path: None)
    monkeypatch.delenv("CCU_URL", raising=False)
    monkeypatch.delenv("RECEIVERS", raising=False)
    monkeypatch.setenv("OPENCCUBASE_PATH", str(tmp_path / "checkout"))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    # The checkout is much smaller than the packaged data, which a first run is compared with
    monkeypatch.setenv("ALLOW_SHRINK", "1")
    for module in (easymodes, translations, profiles):
        assert module.main() == 0
    (tmp_path / "out" / "device_images" / "250").mkdir(parents=True)
    shutil.copyfile(images / "a.png", tmp_path / "out" / "device_images" / "250" / "a.png")
    shutil.copyfile(images / "b.png", tmp_path / "out" / "device_images" / "250" / "b.png")
    monkeypatch.delenv("ALLOW_SHRINK")
    return config


def _content(path: Path) -> dict[str, bytes]:
    return {str(file.relative_to(path)): file.read_bytes() for file in sorted(path.rglob("*")) if file.is_file()}


def _remove(pattern: str) -> Callable[[Path], None]:
    def change(config: Path) -> None:
        paths = list(config.parent.glob(pattern))
        assert paths, pattern
        for path in paths:
            shutil.rmtree(path) if path.is_dir() else path.unlink()

    return change


def _replace(pattern: str, old: str, new: str) -> Callable[[Path], None]:
    def change(config: Path) -> None:
        paths = list(config.parent.glob(pattern))
        assert paths, pattern
        for path in paths:
            text = path.read_text(encoding="utf-8")
            assert old in text
            path.write_text(text.replace(old, new), encoding="utf-8")

    return change


@pytest.mark.parametrize(
    ("module", "change"),
    [
        (easymodes, _remove("config/easymodes/etc/options.tcl")),
        (easymodes, _remove("config/easymodes/etc/hmipChannelConfigDialogs.tcl")),
        (easymodes, _remove("config/easymodes/hmip")),
        (easymodes, _remove("config/easymodes/hmip/SECOND.tcl")),
        (profiles, _remove("config/easymodes/SWITCH/localization/de/KEY.txt")),
        (profiles, _remove("config/easymodes/SWITCH/localization/en/KEY.txt")),
        (easymodes, _replace("config/easymodes/etc/hmip*.tcl", "proc getSecond", "proc getRenamed")),
        (translations, _replace("**/translate.lang.js", "langJSON", "langRenamed")),
        (translations, _replace("**/translate.lang.js", "}}", "}")),
        (translations, _remove("**/lang/en")),
        (translations, _replace("config/stringtable_de.txt", "\t", " ")),
        (profiles, _remove("config/easymodes/SWITCH")),
        (profiles, _remove("config/easymodes/*/localization/en")),
        (device_images, _remove("config/img/devices/250/b.png")),
    ],
)
def test_incomplete_source(
    module: Any, change: Callable[[Path], None], config: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Less data than before is an error that names what is missing, and nothing is written."""
    if module is device_images:
        archive = {"device_icons": {"m": "a.png"}}
        (tmp_path / "out" / "translation_extract.json.gz").write_bytes(gzip.compress(json.dumps(archive).encode()))
    before = _content(tmp_path / "out")
    change(config)
    assert module.main() == 1
    assert "ERROR" in capsys.readouterr().err
    assert _content(tmp_path / "out") == before


def test_accepted_removal(config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A receiver type that is really gone leaves no file behind."""
    _remove("config/easymodes/SWITCH")(config)
    monkeypatch.setenv("ALLOW_SHRINK", "1")
    assert profiles.main() == 0
    names = [path.name for path in (tmp_path / "out" / "profiles").glob("*.json.gz")]
    assert names == ["DIMMER.json.gz"]
    assert (tmp_path / "out" / "easymode_extract.json.gz").is_file()


def test_selected_receivers(config: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A run for one receiver type keeps the files of the others, and a wrong name is an error."""
    monkeypatch.setenv("RECEIVERS", "DIMMER")
    before = _content(tmp_path / "out")
    assert profiles.main() == 0
    assert _content(tmp_path / "out") == before
    monkeypatch.setenv("RECEIVERS", "DIMER")
    assert profiles.main() == 1


def test_interrupted_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A write that fails leaves the former file and no remains."""
    target = tmp_path / "file"
    target.write_bytes(b"former")

    def _full(path: Path, content: bytes) -> int:
        with path.open("wb") as file:
            file.write(content[:2])
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_bytes", _full)
    with pytest.raises(OSError, match="No space"):
        replace_file(target, b"new content")
    assert [path.name for path in tmp_path.iterdir()] == ["file"]
    assert target.read_bytes() == b"former"


def test_shrunk() -> None:
    former = {"a": ["x", "y"], "b": ["z"], "c": list("123456")}
    assert shrunk(former=former, new={"a": ["y", "new", "more"]}) == [
        "a: 1 of 2 missing: x",
        "b: 1 of 1 missing: z",
        "c: 6 of 6 missing: 1, 2, 3, 4, 5, ...",
    ]
    assert not refuse_shrunk(former={"a": ["x"]}, new={"a": ["x", "y"], "b": ["z"]})


def test_profile_texts_have_no_escapes() -> None:
    """The sources write some umlauts as percent escapes."""
    assert profiles._parse_loc_content('"text" : "Bei Bet%E4tigung zu 50 %"') == {"text": "Bei Betätigung zu 50 %"}


def test_image_renamed_in_case_only(tmp_path: Path) -> None:
    """The new name is there afterwards, also on a file system that ignores case."""
    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    target.mkdir()
    (source / "100_RC.png").write_bytes(_PNG)
    (target / "100_rc.png").write_bytes(_PNG)
    assert device_images.copy_images(source, target) == ["100_RC.png"]
    assert [path.name for path in target.iterdir()] == ["100_RC.png"]


def test_dialogs_are_split_at_every_proc(config: Path) -> None:
    """A proc with default arguments, an indented one and a helper each end the one before."""
    metadata, _ = easymodes.load_local(config.parent.parent)
    orders = {
        name: entry["sender_types"]["_MASTER"]["parameter_order"]
        for name, entry in metadata.items()
        if "_MASTER" in entry["sender_types"]
    }
    assert orders == {"FIRST": ["FIRST"], "SECOND": ["SECOND_A", "SECOND_B"]}


def test_options_that_depend_on_a_branch() -> None:
    """Two texts for one value mean that another parameter decides, so none of them is given."""
    branch = """
proc getX {chn p} {
    set param MODE
      set options(0) "\\${optionFirst}"
      append html "[getOptionBox '$param' options 0 $chn $prn]"
    set param DEPENDS
      if {$mode == 1} {
        set options(0) "\\${optionDrying}"
      } else {
        set options(0) "\\${optionHeating}"
      }
      append html "[getOptionBox '$param' options 0 $chn $prn]"
}
"""
    assert easymodes.parse_hmip_channel_dialogs(branch)["getX"]["inline_options"] == {"MODE": {0: "optionFirst"}}


def test_decoding() -> None:
    assert decode("„ä“".encode()) == "„ä“"
    assert decode(b"\x93\xe4\x94 \x81") == "“ä” \x81"
    assert unquote_windows("%E4 %93x%94 100 % 5%") == "ä “x” 100 % 5%"


def test_no_control_characters_in_the_data() -> None:
    """A text that was decoded wrongly shows up as control characters."""
    for path in [*_DATA.glob("*.json.gz"), *(_DATA / "profiles").glob("*.json.gz")]:
        text = gzip.decompress(path.read_bytes()).decode("utf-8")
        assert re.findall(r".{0,20}[\x80-\x9f\ufffd].{0,20}", text) == [], path.name
