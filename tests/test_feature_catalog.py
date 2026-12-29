"""Tests for the curated feature catalog."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from openccu_data.feature_catalog import (
    DELIVERIES,
    LANGUAGES,
    feature_catalog,
    parse_feature_catalog,
    raw_feature_catalog,
)

# openccu-loom pkg/hmenum/feature.go AllFeatures(), in its order. The catalog
# leads; loom checks its keys against the catalog (plan P1). This copy guards
# the catalog side: a loom key must never be dropped or renamed here.
LOOM_FEATURE_KEYS = (
    "hub.sysvars",
    "hub.sysvars.push",
    "hub.sysvars.change_time",
    "hub.programs",
    "hub.alarm_messages",
    "hub.inbox",
    "hub.service_messages",
    "hub.service_messages.ack",
    "hub.service_messages.suppress",
    "hub.system_update",
    "hub.system_update.install",
    "system.backup.create",
    "system.backup.restore",
    "system.reboot",
    "system.poweroff",
    "system.recovery_mode",
    "system.safe_mode",
    "system.position",
    "system.auth_delegation",
    "device.control",
    "device.configure",
    "device.admin",
    "device.firmware_update",
    "device.firmware_files",
    "device.communication_test",
    "device.rename",
    "taxonomy.read",
    "taxonomy.assign",
    "taxonomy.edit",
    "taxonomy.tree",
    "heating_groups.read",
    "heating_groups.write",
    "install_mode",
    "install_mode.local",
    "radio.duty_cycle",
    "connectivity",
)

EXPECTED_VARIANTS = {"ccu", "openccu", "openccu_ha_app", "openccu_lite", "ccu_jack", "homegear"}


def test_catalog_loads_and_is_cached() -> None:
    """The shipped document validates and the loader caches it."""
    catalog = feature_catalog()
    assert catalog is feature_catalog()
    assert catalog.schema_version == 1
    assert set(catalog.variants) == EXPECTED_VARIANTS


def test_every_loom_key_is_present_with_origin_loom() -> None:
    """Loom's 35 keys appear verbatim, in loom's order, marked as loom's."""
    catalog = feature_catalog()
    loom_keys = tuple(f.key for f in catalog.features if f.origin == "loom")
    assert loom_keys == LOOM_FEATURE_KEYS


def test_catalog_only_keys() -> None:
    """The keys the plan adds beyond loom's are present."""
    keys = set(feature_catalog().keys)
    assert {
        "device.values.push",
        "device.links",
        "device.paramsets",
        "device.schedules",
        "loom.alarm",
        "loom.matter_bridge",
        "loom.mqtt",
        "loom.measurements",
        "loom.mcp",
        "loom.webhook",
    } <= keys


def test_every_cell_is_set() -> None:
    """Each feature has exactly one cell per variant/path the variants define."""
    catalog = feature_catalog()
    cells = set(catalog.cell_keys)
    assert len(cells) == 9
    for feature in catalog.features:
        assert set(feature.support) == cells, feature.key


def test_names_and_delivery() -> None:
    """Every feature carries en/de names, a valid delivery and an i18n key."""
    for feature in feature_catalog().features:
        assert set(feature.name) == LANGUAGES
        assert feature.delivery in DELIVERIES
        assert feature.i18n_key == f"feature.name.{feature.key}"


def test_nightly_is_a_capability_not_a_version() -> None:
    """Pushed sysvars on OpenCCU depend on the ValueChange capability."""
    feature = feature_catalog().get("hub.sysvars.push")
    assert feature is not None
    cell = feature.cell(variant="openccu", path="direct")
    assert cell.status == "conditional"
    assert [(r.kind, r.value) for r in cell.requires] == [("capability", "valuechange")]
    assert feature.cell(variant="ccu", path="direct").status == "unsupported"


def test_loom_tables_mirrored() -> None:
    """Spot checks against loom's CCU and openccu-lite feature tables."""
    catalog = feature_catalog()
    backup = catalog.get("system.backup.create")
    assert backup is not None
    assert backup.cell(variant="ccu", path="loom").status == "unsupported"
    assert backup.cell(variant="openccu", path="loom").status == "supported"
    lite = backup.cell(variant="openccu_lite", path="loom")
    assert [(r.kind, r.value) for r in lite.requires] == [("scope", "backup")]
    tree = catalog.get("taxonomy.tree")
    assert tree is not None
    assert tree.cell(variant="openccu", path="loom").status == "unsupported"
    sysvars = catalog.get("hub.sysvars")
    assert sysvars is not None
    kinds = [r.kind for r in sysvars.cell(variant="openccu_lite", path="loom").requires]
    assert kinds == ["addon", "scope"]


def test_firmware_files_on_every_ccu() -> None:
    """The files are managed through the CCU; openccu-lite does it on its own page."""
    feature = feature_catalog().get(key="device.firmware_files")
    assert feature is not None
    for variant in ("ccu", "openccu", "openccu_ha_app"):
        assert feature.cell(variant=variant, path="loom").status == "supported"
        assert feature.cell(variant=variant, path="direct").status == "supported"
    for variant in ("ccu_jack", "homegear"):
        assert feature.cell(variant=variant, path="direct").status == "unsupported"
    assert feature.cell(variant="openccu_lite", path="loom").status == "unsupported"


def test_unreachable_cell_raises() -> None:
    """Asking for a variant on a path it is not reachable on is an error."""
    feature = feature_catalog().features[0]
    with pytest.raises(KeyError, match="not reachable"):
        feature.cell(variant="homegear", path="loom")


def test_raw_document_matches_parsed() -> None:
    """The raw accessor returns the same document the loader validated."""
    raw = raw_feature_catalog()
    assert [f["key"] for f in raw["features"]] == list(feature_catalog().keys)


def _mutated(mutate: Any) -> dict[str, Any]:
    raw = copy.deepcopy(raw_feature_catalog())
    mutate(raw)
    return raw


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda r: r.update(schema_version=2), "schema_version"),
        (lambda r: r["features"].append(copy.deepcopy(r["features"][0])), "duplicate"),
        (lambda r: r["features"][0]["support"].pop("ccu/direct"), "missing"),
        (lambda r: r["features"][0]["support"].update({"ccu/mqtt": {"status": "supported"}}), "unknown"),
        (lambda r: r["features"][0].update(delivery="stream"), "delivery"),
        (lambda r: r["features"][0]["name"].pop("de"), "name"),
        (lambda r: r["features"][0]["support"]["ccu/direct"].update(status="conditional"), "conditional"),
        (
            lambda r: r["features"][0]["support"]["ccu/direct"].update(requires=[{"kind": "moon", "value": "x"}]),
            "kind",
        ),
        (lambda r: r["variants"]["ccu"].update(paths=["direct", "direct"]), "paths"),
    ],
)
def test_validation_rejects(mutate: Any, message: str) -> None:
    """A malformed document is refused with a message naming the problem."""
    with pytest.raises(ValueError, match=message):
        parse_feature_catalog(_mutated(mutate))
