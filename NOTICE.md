# NOTICE

This repository ships two distinct kinds of files that are governed by
different licenses. Please respect both when redistributing.

## 1. Original code (MIT License)

All Python source code in this repository — extractor modules, CLI entry
points, tests, and packaging metadata — is original work and licensed under
the [MIT License](./LICENSE).

This covers everything under:

- `openccu_data/` (except the `data/` subtree, see below)
- `script/`
- `tests/`
- top-level configuration files (`pyproject.toml`, `.pre-commit-config.yaml`,
  …)

## 2. Extracted data artifacts (eQ-3 Homematic Software License)

The committed data artifacts under `openccu_data/data/` are derivative works
generated from
[OpenCCU-Base](https://github.com/homematicip/OpenCCU-Base) maintained by
eQ-3 AG, and from compatible distributions such as
[OpenCCU](https://github.com/OpenCCU/OpenCCU).

Specifically these files:

- `openccu_data/data/easymode_extract.json.gz`
- `openccu_data/data/translation_extract.json.gz`
- `openccu_data/data/translation_custom/*.json` _(curated additions, MIT)_
- `openccu_data/data/profiles/*.json`
- `openccu_data/data/device_images/250/**/*.png`

are obtained by parsing TCL configuration and JavaScript translation files
under `www/` of OpenCCU-Base; the device images are unmodified byte-for-byte
copies of `www/config/img/devices/250/` of OpenCCU-Base. They retain the licensing of the original
upstream sources. Per OpenCCU-Base's `licenses/licenses.md`, files are
published under the "Homematic Software License" version 2.0 (HMSL 2.0)
unless stated otherwise; `www/` is not listed among the exceptions there.

Its text is in [`licenses/HMSL-2.0.txt`](./licenses/HMSL-2.0.txt), unchanged
from OpenCCU-Base's `licenses/HMSL2.txt`. Whoever receives or uses a copy of
these files is bound by it, and whoever passes a copy on has to bind the
recipient to it and to leave its text in place.

The `translation_custom/` files are the exception inside the data tree: they
contain hand-curated translation overrides authored by the openccu-data
maintainers and are released under the MIT License together with the rest of
the code.

The same holds for the curated documents `openccu_data/data/device_semantics.json`,
`openccu_data/data/feature_catalog.json`, `openccu_data/data/diagnosis_catalog.json`,
`openccu_data/data/redaction_rules.json`, the fixtures under
`openccu_data/data/diagnosis_fixtures/` and the JSON Schemas under
`openccu_data/data/schemas/`: they are not derived from
OpenCCU-Base or OpenCCU, are authored by the openccu-data maintainers and are
released under the MIT License.

## Trademarks

"Homematic" and "HomematicIP" are trademarks of eQ-3 AG. This project is not
affiliated with or endorsed by eQ-3 AG.
