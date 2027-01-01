"""Curated CCU diagnosis catalogue, its shared fixtures and the redaction rules.

The contract of openccu-loom ADR 0098: a producer (openccu-loom's Go
classifier, aiohomematic's Python classifier) emits a diagnosis *code* with
its placeholders; every text a user reads — summary and guided steps, in en
and de — comes from this catalogue, so two producers cannot drift. Per code
the catalogue holds the kinds it belongs to, a responsibility, whether the
verdict is only *likely*, an HA severity, an optional action (``reauth``),
an optional ``parent`` a consumer falls back to, and the ``origin`` that
names which producers emit it.

Three documents, each with a JSON Schema under ``data/schemas/``:

- ``data/diagnosis_catalog.json`` — the codes.
- ``data/diagnosis_fixtures/<kind>/*.json`` — normalised signal records and
  the code each producer must derive from them; every code has one at least.
- ``data/redaction_rules.json`` — identifier classes, token format and
  scrubber order for the public variant of a report.

Keys starting with ``_`` are documentation and skipped. The loaders validate
what a schema cannot state (placeholders used within those declared, a
parent chain that resolves and has no cycle, unique step ids, compilable
patterns) and raise :class:`ValueError` on a malformed document.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from importlib.resources.abc import Traversable
import json
import re
from string import Formatter
from types import MappingProxyType
from typing import Any, Final, Literal, cast, get_args

from openccu_data._documents import damage_is_value_error

_DATA_PACKAGE: Final = "openccu_data.data"
_CATALOG_FILENAME: Final = "diagnosis_catalog.json"
_FIXTURES_DIR: Final = "diagnosis_fixtures"
_REDACTION_FILENAME: Final = "redaction_rules.json"
SCHEMA_VERSION: Final = 1
REDACTION_SCHEMA_VERSION: Final = 1

type Responsibility = Literal["user", "environment", "ccu", "device", "loom", "open", "none"]
type Severity = Literal["warning", "error", "critical"]
type Origin = Literal["both", "loom", "direct"]
type Action = Literal["reauth"]

RESPONSIBILITIES: Final[frozenset[str]] = frozenset(get_args(Responsibility.__value__))
SEVERITIES: Final[frozenset[str]] = frozenset(get_args(Severity.__value__))
ORIGINS: Final[frozenset[str]] = frozenset(get_args(Origin.__value__))
ACTIONS: Final[frozenset[str]] = frozenset(get_args(Action.__value__))
LANGUAGES: Final[frozenset[str]] = frozenset({"en", "de"})
FALLBACK_PLACEHOLDERS: Final[frozenset[str]] = frozenset({"code"})

_SLUG: Final = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
_PLACEHOLDER: Final = re.compile(r"^[a-z][a-z0-9_]*$")

type Text = Mapping[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Step:
    """One guided step; ``id`` is stable across text changes."""

    id: str
    text: Text


@dataclass(frozen=True, slots=True, kw_only=True)
class Diagnosis:
    """One catalogue code."""

    code: str
    kinds: tuple[str, ...]
    responsibility: Responsibility
    shared: tuple[Responsibility, ...]
    likely: bool
    severity: Severity
    action: Action | None
    learn_more_url: str | None
    parent: str | None
    origin: Origin
    signal: str
    summary: Text
    steps: tuple[Step, ...]
    placeholders: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class DiagnosisCatalog:
    """The whole catalogue."""

    schema_version: int
    codes: Mapping[str, Diagnosis]
    fallback_summary: Text

    def get(self, code: str) -> Diagnosis | None:
        """Return the entry for ``code``, or ``None``."""
        return self.codes.get(code)

    def ancestors(self, code: str) -> tuple[str, ...]:
        """Return ``code``'s parent chain, nearest first, without ``code`` itself."""
        chain: list[str] = []
        entry = self.codes[code]
        while entry.parent is not None:
            chain.append(entry.parent)
            entry = self.codes[entry.parent]
        return tuple(chain)

    def kinds(self) -> tuple[str, ...]:
        """Return every kind a code names, in first-seen order."""
        return tuple(dict.fromkeys(k for d in self.codes.values() for k in d.kinds))


@dataclass(frozen=True, slots=True, kw_only=True)
class Expectation:
    """What a producer must derive from a fixture's signals; both ``None`` = no diagnosis."""

    code: str | None
    responsibility: Responsibility | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Fixture:
    """One shared classifier fixture."""

    kind: str
    file: str
    name: str
    signals: Mapping[str, Any]
    expect: Expectation


