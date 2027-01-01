"""Tests for the CCU diagnosis catalogue, its fixtures and the redaction rules."""

from __future__ import annotations

from collections.abc import Callable
import copy
import ipaddress
import json
from pathlib import Path
import re
from typing import Any

from jsonschema import Draft202012Validator
import pytest

from openccu_data.diagnosis_catalog import (
    LANGUAGES,
    diagnosis_catalog,
    diagnosis_fixtures,
    parse_diagnosis_catalog,
    parse_diagnosis_fixture,
    parse_redaction_rules,
    placeholders_used,
    raw_diagnosis_catalog,
    raw_redaction_rules,
    redaction_rules,
)

DATA = Path(__file__).parent.parent / "openccu_data" / "data"
SCHEMAS = DATA / "schemas"
STEP_LEDGER = Path(__file__).parent / "data" / "diagnosis_step_ids.json"

# The first wave of openccu-loom's concept §2.3 (openccu-data#63). Every code
# enters with origin "loom"; one is widened to "both" only once aiohomematic's
# producer is confirmed.
FIRST_WAVE = {
    "ccu-booting",
    "ccu-unreachable",
    "ccu-not-answering",
    "ccu-auth-refused",
    "ccu-internal-error",
    "callback-port-unavailable",
    "callback-host-undetermined",
    "callback-unreachable-from-ccu",
    "ccu-reported-error",
    "circuit-open",
    "recovery-exhausted",
    "cancelled",
    "internal",
    "call-retry-exhausted",
    "callback-source-refused",
    "callback-shared-registration",
}
# Kind command (openccu-data#66, openccu-loom concept notes/concepts/command-diagnosis-concept.md
# §2.2): only codes with a detectable signal.
COMMAND = {
    "command-target-unknown",
    "command-paramset-unknown",
    "command-parameter-unknown",
    "command-device-not-answering",
    "command-config-pending",
    "command-queued-for-wakeup",
    "command-unconfirmed",
    "command-ccu-reported-error",
    "command-ccu-unreachable",
    "command-reply-lost",
    "command-timeout",
    "command-circuit-open",
    "command-shed",
    "command-permission-denied",
}
# No signal yet, so no code (ADR 0098 point 5, no reserved codes).
CANDIDATES = {
    "callback-host-not-local",
    "interface-not-running",
    "tls-failed",
    "command-duty-cycle",
    "command-radio-busy",
    "command-value-invalid",
}
# Each fixture directory is validated against its own signal record.
RECORD_OF_KIND = {"ccu-reachability": "ccu_reachability_signals", "command": "command_signals"}


def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


# --- schema conformance ------------------------------------------------------


def test_catalog_conforms_to_schema() -> None:
    """The shipped catalogue validates against its JSON Schema."""
    _validator("diagnosis_catalog.schema.json").validate(raw_diagnosis_catalog())


def test_fixtures_conform_to_schema() -> None:
    """Every shipped fixture validates against the fixture schema, and its signals against its kind's record."""
    schema = json.loads((SCHEMAS / "diagnosis_fixture.schema.json").read_text(encoding="utf-8"))
    validator = _validator("diagnosis_fixture.schema.json")
    files = sorted((DATA / "diagnosis_fixtures").glob("*/*.json"))
    assert files
    assert {p.parent.name for p in files} == set(RECORD_OF_KIND)
    for path in files:
        doc = json.loads(path.read_text(encoding="utf-8"))
        validator.validate(doc)
        record = {**schema["$defs"][RECORD_OF_KIND[path.parent.name]], "$defs": schema["$defs"]}
        Draft202012Validator(record).validate(doc["signals"])


def test_command_fault_code_only_with_a_fault() -> None:
    """A command record carries a fault code exactly when the CCU answered with a fault."""
    for fixture in diagnosis_fixtures():
        if fixture.kind == "command":
            assert (fixture.signals["outcome"] == "fault") == (fixture.signals["fault_code"] is not None), fixture.file


def test_redaction_rules_conform_to_schema() -> None:
    """The shipped redaction rule list validates against its JSON Schema."""
    _validator("redaction_rules.schema.json").validate(raw_redaction_rules())


# --- catalogue content -------------------------------------------------------


