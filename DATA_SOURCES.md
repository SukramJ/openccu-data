# Data sources

Where the artifacts in `openccu_data/data/` come from and how to regenerate
them.

Measurements in this document were taken on 2026-12-30. Re-check them before
relying on them for a later release.

## Current source

| What                                   | Value                                                      |
| -------------------------------------- | ---------------------------------------------------------- |
| OpenCCU release                        | `3.89.16.20261223`                                         |
| OpenCCU-Base revision the release pins | `26b0a7782522ea932b212dab1b687ce9a34c471d` (tag `3.89.16`) |
| Repository                             | `github.com/OpenCCU/OpenCCU-Base`, document root `www/`    |

The pin is `OPENCCU_BASE_VERSION` in
`buildroot-external/package/openccu-base/openccu-base.mk` of
[OpenCCU](https://github.com/OpenCCU/OpenCCU). OpenCCU itself is a Buildroot
build system and has no extractable `www/`.

## Regenerating

`make extract-release REL=3.89.16.20261223` reads the pin of the release, exports that
revision and extracts from it. It expects the repositories `OpenCCU` and `OpenCCU-Base`
next to this one. By hand:

```bash
REL=3.89.16.20261223
PIN=$(git -C ../OpenCCU show "$REL:buildroot-external/package/openccu-base/openccu-base.mk" \
  | sed -n 's/^OPENCCU_BASE_VERSION = *//p')
SRC=$(mktemp -d)
git -C ../OpenCCU-Base archive "$PIN" www | tar -x -C "$SRC"
OPENCCUBASE_PATH="$SRC" make extract
```

`make extract` without `OPENCCUBASE_PATH` reads the checkout `.env` names, on
whatever revision it is.

An extractor compares its result with the artifacts it would replace. If an
entry is missing (a text, a parameter, an image), it names the first ones of each table,
ends with exit code 1 and changes nothing. The usual reason is a source file that was moved or
renamed upstream, so the extractor has to follow. Only if the data are really gone
upstream, run it again with `ALLOW_SHRINK=1`.

Then run `python script/released_keys.py`. It adds new keys to
`tests/released_keys.json` and refuses if a released key is missing, see
[`README.md`](./README.md).

## Why a running CCU is not a source

As of 2026-08-28 the firmware was built from `OpenCCU/occu` plus a stack of WebUI
patches, and only a running CCU served the patched files. OpenCCU has since moved
to OpenCCU-Base, and the patch stack for the base is gone from the release.

Measured against a CCU over HTTP before that source was removed:

- The translation archive is byte-identical with and without the CCU merged in.
- All 208 sender profiles the extractor read from the CCU equal the ones from the
  checkout. For 16 receiver types it found nothing on the CCU and fell back to
  the checkout.
- Both deviations this document used to track are resolved in OpenCCU-Base:
  `wsmLinkOutputBehaviour` in the English `WATER_SWITCH_VIRTUAL_RECEIVER` texts
  is `"Flow"`, and `PROFILE_3(LONG_PROFILE_ACTION_TYPE)` in
  `BLIND_VIRTUAL_RECEIVER/KEY_TRANSCEIVER.tcl` is `1`.

The extractors therefore read a checkout only. `CCU_URL`, which used to name a
CCU, is no longer supported: when it is set, the easymode, translation and
profile extractors print a notice and ignore it.

## Known deviations from the firmware

- **`CCU3.png`.** OpenCCU replaces this device image with its own
  (`buildroot-external/overlay/WebUI-openccu/www/config/img/devices/250/`). The
  device-image extractor reads OpenCCU-Base only, so the committed file is the
  one of OpenCCU-Base. It is the only 250 px device image in that overlay.
- **Images of homebrew devices** are this project's own drawings instead of the
  WebUI's images, for license reasons, see [`NOTICE.md`](./NOTICE.md).

## Generating on each OpenCCU release

A workflow could regenerate the artifacts whenever
OpenCCU cuts a release, with the commands above. It does not exist yet.

## What the extractors support

**Two layouts.** Each extractor carries its own `_resolve_www_root()` and picks
the candidate that holds `config/`: `<checkout>/www/` (OpenCCU-Base) or
`<checkout>/WebUI/www/` (an `occu` tree). `tests/test_www_root_resolution.py`
covers this.

**Reproducible output.** The archives are gzip with `mtime=0` and an empty
filename field, so an unchanged input produces byte-identical files.

## Related

- [`README.md`](./README.md) — usage and environment variables
- [`NOTICE.md`](./NOTICE.md) — licensing of the extracted artifacts
- [`CLAUDE.md`](./CLAUDE.md) — architecture notes for contributors