@dataclass(frozen=True, slots=True, kw_only=True)
class ScrubStep:
    """
    One free-text scrubber step, applied in list order; a step name can occur twice.

    Compile ``pattern`` with ``re.ASCII``: ``\\b`` and ``\\s`` then mean what they
    mean in Go's RE2, and an identifier next to a letter such as "ä" is found.
    """

    step: str
    pattern: str | None
    token_class: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RedactionRules:
    """The redaction rule list, typed."""

    schema_version: int
    token_format: str
    hash_bytes: int
    salt_bytes: int
    classes: Mapping[str, str]
    address_classes: tuple[str, ...]
    identifier_keys: Mapping[str, str]
    interface_id_keys: tuple[str, ...]
    descriptive_keys: frozenset[str]
    plain_values: frozenset[str]
    known_identifier_min_length: int
    scrubber: tuple[ScrubStep, ...]


# --- catalogue ---------------------------------------------------------------


def raw_diagnosis_catalog() -> dict[str, Any]:
    """Return the catalogue document as parsed JSON, for consumers that forward it as-is."""
    return cast(dict[str, Any], json.loads(_data().joinpath(_CATALOG_FILENAME).read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def diagnosis_catalog() -> DiagnosisCatalog:
    """Load, validate and cache the diagnosis catalogue."""
    return parse_diagnosis_catalog(raw_diagnosis_catalog())


@damage_is_value_error
def parse_diagnosis_catalog(raw: Mapping[str, Any]) -> DiagnosisCatalog:
    """Validate a catalogue document and return it typed."""
    if raw.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version {raw.get('schema_version')!r}, expected {SCHEMA_VERSION}")
    raw_codes = raw.get("codes")
    if not isinstance(raw_codes, Mapping) or not raw_codes:
        raise ValueError("codes: expected a non-empty object")
    codes = {code: _diagnosis(code, entry) for code, entry in raw_codes.items()}
    _check_parents(codes)
    fallback = _text(raw.get("fallback", {}).get("summary"), "fallback.summary")
    _check_placeholders(fallback, FALLBACK_PLACEHOLDERS, "fallback.summary")
    return DiagnosisCatalog(
        schema_version=SCHEMA_VERSION,
        codes=MappingProxyType(codes),
        fallback_summary=fallback,
    )


def _diagnosis(code: str, entry: Mapping[str, Any]) -> Diagnosis:
    _slug(code, f"code {code!r}")
    kinds = tuple(entry["kinds"])
    if not kinds or len(set(kinds)) != len(kinds):
        raise ValueError(f"{code}.kinds: expected unique kinds, got {kinds!r}")
    for kind in kinds:
        _slug(kind, f"{code}.kinds")
    _one_of(entry["responsibility"], RESPONSIBILITIES, f"{code}.responsibility")
    shared = tuple(entry["shared"])
    for resp in shared:
        _one_of(resp, RESPONSIBILITIES, f"{code}.shared")
    if entry["responsibility"] in shared or len(set(shared)) != len(shared):
        raise ValueError(f"{code}.shared: must be unique and must not repeat the responsibility")
    if not isinstance(entry["likely"], bool):
        raise ValueError(f"{code}.likely: expected a bool")
    _one_of(entry["severity"], SEVERITIES, f"{code}.severity")
    action = entry["action"]
    if action is not None:
        _one_of(action, ACTIONS, f"{code}.action")
    url = entry["learn_more_url"]
    if url is not None and (not isinstance(url, str) or not url.startswith("https://")):
        raise ValueError(f"{code}.learn_more_url: expected null or an https URL")
    _one_of(entry["origin"], ORIGINS, f"{code}.origin")
    signal = entry.get("signal")
    if not isinstance(signal, str) or not signal.strip():
        raise ValueError(f"{code}.signal: expected the detection rule as a non-empty string")
    placeholders = tuple(entry["placeholders"])
    if len(set(placeholders)) != len(placeholders) or not all(
        isinstance(p, str) and _PLACEHOLDER.match(p) for p in placeholders
    ):
        raise ValueError(f"{code}.placeholders: expected unique snake_case names, got {placeholders!r}")
    declared = frozenset(placeholders)
    summary = _text(entry.get("summary"), f"{code}.summary")
    _check_placeholders(summary, declared, f"{code}.summary")
    steps: list[Step] = []
    for raw_step in entry["steps"]:
        step_id = raw_step["id"]
        _slug(step_id, f"{code}.steps")
        if any(s.id == step_id for s in steps):
            raise ValueError(f"{code}.steps: duplicate step id {step_id!r}")
        text = _text(raw_step.get("text"), f"{code}.steps[{step_id}]")
        _check_placeholders(text, declared, f"{code}.steps[{step_id}]")
        steps.append(Step(id=step_id, text=text))
    if not steps:
        raise ValueError(f"{code}.steps: expected at least one step")
    return Diagnosis(
        code=code,
        kinds=kinds,
        responsibility=entry["responsibility"],
        shared=cast(tuple[Responsibility, ...], shared),
        likely=entry["likely"],
        severity=entry["severity"],
        action=action,
        learn_more_url=url,
        parent=entry["parent"],
        origin=entry["origin"],
        signal=signal,
        summary=summary,
        steps=tuple(steps),
        placeholders=placeholders,
    )


def _check_parents(codes: Mapping[str, Diagnosis]) -> None:
    for code, entry in codes.items():
        seen = [code]
        parent = entry.parent
        while parent is not None:
            if parent not in codes:
                raise ValueError(f"{seen[-1]}.parent: {parent!r} is not a code of the catalogue")
            if parent in seen:
                raise ValueError(f"{code}: parent chain has a cycle: {' -> '.join([*seen, parent])}")
            # A consumer that does not know the code shows the text of an ancestor
            texts = [codes[parent].summary, *(step.text for step in codes[parent].steps)]
            used = frozenset[str]().union(*(placeholders_used(value) for text in texts for value in text.values()))
            if undeclared := used - set(entry.placeholders):
                raise ValueError(f"{code}: placeholders of {parent!r} are not declared: {sorted(undeclared)}")
            seen.append(parent)
            parent = codes[parent].parent


def placeholders_used(text: str) -> frozenset[str]:
    """Return the ``{name}`` placeholders ``text`` uses; refuse any other format field."""
    names: set[str] = set()
    for _, field, spec, conversion in Formatter().parse(text):
        if field is None:
            continue
        if not _PLACEHOLDER.match(field) or spec or conversion:
            raise ValueError(f"unsupported format field {{{field}}} in {text!r}")
        names.add(field)
    return frozenset(names)


def _check_placeholders(text: Text, declared: frozenset[str], where: str) -> None:
    for lang, value in text.items():
        try:
            used = placeholders_used(value)
        except ValueError as err:
            raise ValueError(f"{where}.{lang}: {err}") from None
        if undeclared := used - declared:
            raise ValueError(f"{where}.{lang}: undeclared placeholders {sorted(undeclared)}")


# --- fixtures ----------------------------------------------------------------


@lru_cache(maxsize=1)
def diagnosis_fixtures() -> tuple[Fixture, ...]:
    """Load every shared fixture, ordered by kind and file name."""
    root = _data().joinpath(_FIXTURES_DIR)
    out: list[Fixture] = []
    for kind_dir in sorted(root.iterdir(), key=lambda t: t.name):
        if not kind_dir.is_dir() or kind_dir.name.startswith(("_", ".")):
            continue
        out.extend(
            parse_diagnosis_fixture(json.loads(item.read_text(encoding="utf-8")), kind=kind_dir.name, file=item.name)
            for item in sorted(kind_dir.iterdir(), key=lambda t: t.name)
            if item.name.endswith(".json")
        )
    return tuple(out)


def parse_diagnosis_fixture(raw: Mapping[str, Any], *, kind: str, file: str) -> Fixture:
    """Validate one fixture document and return it typed."""
    where = f"{_FIXTURES_DIR}/{kind}/{file}"
    name = raw.get("name")
    signals = raw.get("signals")
    expect = raw.get("expect")
    if not isinstance(name, str) or not name:
        raise ValueError(f"{where}: expected a non-empty name")
    if not isinstance(signals, Mapping) or not signals:
        raise ValueError(f"{where}: expected a non-empty signals object")
    if not isinstance(expect, Mapping) or set(expect) != {"code", "responsibility"}:
        raise ValueError(f"{where}: expect must hold exactly code and responsibility")
    code, resp = expect["code"], expect["responsibility"]
    if (code is None) != (resp is None):
        raise ValueError(f"{where}: expect.code and expect.responsibility are null together or not at all")
    if resp is not None:
        _one_of(resp, RESPONSIBILITIES, f"{where}.expect.responsibility")
    return Fixture(
        kind=kind,
        file=file,
        name=name,
        signals=MappingProxyType(dict(signals)),
        expect=Expectation(code=code, responsibility=resp),
    )


# --- redaction rules ---------------------------------------------------------


def raw_redaction_rules() -> dict[str, Any]:
    """Return the redaction rule document as parsed JSON."""
    return cast(dict[str, Any], json.loads(_data().joinpath(_REDACTION_FILENAME).read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def redaction_rules() -> RedactionRules:
    """Load, validate and cache the redaction rules."""
    return parse_redaction_rules(raw_redaction_rules())


@damage_is_value_error
def parse_redaction_rules(raw: Mapping[str, Any]) -> RedactionRules:
    """Validate a redaction rule document and return it typed."""
    if raw.get("schema_version") != REDACTION_SCHEMA_VERSION:
        raise ValueError(
            f"unsupported schema_version {raw.get('schema_version')!r}, expected {REDACTION_SCHEMA_VERSION}"
        )
    token = raw["token"]
    if token["format"] != "{class}#{hash}":
        raise ValueError(f"token.format: unsupported {token['format']!r}")
    classes = {k: v["description"] for k, v in raw["classes"].items()}
    address_classes = tuple(raw["address_classes"])
    keys = raw["attribute_keys"]
    identifier_keys = dict(keys["identifier"])
    for key, cls in identifier_keys.items():
        if cls not in classes:
            raise ValueError(f"attribute_keys.identifier.{key}: unknown class {cls!r}")
    descriptive = frozenset(keys["descriptive"])
    interface_id_keys = tuple(keys["interface_id"])
    if overlap := (set(identifier_keys) | set(interface_id_keys)) & descriptive:
        raise ValueError(f"attribute_keys: keys both identifying and descriptive: {sorted(overlap)}")
    scrubber: list[ScrubStep] = []
    for entry in raw["scrubber"]:
        pattern = entry.get("pattern")
        if pattern is not None:
            try:
                re.compile(pattern, re.ASCII)
            except re.error as err:
                raise ValueError(f"scrubber.{entry['step']}: pattern does not compile: {err}") from None
        cls = entry.get("class")
        if cls is not None and cls != "address_class" and cls not in classes:
            raise ValueError(f"scrubber.{entry['step']}: unknown class {cls!r}")
        scrubber.append(ScrubStep(step=entry["step"], pattern=pattern, token_class=cls))
    if not scrubber or scrubber[0].step != "known_identifiers":
        raise ValueError("scrubber: known identifiers must run first")
    min_length = raw["known_identifier_min_length"]
    if not isinstance(min_length, int) or isinstance(min_length, bool):
        raise ValueError(f"known_identifier_min_length: expected a number, got {min_length!r}")
    return RedactionRules(
        schema_version=REDACTION_SCHEMA_VERSION,
        token_format=token["format"],
        hash_bytes=token["hash_bytes"],
        salt_bytes=token["salt_bytes"],
        classes=MappingProxyType(classes),
        address_classes=address_classes,
        identifier_keys=MappingProxyType(identifier_keys),
        interface_id_keys=interface_id_keys,
        descriptive_keys=descriptive,
        plain_values=frozenset(raw["plain_values"]),
        known_identifier_min_length=min_length,
        scrubber=tuple(scrubber),
    )


# --- helpers -----------------------------------------------------------------


def _data() -> Traversable:
    return files(_DATA_PACKAGE)


def _text(value: Any, where: str) -> Text:
    if (
        not isinstance(value, Mapping)
        or set(value) != LANGUAGES
        or not all(isinstance(v, str) and v for v in value.values())
    ):
        raise ValueError(f"{where}: expected non-empty texts for exactly {sorted(LANGUAGES)}")
    return MappingProxyType(dict(value))


def _slug(value: Any, where: str) -> None:
    if not isinstance(value, str) or not _SLUG.match(value):
        raise ValueError(f"{where}: {value!r} is not a kebab-case identifier")


def _one_of(value: Any, allowed: frozenset[str], where: str) -> None:
    if value not in allowed:
        raise ValueError(f"{where}: {value!r} is not one of {sorted(allowed)}")