def test_catalog_loads_and_is_cached() -> None:
    """The shipped document validates and the loader caches it."""
    catalog = diagnosis_catalog()
    assert catalog is diagnosis_catalog()
    assert catalog.schema_version == 1
    assert set(catalog.fallback_summary) == LANGUAGES


def test_codes_seeded_as_loom_without_candidates() -> None:
    """The catalogue holds the first wave and the command codes, each as origin loom, and no candidate."""
    catalog = diagnosis_catalog()
    assert set(catalog.codes) == FIRST_WAVE | COMMAND
    assert not set(catalog.codes) & CANDIDATES
    assert {d.origin for d in catalog.codes.values()} == {"loom"}
    assert all(catalog.codes[c].kinds == ("ccu-reachability",) for c in FIRST_WAVE)
    assert all(catalog.codes[c].kinds == ("command",) for c in COMMAND)


def test_every_code_names_its_signal() -> None:
    """Every code states how it is detected; a command code built on a fault names its firmware line."""
    codes = diagnosis_catalog().codes
    assert all(d.signal for d in codes.values())
    for code in ("command-target-unknown", "command-paramset-unknown", "command-parameter-unknown"):
        assert re.search(r"\b(rfd|hs485d)/\w+\.cpp:\d+", codes[code].signal), code


def test_seed_attributes() -> None:
    """The responsibilities, the likely verdict and the action follow the concept's table."""
    codes = diagnosis_catalog().codes
    assert codes["ccu-auth-refused"].action == "reauth"
    assert [c for c, d in codes.items() if d.action is not None] == ["ccu-auth-refused"]
    assert [c for c in sorted(FIRST_WAVE) if codes[c].likely] == ["callback-unreachable-from-ccu"]
    assert (codes["ccu-booting"].responsibility, codes["ccu-booting"].shared) == ("none", ("ccu",))
    assert (codes["callback-port-unavailable"].responsibility, codes["callback-port-unavailable"].shared) == (
        "environment",
        ("user",),
    )
    assert codes["recovery-exhausted"].responsibility == "open"
    assert codes["internal"].responsibility == "loom"
    assert [c for c in sorted(COMMAND) if codes[c].likely] == ["command-device-not-answering", "command-unconfirmed"]


def test_texts_use_only_declared_placeholders() -> None:
    """Every summary and step text uses only the placeholders its code declares."""
    for diagnosis in diagnosis_catalog().codes.values():
        declared = set(diagnosis.placeholders)
        texts = [diagnosis.summary, *(s.text for s in diagnosis.steps)]
        for text in texts:
            assert set(text) == LANGUAGES
            for value in text.values():
                assert placeholders_used(value) <= declared, (diagnosis.code, value)


def test_parent_chain_is_acyclic() -> None:
    """Every parent resolves, and walking it terminates."""
    catalog = diagnosis_catalog()
    for code in catalog.codes:
        chain = catalog.ancestors(code)
        assert code not in chain
        assert len(set(chain)) == len(chain)


def test_ancestors_follow_parent() -> None:
    """``ancestors`` returns the chain nearest first."""
    raw = copy.deepcopy(raw_diagnosis_catalog())
    raw["codes"]["circuit-open"]["parent"] = "ccu-unreachable"
    raw["codes"]["ccu-unreachable"]["parent"] = "internal"
    names = {
        name for code in ("circuit-open", "ccu-unreachable", "internal") for name in raw["codes"][code]["placeholders"]
    }
    for code in ("circuit-open", "ccu-unreachable"):
        raw["codes"][code]["placeholders"] = sorted(names)
    assert parse_diagnosis_catalog(raw).ancestors("circuit-open") == ("ccu-unreachable", "internal")


# --- fixtures: the catalogue guard of ADR 0098 point 5 -----------------------


def test_every_code_has_a_fixture() -> None:
    """No reserved codes: each catalogue code is the expectation of one fixture at least."""
    expected = {f.expect.code for f in diagnosis_fixtures()}
    missing = sorted(set(diagnosis_catalog().codes) - expected)
    assert not missing, f"codes without a fixture: {missing}"


