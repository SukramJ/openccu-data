"""Curated feature catalog: what each backend variant offers.

One entry per feature key — openccu-loom's ``hmenum.Feature`` keys verbatim
plus catalog-only keys — with an en/de name, the default delivery
(``push`` / ``poll`` / ``hybrid`` / ``on_demand``) and one support cell per
system variant and access path (``direct`` = aiohomematic, ``loom`` =
openccu-loom). A ``conditional`` cell lists what it requires (a scope, an
add-on, a backend capability, a configuration switch).

The catalog states what a variant *can* offer. What a given installation
offers right now (runtime state, reasons, unlock hints) is derived by each
consumer from its own probes and configuration.

Data lives in ``openccu_data/data/feature_catalog.json``; keys starting with
``_`` are documentation and skipped. The loader validates the document and
raises :class:`ValueError` on a malformed one.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
import json
from types import MappingProxyType
from typing import Any, Final, Literal, cast, get_args

from openccu_data._documents import damage_is_value_error

_DATA_PACKAGE: Final = "openccu_data.data"
_FILENAME: Final = "feature_catalog.json"
SCHEMA_VERSION: Final = 1

type Delivery = Literal["push", "poll", "hybrid", "on_demand"]
type Status = Literal["supported", "unsupported", "conditional"]
type RequirementKind = Literal["system", "capability", "addon", "scope", "backend", "config"]
type Origin = Literal["loom", "catalog"]
type Path = Literal["direct", "loom"]

DELIVERIES: Final[frozenset[str]] = frozenset(get_args(Delivery.__value__))
STATUSES: Final[frozenset[str]] = frozenset(get_args(Status.__value__))
REQUIREMENT_KINDS: Final[frozenset[str]] = frozenset(get_args(RequirementKind.__value__))
ORIGINS: Final[frozenset[str]] = frozenset(get_args(Origin.__value__))
PATHS: Final[frozenset[str]] = frozenset(get_args(Path.__value__))
LANGUAGES: Final[frozenset[str]] = frozenset({"en", "de"})

type Text = Mapping[str, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Requirement:
    """One condition a ``conditional`` cell depends on."""

    kind: RequirementKind
    value: str
    note: Text | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Cell:
    """Support of one feature on one variant/path combination."""

    status: Status
    requires: tuple[Requirement, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """A system variant (CCU, OpenCCU, …) and the paths it is reachable on."""

    key: str
    name: Text
    paths: tuple[Path, ...]
    note: Text | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Feature:
    """One catalog entry."""

    key: str
    group: str
    origin: Origin
    delivery: Delivery
    name: Text
    support: Mapping[str, Cell]

    @property
    def i18n_key(self) -> str:
        """Return the translation key stem surfaces use for the name."""
        return f"feature.name.{self.key}"

    def cell(self, *, variant: str, path: Path) -> Cell:
        """Return the support cell for ``variant`` reached on ``path``."""
        try:
            return self.support[cell_key(variant=variant, path=path)]
        except KeyError:
            raise KeyError(f"{self.key}: variant {variant!r} is not reachable on path {path!r}") from None


@dataclass(frozen=True, slots=True, kw_only=True)
class FeatureCatalog:
    """The whole catalog."""

    schema_version: int
    paths: Mapping[str, Text]
    variants: Mapping[str, Variant]
    features: tuple[Feature, ...]

    def get(self, key: str) -> Feature | None:
        """Return the feature with ``key``, or ``None``."""
        return next((f for f in self.features if f.key == key), None)

    @property
    def keys(self) -> tuple[str, ...]:
        """Return every feature key in catalog order."""
        return tuple(f.key for f in self.features)

    @property
    def cell_keys(self) -> tuple[str, ...]:
        """Return every ``<variant>/<path>`` cell key the variants define."""
        return tuple(cell_key(variant=v.key, path=p) for v in self.variants.values() for p in v.paths)


def cell_key(*, variant: str, path: str) -> str:
    """Return the support-cell key for ``variant`` on ``path``."""
    return f"{variant}/{path}"


def raw_feature_catalog() -> dict[str, Any]:
    """Return the catalog document as parsed JSON, for consumers that forward it as-is."""
    return cast(dict[str, Any], json.loads(_read()))


@lru_cache(maxsize=1)
def feature_catalog() -> FeatureCatalog:
    """Load, validate and cache the feature catalog."""
    return parse_feature_catalog(json.loads(_read()))


def _read() -> str:
    return files(_DATA_PACKAGE).joinpath(_FILENAME).read_text(encoding="utf-8")


@damage_is_value_error
def parse_feature_catalog(raw: Mapping[str, Any]) -> FeatureCatalog:
    """Validate a catalog document and return it typed."""
    if raw.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version {raw.get('schema_version')!r}, expected {SCHEMA_VERSION}")
    paths = {key: _text(entry.get("name"), f"paths.{key}.name") for key, entry in raw["paths"].items()}
    if set(paths) != PATHS:
        raise ValueError(f"paths must be exactly {sorted(PATHS)}, got {sorted(paths)}")
    variants = {key: _variant(key, entry) for key, entry in raw["variants"].items()}
    expected_cells = {cell_key(variant=v.key, path=p) for v in variants.values() for p in v.paths}
    features: list[Feature] = []
    seen: set[str] = set()
    for entry in raw["features"]:
        feature = _feature(entry, expected_cells)
        if feature.key in seen:
            raise ValueError(f"duplicate feature key {feature.key!r}")
        seen.add(feature.key)
        features.append(feature)
    return FeatureCatalog(
        schema_version=SCHEMA_VERSION,
        paths=MappingProxyType(paths),
        variants=MappingProxyType(variants),
        features=tuple(features),
    )


def _variant(key: str, entry: Mapping[str, Any]) -> Variant:
    paths = tuple(entry["paths"])
    if not paths or not set(paths) <= PATHS or len(set(paths)) != len(paths):
        raise ValueError(f"variant {key!r}: invalid paths {paths!r}")
    note = entry.get("note")
    return Variant(
        key=key,
        name=_text(entry.get("name"), f"variants.{key}.name"),
        paths=cast(tuple[Path, ...], paths),
        note=None if note is None else _text(note, f"variants.{key}.note"),
    )


def _feature(entry: Mapping[str, Any], expected_cells: set[str]) -> Feature:
    key = entry["key"]
    _one_of(entry["origin"], ORIGINS, f"{key}.origin")
    _one_of(entry["delivery"], DELIVERIES, f"{key}.delivery")
    support = entry["support"]
    if set(support) != expected_cells:
        missing = sorted(expected_cells - set(support))
        extra = sorted(set(support) - expected_cells)
        raise ValueError(f"{key}: support cells missing {missing}, unknown {extra}")
    return Feature(
        key=key,
        group=entry["group"],
        origin=entry["origin"],
        delivery=entry["delivery"],
        name=_text(entry.get("name"), f"{key}.name"),
        support=MappingProxyType({ck: _cell(cell, f"{key}[{ck}]") for ck, cell in support.items()}),
    )


def _cell(entry: Mapping[str, Any], where: str) -> Cell:
    status = entry["status"]
    _one_of(status, STATUSES, f"{where}.status")
    requires = tuple(_requirement(r, where) for r in entry.get("requires", ()))
    if (status == "conditional") != bool(requires):
        raise ValueError(f"{where}: 'requires' is set exactly when status is 'conditional'")
    return Cell(status=status, requires=requires)


def _requirement(entry: Mapping[str, Any], where: str) -> Requirement:
    _one_of(entry["kind"], REQUIREMENT_KINDS, f"{where}.requires.kind")
    if not entry.get("value"):
        raise ValueError(f"{where}: requirement without a value")
    note = entry.get("note")
    return Requirement(
        kind=entry["kind"],
        value=entry["value"],
        note=None if note is None else _text(note, f"{where}.requires.note"),
    )


def _text(value: Any, where: str) -> Text:
    if (
        not isinstance(value, Mapping)
        or set(value) != LANGUAGES
        or not all(isinstance(v, str) and v for v in value.values())
    ):
        raise ValueError(f"{where}: expected non-empty texts for exactly {sorted(LANGUAGES)}")
    return MappingProxyType(dict(value))


def _one_of(value: Any, allowed: frozenset[str], where: str) -> None:
    if value not in allowed:
        raise ValueError(f"{where}: {value!r} is not one of {sorted(allowed)}")
