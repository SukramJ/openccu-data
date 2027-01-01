#!/usr/bin/env python3
"""
Keep the list of keys that were released.

Consumers only have a lower limit for openccu-data, so a newer release meets older ones.
While ``schema_version`` stays, entries and fields are only added. ``tests/released_keys.json``
lists what consumers can know; a test compares it with the data.

Usage:
    python script/released_keys.py                      # add new keys to the list
    python script/released_keys.py --accept-removals    # also take removed keys off the list
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
import sys
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
_DATA = _ROOT / "openccu_data" / "data"
LEDGER = _ROOT / "tests" / "released_keys.json"


def _load(path: Path) -> Any:
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def collect() -> dict[str, list[str]]:
    """Return the keys of the data, by document."""
    features = _load(_DATA / "feature_catalog.json")
    diagnoses = _load(_DATA / "diagnosis_catalog.json")
    redaction = _load(_DATA / "redaction_rules.json")
    semantics = _load(_DATA / "device_semantics.json")
    easymodes = _load(_DATA / "easymode_extract.json.gz")
    translations = _load(_DATA / "translation_extract.json.gz")
    keys: dict[str, list[str]] = {
        "feature_catalog.variants": [f"{key}/{path}" for key, v in features["variants"].items() for path in v["paths"]],
        "feature_catalog.features": [feature["key"] for feature in features["features"]],
        "diagnosis_catalog.codes": list(diagnoses["codes"]),
        "diagnosis_catalog.kinds": sorted({kind for entry in diagnoses["codes"].values() for kind in entry["kinds"]}),
        "diagnosis_catalog.placeholders": [
            f"{code}: {name}" for code, entry in diagnoses["codes"].items() for name in entry["placeholders"]
        ],
        "redaction_rules": [key for key in redaction if not key.startswith("_")],
        "redaction_rules.classes": list(redaction["classes"]),
        "redaction_rules.steps": sorted({step["step"] for step in redaction["scrubber"]}),
        "device_semantics": [key for key in semantics if not key.startswith("_")],
        **{f"translation_extract.{table}": list(entries) for table, entries in translations.items()},
        "easymode_extract": list(easymodes),
        "easymode_extract.option_presets": list(easymodes["option_presets"]),
        "easymode_extract.rules": [rule["id"] for rule in easymodes["cross_validations"]["rules"]],
        "easymode_extract.sender_types": [
            f"{channel_type}: {sender_type}"
            for channel_type, entry in easymodes["channel_metadata"].items()
            for sender_type in entry["sender_types"]
        ],
        "profiles.aliases": [
            f"{alias}: {target}" for alias, target in _load(_DATA / "profiles" / "_receiver_type_aliases.json").items()
        ],
        "profiles": [
            f"{path.name.removesuffix('.json.gz')}: {sender_type}: {profile['id']}"
            for path in (_DATA / "profiles").glob("*.json.gz")
            for sender_type, entry in _load(path).items()
            for profile in entry["profiles"]
        ],
    }
    return {document: sorted(entries) for document, entries in sorted(keys.items())}


def removed(*, released: dict[str, list[str]], current: dict[str, list[str]]) -> list[str]:
    """Return the released keys the data no longer has."""
    return [
        f"{document}: {key}"
        for document, entries in released.items()
        for key in sorted(set(entries) - set(current.get(document, ())))
    ]


def main() -> int:
    """Update the list."""
    current = collect()
    released = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.is_file() else {}
    if (gone := removed(released=released, current=current)) and "--accept-removals" not in sys.argv[1:]:
        print("ERROR: released keys are missing, the list was not changed:", file=sys.stderr)
        for entry in gone:
            print(f"  {entry}", file=sys.stderr)
        return 1
    LEDGER.write_text(json.dumps(current, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{sum(map(len, current.values()))} keys written to {LEDGER}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