def test_every_fixture_names_a_catalogue_code() -> None:
    """A fixture expects a code of the catalogue, in one of its kinds, with its responsibility."""
    codes = diagnosis_catalog().codes
    for fixture in diagnosis_fixtures():
        if fixture.expect.code is None:
            continue
        entry = codes.get(fixture.expect.code)
        assert entry is not None, f"{fixture.kind}/{fixture.file}: unknown code {fixture.expect.code!r}"
        assert fixture.kind in entry.kinds, f"{fixture.kind}/{fixture.file}"
        assert fixture.expect.responsibility == entry.responsibility, f"{fixture.kind}/{fixture.file}"


def test_every_kind_has_a_no_diagnosis_fixture() -> None:
    """Each kind carries a record that raises nothing, so an always-firing classifier fails."""
    kinds = set(diagnosis_catalog().kinds())
    quiet = {f.kind for f in diagnosis_fixtures() if f.expect.code is None}
    assert kinds <= quiet


def test_fixture_signals_are_one_record_per_kind() -> None:
    """Every fixture of a kind carries the same signal names."""
    by_kind: dict[str, set[frozenset[str]]] = {}
    for fixture in diagnosis_fixtures():
        by_kind.setdefault(fixture.kind, set()).add(frozenset(fixture.signals))
    assert all(len(shapes) == 1 for shapes in by_kind.values()), by_kind


def test_fixture_validation_rejects() -> None:
    """A fixture whose expectation is half null is refused."""
    with pytest.raises(ValueError, match="null together"):
        parse_diagnosis_fixture(
            {"name": "x", "signals": {"a": 1}, "expect": {"code": "internal", "responsibility": None}},
            kind="ccu-reachability",
            file="x.json",
        )


# --- step-id stability -------------------------------------------------------


def test_step_ids_are_stable() -> None:
    """A published step id stays, or is listed as retired; a new id is recorded in the ledger."""
    ledger = json.loads(STEP_LEDGER.read_text(encoding="utf-8"))
    published: dict[str, list[str]] = ledger["published"]
    retired: dict[str, list[str]] = ledger["retired"]
    current = {code: [s.id for s in d.steps] for code, d in diagnosis_catalog().codes.items()}
    for code, ids in published.items():
        for step_id in ids:
            assert step_id in current.get(code, []) or step_id in retired.get(code, []), (
                f"{code}: step id {step_id!r} was removed without being retired"
            )
    for code, ids in current.items():
        for step_id in ids:
            assert step_id in published.get(code, []), f"{code}: new step id {step_id!r} is not in the ledger"
            assert step_id not in retired.get(code, []), f"{code}: retired step id {step_id!r} is back"


# --- redaction rules ---------------------------------------------------------


def test_redaction_rules_load() -> None:
    """The rule list loads with the classes ADR 0098 point 7 names."""
    rules = redaction_rules()
    assert rules is redaction_rules()
    assert {"host", "ccu_serial", "device", "sysvar", "program", "central", "url"} <= set(rules.classes)
    assert rules.token_format == "{class}#{hash}"
    assert rules.plain_values == {"number", "bool", "duration"}


def test_scrubber_order() -> None:
    """The forms that take an underscore with them come last, where no later step needs it."""
    steps = [s.step for s in redaction_rules().scrubber]
    assert steps == ["known_identifiers", "uri", "hex_run", "device_address", "mac", "ip", "device_address", "mac"]


def _scrub(text: str) -> str:
    """Apply the steps in list order; the step name in angle brackets replaces a match."""
    for step in redaction_rules().scrubber:
        if step.pattern is not None:
            text = re.sub(step.pattern, f"<{step.step}>", text, flags=re.ASCII)
        elif step.step == "ip":
            text = _ADDRESS_RUN_RE.sub(_replace_address, text)
    return text


# A run that may be an IP address; ipaddress decides. The rule list has no
# pattern for this step, and no known identifiers are given here.
_ADDRESS_RUN_RE = re.compile(r"[0-9A-Fa-f:.]*[:.][0-9A-Fa-f:.]*")


def _replace_address(match: re.Match[str]) -> str:
    run = match.group()
    address = run.rstrip(".:")
    try:
        ipaddress.ip_address(address)
    except ValueError:
        return run
    return "<ip>" + run[len(address) :]


