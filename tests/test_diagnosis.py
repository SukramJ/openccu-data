"""Tests for the backend-neutral diagnosis object and its open set."""

from __future__ import annotations

import copy
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest

from openccu_data.diagnosis import DiagnosisObject, DiagnosisScope, DiagnosisSet
from openccu_data.diagnosis_catalog import diagnosis_catalog

# Shaped after openccu-loom's `Diagnosis` schema (assets/openapi.yaml): every
# required field, the optional ones set, `since` in the nanosecond RFC 3339
# form Go's encoding/json writes.
WIRE: dict[str, Any] = {
    "key": "ccu1/ccu-reachability/ccu1-HmIP-RF",
    "code": "ccu-internal-error",
    "parent": [],
    "kind": "ccu-reachability",
    "severity": "error",
    "responsibility": "ccu",
    "shared": [],
    "likely": False,
    "scope": {"central": "ccu1", "interface_id": "ccu1-HmIP-RF"},
    "placeholders": {"central": "ccu1", "interface_id": "ccu1-HmIP-RF"},
    "report_id": "r-1",
    "state": "open",
    "since": "2026-12-16T20:30:33.123456789Z",
}


def _wire(**changes: Any) -> dict[str, Any]:
    raw = copy.deepcopy(WIRE)
    raw.update(changes)
    return raw


def _obj(key: str, code: str = "ccu-unreachable", state: str = "open") -> DiagnosisObject:
    return DiagnosisObject.from_wire(_wire(key=key, code=code, state=state, scope={"central": "ccu1"}, report_id=None))


def test_from_wire_reads_every_field() -> None:
    d = DiagnosisObject.from_wire(WIRE)
    assert d.key == WIRE["key"]
    assert d.code == "ccu-internal-error"
    assert d.parent == ()
    assert d.severity == "error"
    assert d.responsibility == "ccu"
    assert d.scope == DiagnosisScope(central="ccu1", interface_id="ccu1-HmIP-RF")
    assert d.placeholders == {"central": "ccu1", "interface_id": "ccu1-HmIP-RF"}
    assert d.report_id == "r-1"
    assert d.is_open
    assert d.since == datetime(2026, 12, 16, 20, 30, 33, 123456, tzinfo=UTC)


def test_wire_round_trip() -> None:
    d = DiagnosisObject.from_wire(WIRE)
    again = DiagnosisObject.from_wire(d.to_wire())
    assert again == d
    wire = d.to_wire()
    assert wire["since"] == "2026-12-16T20:30:33.123456Z"
    assert set(wire) == set(WIRE)


def test_to_wire_leaves_absent_optionals_out() -> None:
    wire = _obj("k").to_wire()
    assert "report_id" not in wire
    assert wire["scope"] == {"central": "ccu1"}


def test_from_wire_ignores_unknown_fields() -> None:
    assert DiagnosisObject.from_wire(_wire(future_field=1)) == DiagnosisObject.from_wire(WIRE)


def test_equal_input_gives_equal_objects() -> None:
    """Two backends handing over the same input produce objects that compare equal."""
    assert DiagnosisObject.from_wire(WIRE) == DiagnosisObject.from_wire(copy.deepcopy(WIRE))
    assert DiagnosisObject.from_wire(WIRE) != DiagnosisObject.from_wire(_wire(code="ccu-unreachable"))


def test_placeholders_are_read_only() -> None:
    d = DiagnosisObject.from_wire(WIRE)
    with pytest.raises(TypeError):
        d.placeholders["central"] = "x"  # type: ignore[index]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("key", ""),
        ("code", None),
        ("severity", None),
        ("severity", ["error"]),
        ("responsibility", 1),
        ("shared", "user"),
        ("likely", "no"),
        ("state", "closed"),
        ("since", "yesterday"),
        ("since", "2026-12-16T20:30:33"),
        ("since", "0001-01-01T00:00:00+01:00"),
        ("scope", {"interface_id": "x"}),
        ("placeholders", {"central": 1}),
        ("parent", "ccu-unreachable"),
    ],
)
def test_from_wire_rejects_malformed(field: str, value: Any) -> None:
    with pytest.raises(ValueError, match=field):
        DiagnosisObject.from_wire(_wire(**{field: value}))


def test_from_wire_takes_values_of_a_newer_producer() -> None:
    """A condition stays open and visible when its producer rates it with a value this release does not know."""
    diagnosis = DiagnosisObject.from_wire(
        _wire(severity="info", responsibility="someone", shared=["user", "someone", "ccu"])
    )
    assert diagnosis.is_open
    assert diagnosis.severity == "error"
    assert diagnosis.responsibility == "open"
    assert diagnosis.shared == ("user", "ccu")


def test_catalogue_facts_are_valid_wire_values() -> None:
    """Every catalogue code's facts parse as a diagnosis object, so no producer can emit one the type rejects."""
    for code, entry in diagnosis_catalog().codes.items():
        DiagnosisObject.from_wire(
            _wire(
                code=code,
                parent=list(diagnosis_catalog().ancestors(code)),
                severity=entry.severity,
                responsibility=entry.responsibility,
                shared=list(entry.shared),
                likely=entry.likely,
            )
        )


def test_snapshot_load_opens_every_entry() -> None:
    s = DiagnosisSet()
    a, b = _obj("a"), _obj("b", "ccu-auth-refused")
    assert s.replace([a, b]) == (a, b)
    assert dict(s.open) == {"a": a, "b": b}


def test_snapshot_ignores_cleared_entries() -> None:
    s = DiagnosisSet()
    assert s.replace([_obj("a", state="cleared")]) == ()
    assert not s.open


def test_apply_open_then_cleared() -> None:
    s = DiagnosisSet()
    a = _obj("a")
    assert s.apply(a)
    assert not s.apply(a)
    assert s.apply(_obj("a", state="cleared"))
    assert not s.open
    assert not s.apply(_obj("a", state="cleared"))


def test_apply_code_change_on_the_same_key_replaces() -> None:
    s = DiagnosisSet()
    s.apply(_obj("a", "ccu-unreachable"))
    assert s.apply(_obj("a", "ccu-not-answering"))
    assert [d.code for d in s.open.values()] == ["ccu-not-answering"]


def test_reconnect_snapshot_heals_a_missed_change() -> None:
    """A clear missed while disconnected surfaces as cleared; a missed open as open."""
    s = DiagnosisSet()
    a, b, c = _obj("a"), _obj("b"), _obj("c")
    s.replace([a, b])
    # Disconnected: a cleared, c opened, b changed code; none of the broadcasts arrived.
    b2 = _obj("b", "ccu-not-answering")
    changes = s.replace([b2, c])
    assert changes == (replace(a, state="cleared"), b2, c)
    assert dict(s.open) == {"b": b2, "c": c}


def test_unchanged_snapshot_reports_nothing() -> None:
    s = DiagnosisSet()
    s.replace([_obj("a")])
    assert s.replace([_obj("a")]) == ()
