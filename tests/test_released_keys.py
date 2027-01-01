"""Consumers keep working with newer data: nothing they know is removed, and damage is reported as documented."""

from __future__ import annotations

from collections.abc import Callable, Mapping
import copy
import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from openccu_data import device_semantics
from openccu_data.diagnosis_catalog import (
    parse_diagnosis_catalog,
    parse_redaction_rules,
    raw_diagnosis_catalog,
    raw_redaction_rules,
)
from openccu_data.feature_catalog import parse_feature_catalog, raw_feature_catalog

_ROOT = Path(__file__).resolve().parent.parent


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("released_keys", _ROOT / "script" / "released_keys.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_no_released_key_is_missing() -> None:
    """
    A key that was released stays as long as schema_version does.

    After an addition run ``python script/released_keys.py``. A removal needs
    ``--accept-removals`` and a line in the changelog that tells consumers.
    """
    script = _script()
    released = json.loads(script.LEDGER.read_text(encoding="utf-8"))
    current = script.collect()
    assert script.removed(released=released, current=current) == []
    assert released == current, "new keys: run python script/released_keys.py"


def test_removed_keys_are_found() -> None:
    script = _script()
    released = {"a": ["x", "y"], "b": ["z"]}
    assert script.removed(released=released, current={"a": ["y", "new"], "c": []}) == ["a: x", "b: z"]


_DOCUMENTS: dict[str, tuple[Callable[[], dict[str, Any]], Callable[[Mapping[str, Any]], Any]]] = {
    "feature_catalog": (raw_feature_catalog, parse_feature_catalog),
    "diagnosis_catalog": (raw_diagnosis_catalog, parse_diagnosis_catalog),
    "redaction_rules": (raw_redaction_rules, parse_redaction_rules),
}


@pytest.mark.parametrize("document", list(_DOCUMENTS))
@pytest.mark.parametrize("damage", ["missing", "null", "number"])
def test_damaged_document_is_a_value_error(document: str, damage: str) -> None:
    """The loaders promise a ValueError, which is what a consumer can catch."""
    load, parse = _DOCUMENTS[document]
    raw = load()
    for key in raw:
        if key.startswith("_") or key == "secrets" or (damage == "number" and key == "known_identifier_min_length"):
            continue
        damaged = copy.deepcopy(raw)
        if damage == "missing":
            del damaged[key]
        else:
            damaged[key] = None if damage == "null" else 7
        with pytest.raises(ValueError):  # noqa: PT011 - the kind of the error is the promise
            parse(damaged)


@pytest.mark.parametrize("content", ["[]", "null", '{"doorbell_models": 1}', '{"doorbell_models": [1]}', "{"])
def test_damaged_device_semantics(content: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "device_semantics.json").write_text(content, encoding="utf-8")
    monkeypatch.setattr(device_semantics, "files", lambda _package: tmp_path)
    device_semantics._load.cache_clear()
    with pytest.raises(ValueError):  # noqa: PT011
        device_semantics.doorbell_models()
    device_semantics._load.cache_clear()


def test_damaged_entry_is_a_value_error() -> None:
    """The same inside an entry."""
    raw = raw_diagnosis_catalog()
    code = next(iter(raw["codes"]))
    for key in raw["codes"][code]:
        if key.startswith("_") or key in {"action", "learn_more_url", "shared"}:
            continue
        damaged = copy.deepcopy(raw)
        del damaged["codes"][code][key]
        with pytest.raises(ValueError):  # noqa: PT011
            parse_diagnosis_catalog(damaged)


def test_child_declares_the_placeholders_of_its_parent() -> None:
    """A consumer that does not know the child shows the parent's text with the child's placeholders."""
    raw = raw_diagnosis_catalog()
    parent = next(
        code for code, entry in raw["codes"].items() if entry["placeholders"] and "{" in str(entry["summary"])
    )
    child = copy.deepcopy(raw["codes"][parent])
    child |= {"parent": parent, "placeholders": [], "summary": {"en": "x", "de": "x"}}
    child["steps"] = [{"id": "x", "text": {"en": "x", "de": "x"}}]
    raw["codes"]["new-child"] = child
    with pytest.raises(ValueError, match=r"new-child.*placeholders"):
        parse_diagnosis_catalog(raw)
    child["placeholders"] = list(raw["codes"][parent]["placeholders"])
    parse_diagnosis_catalog(raw)
