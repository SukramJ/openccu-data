"""Tests for the one source the extractors read: a local checkout named by OPENCCUBASE_PATH."""

from __future__ import annotations

from pathlib import Path
from types import ModuleType
from typing import Any
import urllib.request

import pytest

from openccu_data.easymodes import extractor as easymodes
from openccu_data.profiles import extractor as profiles
from openccu_data.translations import extractor as translations

_EXTRACTORS = [easymodes, profiles, translations]

_PROFILE_TCL = 'set PROFILES_MAP(1) "\\${profile_on}"\nset PROFILE_1(SHORT_ON_TIME) 1\n'
_OPTIONS_TCL = '"POWERUP_JUMPTARGET" {\n  set options(0) "\\${stringTableOff}"\n}\n'


@pytest.fixture
def _checkout(requests: list[Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Name a minimal checkout that all three extractors can read in OPENCCUBASE_PATH."""
    config = tmp_path / "checkout" / "www" / "config"
    (config / "easymodes" / "etc").mkdir(parents=True)
    (config / "easymodes" / "etc" / "options.tcl").write_text(_OPTIONS_TCL, encoding="utf-8")
    (config / "easymodes" / "DIMMER").mkdir()
    (config / "easymodes" / "DIMMER" / "KEY.tcl").write_text(_PROFILE_TCL, encoding="utf-8")
    (config / "stringtable_de.txt").write_text("LEVEL\t${stringTableLevel}\n", encoding="utf-8")
    monkeypatch.setenv("OPENCCUBASE_PATH", str(tmp_path / "checkout"))


@pytest.fixture
def requests(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[Any]:
    """Isolate the environment and record every HTTP request instead of sending it."""
    sent: list[Any] = []

    def _urlopen(request: Any, *_args: Any, **_kwargs: Any) -> Any:
        sent.append(request)
        raise OSError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", _urlopen)
    for name in ("OPENCCUBASE_PATH", "CCU_URL", "RECEIVERS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    # The minimal checkout gives less than the packaged data
    monkeypatch.setenv("ALLOW_SHRINK", "1")
    for module in _EXTRACTORS:
        monkeypatch.setattr(module, "_load_dotenv", lambda _path: None)
    return sent


@pytest.mark.parametrize("module", _EXTRACTORS, ids=lambda m: m.__name__.split(".")[1])
def test_ccu_url_alone_is_an_error(
    module: ModuleType,
    requests: list[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Without a checkout the run fails, says CCU_URL is not supported and writes nothing."""
    monkeypatch.setenv("CCU_URL", "https://ccu.example")
    assert module.main() == 1
    err = capsys.readouterr().err
    assert "CCU_URL is no longer supported" in err
    assert "ERROR: Set OPENCCUBASE_PATH" in err
    assert requests == []
    assert not (tmp_path / "out").exists()


@pytest.mark.usefixtures("_checkout")
@pytest.mark.parametrize("module", _EXTRACTORS, ids=lambda m: m.__name__.split(".")[1])
def test_ccu_url_is_ignored_next_to_a_checkout(
    module: ModuleType,
    requests: list[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """With both set, the checkout is read, a notice is printed and no request goes out."""
    monkeypatch.setenv("CCU_URL", "https://ccu.example")
    assert module.main() == 0
    assert "CCU_URL is no longer supported" in capsys.readouterr().err
    assert requests == []
    assert list((tmp_path / "out").iterdir())


@pytest.mark.usefixtures("_checkout")
@pytest.mark.parametrize("ccu_url", [None, ""])
@pytest.mark.parametrize("module", _EXTRACTORS, ids=lambda m: m.__name__.split(".")[1])
def test_no_notice_without_ccu_url(
    module: ModuleType,
    ccu_url: str | None,
    requests: list[Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An unset or empty CCU_URL prints nothing about it."""
    if ccu_url is not None:
        monkeypatch.setenv("CCU_URL", ccu_url)
    assert module.main() == 0
    assert "CCU_URL" not in capsys.readouterr().err
    assert requests == []
