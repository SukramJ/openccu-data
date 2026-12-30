"""Tests for the local path of the profile extraction module."""

from __future__ import annotations

from pathlib import Path

from openccu_data.profiles import extractor as _EXTRACT

_TCL = 'set PROFILES_MAP(0) "Expert"\nset PROFILES_MAP(1) "\\${name}"\n'


def _tree(tmp_path: Path) -> Path:
    receiver = tmp_path / "www" / "config" / "easymodes" / "SWITCH"
    receiver.mkdir(parents=True)
    return receiver


def test_helper_files_are_not_senders(tmp_path: Path) -> None:
    receiver = _tree(tmp_path)
    for stem in ("KEY", "TEMPLATE", "getOutputBehaviour"):
        (receiver / f"{stem}.tcl").write_text(_TCL, encoding="utf-8")
    assert list(_EXTRACT._parse_receiver_local(openccubase_path=tmp_path, receiver_type="SWITCH")) == ["KEY"]


def test_latin1_file_keeps_its_characters(tmp_path: Path) -> None:
    path = tmp_path / "KEY.txt"
    path.write_bytes("Schließen".encode("iso-8859-1"))
    assert _EXTRACT._read_file(path) == "Schließen"
