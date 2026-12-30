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
[OpenCCU-Base](https://github.com/OpenCCU/OpenCCU-Base), the base of the
OpenCCU firmware with components of eQ-3 AG, and from compatible distributions such as
[OpenCCU](https://github.com/OpenCCU/OpenCCU).

Specifically these files:

- `openccu_data/data/easymode_extract.json.gz`
- `openccu_data/data/translation_extract.json.gz`
- `openccu_data/data/translation_custom/*.json` _(curated additions, MIT)_
- `openccu_data/data/profiles/*.json`
- `openccu_data/data/device_images/250/**/*.png`

are obtained by parsing TCL configuration and JavaScript translation files
under `www/` of OpenCCU-Base; the device images are unmodified byte-for-byte
copies from `www/config/img/devices/250/` of OpenCCU-Base. They retain the licensing of the original
upstream sources. Per OpenCCU-Base's `licenses/licenses.md`, files are
published under the "Homematic Software License" version 2.0 (HMSL 2.0)
unless stated otherwise. The same file lists `src/webui`, which is installed to
`www`, as Apache 2.0 "if not stated otherwise"; it has no entry for `www/`
itself. This package therefore treats the extracted artifacts as HMSL 2.0,
except the two images named below.

The device images of the homebrew (HB) devices are a separate case: per the same
file they come from [Icons8](https://icons8.com) and
[Flaticon](https://www.flaticon.com) (popcic) and keep those licenses. They are
**not** part of this repository. The `hb-*.png` files here are drawings made for
this project from the device names and descriptions, not from those images; they
and their sources in `artwork/homebrew_device_images/` are released under the MIT
License. The two exceptions the file names are included
under the Apache License 2.0: `hb-lc-bl2-rd.png` and `hb-cdl-6.png`. Its text is
in [`licenses/Apache-2.0.txt`](./licenses/Apache-2.0.txt).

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