# [text, expected result] or [text]. Plain JSON, so a Go consumer can run the same table with RE2.
_SCRUBBER_TABLE = Path(__file__).parent / "data" / "redaction_scrubber_cases.json"
_SCRUBBER_CASES: dict[str, list[list[str]]] = json.loads(_SCRUBBER_TABLE.read_text(encoding="utf-8"))


@pytest.mark.parametrize(("text", "expected"), _SCRUBBER_CASES["replaced"])
def test_scrubber_replaces_identifiers(text: str, expected: str) -> None:
    """Identifiers in free text are replaced by the step the table names, and the text around them stays."""
    assert _scrub(text) == expected


@pytest.mark.parametrize("text", [case[0] for case in _SCRUBBER_CASES["untouched"]])
def test_scrubber_keeps_ordinary_text(text: str) -> None:
    """Versions, timestamps, names, codes and sentences stay as they are."""
    assert _scrub(text) == text


@pytest.mark.parametrize("token_class", sorted(redaction_rules().classes))
def test_scrubber_keeps_tokens(token_class: str) -> None:
    """A token an earlier step put into the text is not replaced again."""
    for token_hash in ("0a1b2c3d", "12345678", "abcdefab"):
        text = f"lost {token_class}#{token_hash}, x_{token_class}#{token_hash}_3"
        assert _scrub(text) == text


def test_scrubber_patterns_stay_in_the_common_subset() -> None:
    """No lookaround, back-reference or possessive form: Go's RE2 does not know them."""
    for step in redaction_rules().scrubber:
        assert not re.search(r"\(\?[^:]|\\[1-9]|[+*?}]\+", step.pattern or ""), step.step


def _mutated(mutate: Callable[[dict[str, Any]], Any], raw: dict[str, Any]) -> dict[str, Any]:
    raw = copy.deepcopy(raw)
    mutate(raw)
    return raw


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda r: r.update(schema_version=2), "schema_version"),
        (lambda r: r["codes"]["internal"]["summary"].pop("de"), "summary"),
        (lambda r: r["codes"]["internal"]["steps"][0]["text"].update(en="see {host}"), "undeclared"),
        (lambda r: r["codes"]["internal"]["summary"].update(en="see {central!r}"), "format field"),
        (lambda r: r["codes"]["internal"].update(parent="no-such-code"), "not a code"),
        (
            lambda r: (
                r["codes"]["internal"].update(parent="cancelled"),
                r["codes"]["cancelled"].update(parent="internal"),
            ),
            "cycle",
        ),
        (lambda r: r["codes"]["internal"]["steps"].append(r["codes"]["internal"]["steps"][0]), "duplicate step"),
        (lambda r: r["codes"]["internal"].update(severity="info"), "severity"),
        (lambda r: r["codes"]["internal"].update(origin="aiohomematic"), "origin"),
        (lambda r: r["codes"]["internal"].pop("signal"), "signal"),
        (lambda r: r["codes"]["internal"].update(signal=" "), "signal"),
        (lambda r: r["codes"]["internal"].update(action="restart"), "action"),
        (lambda r: r["codes"]["ccu-booting"].update(shared=["none"]), "shared"),
        (lambda r: r["codes"]["internal"].update(steps=[]), "at least one step"),
        (lambda r: r["fallback"]["summary"].update(en="Diagnosis {central}"), "undeclared"),
    ],
)
def test_catalog_validation_rejects(mutate: Callable[[dict[str, Any]], Any], message: str) -> None:
    """A malformed catalogue is refused with a message naming the problem."""
    with pytest.raises(ValueError, match=message):
        parse_diagnosis_catalog(_mutated(mutate, raw_diagnosis_catalog()))


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda r: r.update(schema_version=2), "schema_version"),
        (lambda r: r["attribute_keys"]["identifier"].update(host="secret"), "unknown class"),
        (lambda r: r["attribute_keys"]["descriptive"].append("central"), "both identifying and descriptive"),
        (lambda r: r["scrubber"][1].update(pattern="("), "does not compile"),
        (lambda r: r["scrubber"].reverse(), "first"),
    ],
)
def test_redaction_validation_rejects(mutate: Callable[[dict[str, Any]], Any], message: str) -> None:
    """A malformed rule list is refused with a message naming the problem."""
    with pytest.raises(ValueError, match=message):
        parse_redaction_rules(_mutated(mutate, raw_redaction_rules()))
