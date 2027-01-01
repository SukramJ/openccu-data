"""The backend-neutral CCU diagnosis object and its open set.

openccu-loom ADR 0098 point 8: a consumer such as homematicip_local reads
one diagnosis object, whichever backend produced it, so the type lives
here, next to the catalogue that gives its codes meaning, and not in a
backend. Its fields are those of openccu-loom's wire form (the
``Diagnosis`` schema of ``assets/openapi.yaml``, the item of
``GET /api/v1/diagnoses`` and the payload of the ``diagnosis.changed``
broadcast); :meth:`DiagnosisObject.from_wire` and
:meth:`DiagnosisObject.to_wire` are that form.

The object carries no text. ``code`` and its ``parent`` chain name
catalogue entries, ``placeholders`` hold the values their texts take.

Consumers reconcile against the **open set**, never against one change's
state (ADR 0098 point 2). :class:`DiagnosisSet` holds that set: it takes a
full snapshot with :meth:`DiagnosisSet.replace` and single changes with
:meth:`DiagnosisSet.apply`, and both report what changed, with a key that
left the set reported as ``cleared``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Final, Literal, cast, get_args

from openccu_data.diagnosis_catalog import RESPONSIBILITIES, SEVERITIES, Responsibility, Severity

type DiagnosisLifecycle = Literal["open", "cleared"]

# What a rating of a newer producer is read as
UNKNOWN_SEVERITY: Final[Severity] = "error"
UNKNOWN_RESPONSIBILITY: Final[Responsibility] = "open"

LIFECYCLES: Final[frozenset[str]] = frozenset(get_args(DiagnosisLifecycle.__value__))


@dataclass(frozen=True, slots=True, kw_only=True)
class DiagnosisScope:
    """What a diagnosis is about: a central, optionally one interface or one device of it."""

    central: str
    interface_id: str | None = None
    device: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DiagnosisObject:
    """
    One diagnosis of a central: a condition with a lifecycle and one primary code.

    ``key`` identifies the condition for as long as it holds, across code
    changes; a key holds at most one code at a time. ``parent`` is the
    ancestor chain of ``code``, nearest first: a consumer that does not know
    ``code`` shows the nearest ancestor it knows. ``severity``,
    ``responsibility``, ``shared`` and ``likely`` are the catalogue's facts
    for ``code`` at the time the producer raised it.
    """

    key: str
    code: str
    parent: tuple[str, ...]
    kind: str
    severity: Severity
    responsibility: Responsibility
    shared: tuple[Responsibility, ...]
    likely: bool
    scope: DiagnosisScope
    placeholders: Mapping[str, str] = field(hash=False)
    state: DiagnosisLifecycle
    since: datetime
    report_id: str | None = None

    @property
    def is_open(self) -> bool:
        """Return whether the condition holds."""
        return self.state == "open"

    @classmethod
    def from_wire(cls, raw: Mapping[str, Any]) -> DiagnosisObject:
        """
        Parse the wire form; raise :class:`ValueError` on a malformed object.

        A field the wire form does not know is ignored, so a producer can
        add one without breaking an older consumer. The same holds for a
        rating: an unknown ``severity`` becomes ``error``, an unknown
        ``responsibility`` becomes ``open``, and an unknown entry of
        ``shared`` is left out. Refusing the object would close a condition
        that still holds.
        """
        scope = _mapping(raw.get("scope"), "scope")
        return cls(
            key=_str(raw.get("key"), "key"),
            code=_str(raw.get("code"), "code"),
            parent=_strs(raw.get("parent"), "parent"),
            kind=_str(raw.get("kind"), "kind"),
            severity=cast(Severity, _known(raw.get("severity"), SEVERITIES, "severity", UNKNOWN_SEVERITY)),
            responsibility=cast(
                Responsibility,
                _known(raw.get("responsibility"), RESPONSIBILITIES, "responsibility", UNKNOWN_RESPONSIBILITY),
            ),
            shared=tuple(cast(Responsibility, v) for v in _strs(raw.get("shared"), "shared") if v in RESPONSIBILITIES),
            likely=_bool(raw.get("likely"), "likely"),
            scope=DiagnosisScope(
                central=_str(scope.get("central"), "scope.central"),
                interface_id=_optional_str(scope.get("interface_id"), "scope.interface_id"),
                device=_optional_str(scope.get("device"), "scope.device"),
            ),
            placeholders=MappingProxyType(
                {
                    _str(k, "placeholders key"): _str(v, f"placeholders.{k}")
                    for k, v in _mapping(raw.get("placeholders"), "placeholders").items()
                }
            ),
            state=cast(DiagnosisLifecycle, _one_of(raw.get("state"), LIFECYCLES, "state")),
            since=_time(raw.get("since"), "since"),
            report_id=_optional_str(raw.get("report_id"), "report_id"),
        )

    def to_wire(self) -> dict[str, Any]:
        """Return the wire form; an absent optional field is left out, lists are never null."""
        scope: dict[str, str] = {"central": self.scope.central}
        if self.scope.interface_id:
            scope["interface_id"] = self.scope.interface_id
        if self.scope.device:
            scope["device"] = self.scope.device
        wire: dict[str, Any] = {
            "key": self.key,
            "code": self.code,
            "parent": list(self.parent),
            "kind": self.kind,
            "severity": self.severity,
            "responsibility": self.responsibility,
            "shared": list(self.shared),
            "likely": self.likely,
            "scope": scope,
            "placeholders": dict(self.placeholders),
            "state": self.state,
            "since": self.since.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        }
        if self.report_id:
            wire["report_id"] = self.report_id
        return wire


class DiagnosisSet:
    """
    The open diagnoses of one source, keyed by ``key``.

    Not thread-safe: one owner feeds it, typically the task that reads the
    producer's snapshot and its change stream in order.
    """

    __slots__ = ("_open",)

    def __init__(self) -> None:
        """Start empty."""
        self._open: dict[str, DiagnosisObject] = {}

    @property
    def open(self) -> Mapping[str, DiagnosisObject]:
        """Return the open set, keyed by ``key``; a read-only view."""
        return MappingProxyType(self._open)

    def replace(self, snapshot: Iterable[DiagnosisObject]) -> tuple[DiagnosisObject, ...]:
        """
        Take ``snapshot`` as the whole open set and return what changed.

        A key missing from the snapshot is reported as its last object with
        state ``cleared``: it closed while this set was not listening (a
        missed change heals here). A key whose object differs is reported
        with the snapshot's object. Cleared objects in the snapshot are
        ignored; the open set holds open ones only.
        """
        fresh = {d.key: d for d in snapshot if d.is_open}
        changes = [replace(old, state="cleared") for key, old in self._open.items() if key not in fresh]
        changes.extend(d for key, d in fresh.items() if self._open.get(key) != d)
        self._open = fresh
        return tuple(changes)

    def apply(self, change: DiagnosisObject) -> bool:
        """
        Apply one change: open (or a code change on the same key) sets the key, cleared removes it.

        Return whether the open set changed.
        """
        if change.is_open:
            if self._open.get(change.key) == change:
                return False
            self._open[change.key] = change
            return True
        return self._open.pop(change.key, None) is not None


def _mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{where}: expected an object, got {type(value).__name__}")
    return value


def _str(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{where}: expected a non-empty string, got {value!r}")
    return value


def _optional_str(value: Any, where: str) -> str | None:
    if value is None or value == "":
        return None
    return _str(value, where)


def _strs(value: Any, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ValueError(f"{where}: expected a list, got {type(value).__name__}")
    return tuple(_str(v, where) for v in value)


def _bool(value: Any, where: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{where}: expected a boolean, got {value!r}")
    return value


def _one_of(value: Any, allowed: frozenset[str], where: str) -> str:
    if value not in allowed:
        raise ValueError(f"{where}: {value!r} is not one of {sorted(allowed)}")
    return cast(str, value)


def _known(value: Any, known: frozenset[str], where: str, unknown: str) -> str:
    return text if (text := _str(value, where)) in known else unknown


def _time(value: Any, where: str) -> datetime:
    text = _str(value, where)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as err:
        raise ValueError(f"{where}: not an RFC 3339 time: {text!r}") from err
    if parsed.tzinfo is None:
        raise ValueError(f"{where}: time without offset: {text!r}")
    try:
        return parsed.astimezone(UTC)
    except OverflowError as err:
        raise ValueError(f"{where}: out of range: {text!r}") from err
