"""Guard: extracted display strings hold no HTML tag, and text in angle brackets survives."""

from __future__ import annotations

from collections.abc import Callable
import gzip
import json
from pathlib import Path
import re
from typing import Any

import pytest

from openccu_data.easymodes import extractor as easymodes
from openccu_data.profiles import extractor as profiles
from openccu_data.translations import extractor as translations

_DATA = Path(__file__).resolve().parent.parent / "openccu_data" / "data"

# Anything that starts like a tag, closed or cut off by the end of the text.
# Wider than the rule of the extractors on purpose: it knows no element names.
_TAG_LIKE_RE = re.compile(r"<(?:[/?]?[a-zA-Z]|!)[^<>]*(?:>|$)")

# Placeholders in angle brackets that are part of the text.
_PLACEHOLDERS = frozenset(
    {"<Trennzeichen>", "<separator>", "<Deaktiviert>", "<disabled>", "<Systemvorgabe>", "<default>"}
)


def _easymode_description(text: str) -> str:
    """Return the description the easymode extractor reads from a TCL file."""
    tcl = f'set PROFILES_MAP(1) "\\${{on}}"\nset PROFILE_1(UI_DESCRIPTION) "{text}"\n'
    result: str = easymodes.parse_tcl_easymode(tcl)["profiles"][0].get("description", "")
    return result


_CLEANERS = [
    pytest.param(translations.clean_value, id="translations"),
    pytest.param(translations.clean_value_markdown, id="translations-help"),
    pytest.param(profiles._strip_html, id="profiles"),
    pytest.param(_easymode_description, id="easymodes"),
]


@pytest.mark.parametrize("clean", _CLEANERS)
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # A tag written with character references is a tag once they are decoded.
        ("on &lt;script&gt;x&lt;/script&gt; off", "on x off"),
        ("on &#60;img src=x onerror=y&#62;off", "on off"),
        ("on <SPAN CLASS='a'>x</SPAN> off", "on x off"),
        ("on <a title='x>y'>x</a> off", "on x off"),
        # Removing a tag must not leave a new one behind.
        ("on <<b>script>x off", "on x off"),
        ("on <!-- note -->off", "on off"),
        # An element the list does not know, but with an attribute.
        ("on <x-y onclick=z>off", "on off"),
        # Cut off before the closing bracket.
        ("on <span style=", "on"),
        ("on &lt;span style=", "on"),
        ("on <a href='x", "on"),
        ("on <b>x</b", "on x"),
        # Text, not HTML.
        ("Name<Trennzeichen>Nummer", "Name<Trennzeichen>Nummer"),
        ("Name&lt;separator&gt;number", "Name<separator>number"),
        ("Wert >= A AUS / Wert < B - EIN", "Wert >= A AUS / Wert < B - EIN"),
        ("symbols < and >", "symbols < and >"),
        ("wenn A<B dann", "wenn A<B dann"),
        ("U<I max", "U<I max"),
        ("Input<Output", "Input<Output"),
        ("P<Q", "P<Q"),
        ("wenn A&lt;B dann x=1", "wenn A<B dann x=1"),
        ("a &lt; b und c &gt; d", "a < b und c > d"),
    ],
)
def test_tags_go_and_text_stays(clean: Callable[[str], str], raw: str, expected: str) -> None:
    """Only HTML is removed, whether it is written plainly or with character references."""
    assert clean(raw) == expected


def test_the_extractors_use_one_rule() -> None:
    """The extractors share no module, so each has a copy of the rule; the copies are equal."""
    assert easymodes._HTML_TAG_RE == translations._HTML_TAG_RE == profiles._HTML_TAG_RE


def test_pname_value_with_a_variable_inside_a_tag() -> None:
    """A string that goes on after a variable inside a tag is read to its end."""
    content = r"""
    "help_kind_of" : "<div>Bei <span style=" +bold+ ">\"minimal\"</span> ist, <span style="+ x +">so</span>.</div>",
    "help_range" : "Der Bereich reicht von " +min+ " - " +max+ "<br/>.",
    "next" : "Weiter"
    """
    assert translations.parse_pname_file(content) == {
        "help_kind_of": 'Bei "minimal" ist, so.',
        "help_range": "Der Bereich reicht von",
        "next": "Weiter",
    }


def _strings(node: Any, path: str = "") -> list[tuple[str, str]]:
    """Collect every string value in a decoded JSON document with its path."""
    if isinstance(node, dict):
        return [s for k, v in node.items() for s in _strings(v, f"{path}/{k}")]
    if isinstance(node, list):
        return [s for i, v in enumerate(node) for s in _strings(v, f"{path}/{i}")]
    return [(path, node)] if isinstance(node, str) else []


def _artefacts() -> list[Path]:
    return [
        p for pattern in ("*.json.gz", "translation_custom/*.json", "profiles/*.json*") for p in _DATA.glob(pattern)
    ]


@pytest.mark.parametrize("path", sorted(_artefacts()), ids=lambda p: p.name)
def test_artefact_carries_no_html_tag(path: Path) -> None:
    """No shipped text holds a tag, complete or cut."""
    raw = path.read_bytes()
    document = json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)
    offenders = {
        key: tag for key, text in _strings(document) for tag in _TAG_LIKE_RE.findall(text) if tag not in _PLACEHOLDERS
    }
    assert not offenders, f"{len(offenders)} text(s) with a tag, e.g. {list(offenders.items())[:3]}"


def test_placeholder_texts_are_there() -> None:
    """The texts with a placeholder in angle brackets are still in the archive."""
    archive = json.loads(gzip.decompress((_DATA / "translation_extract.json.gz").read_bytes()))
    key = "generaldevicerenamechannelhint"
    assert "Gerätename<Trennzeichen>Kanalnummer" in archive["ui_labels_de"][key]
    assert "device_name<separator>channel_number" in archive["ui_labels_en"][key]


def test_artefact_list_is_not_empty() -> None:
    """Guard the guard: a glob that matches nothing would pass vacuously."""
    assert len(_artefacts()) > 60
