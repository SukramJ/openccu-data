# Version 2027.1.0 (2027-01-01)

## What's Changed

### Added

- **`tests/released_keys.json` and `script/released_keys.py`** keep the keys that consumers can know. A test fails if
  one is removed.
- **`make extract-release REL=…`** extracts from the OpenCCU-Base revision a release of OpenCCU pins.
- **`script/check_wheel.py`** checks the built wheel in the tests and before a release.

### Changed

- **An extractor refuses a result that misses entries of the artifacts it replaces**, names them and changes
  nothing. `ALLOW_SHRINK=1` accepts it. Before, a file that upstream had renamed gave a smaller archive and exit code 0.
- **`OUTPUT_DIR` means the data directory for every extractor.** The profile extractor writes to `profiles/` below it.
- **An interrupted extraction leaves the former files**, and the files of a receiver type that is gone are removed.
- **`DiagnosisObject.from_wire` accepts a severity or responsibility it does not know** and reads it as `error` or
  `open`. A diagnosis of a newer openccu-loom stays visible instead of being closed.
- A code of the diagnosis catalogue has to declare the placeholders its parent's texts use.

### Fixed

- **Order of the HmIP channel settings:** `HEATING_CLIMATECONTROL_TRANSCEIVER`,
  `HEATING_CLIMATECONTROL_SWITCH_TRANSMITTER`, `ALARM_COND_SWITCH_RECEIVER`, `LEVEL_COMMAND_TRANSMITTER_HUMIDITY` and
  `LEVEL_COMMAND_TRANSMITTER_TEMPERATURE` have a `parameter_order` now. `SHUTTER_VIRTUAL_RECEIVER` and
  `ALARM_SWITCH_VIRTUAL_RECEIVER` no longer list parameters of other channel types, and the two option presets
  `_INLINE_SHUTTER_VIRTUAL_RECEIVER_*` that came with them are gone.
- An option whose texts depend on another parameter gets no preset, instead of the texts of one case.
- **31 English texts** have quotation marks and apostrophes instead of control characters.
- **Texts of 18 receiver types** have umlauts instead of percent escapes (`Bet%E4tigung`).
- The loaders raise `ValueError` for a document with a missing key, as documented.

# Version 2026.12.14 (2026-12-31)

## What's Changed

### Added

- **`SECURITY.md`** names the private way to report a security problem.

### Changed

- **The redaction rules find more identifiers in free text.** In the scrubber of
  `redaction_rules.json`, `hex_run` matches 15 hex digits or more (was 32; decimal digits alone from
  21), a UUID and an SGTIN in dashed groups; `device_address` also matches a BidCos address in lower
  case; `mac` also matches without separators and in dotted groups, both with at least one letter.
- **The scrubber has two more steps**, a second `device_address` and a second `mac` after `ip`, for
  identifiers next to an underscore. A producer that applies the list as it is needs no change. One
  that looks steps up by name, or carries its own copy, has to take the whole list over.
- **Python producers compile the patterns with `re.ASCII`**, so they match as in Go. Without the flag
  an identifier directly next to a letter such as "ä" is missed.
- **The extractors read a local checkout only** (`OPENCCUBASE_PATH`). A running CCU (`CCU_URL`) is
  no longer supported as a source: a set variable prints a notice and is ignored.
- **The device-image extractor stops on an unexpected source entry**: a symbolic link, or an image
  that does not begin with the PNG signature. It lists them and leaves the output as it is. A
  symbolic link on the way from the checkout to the images, `www` included, stops it too.
- **A release needs a tag on `main` that equals `VERSION`**, and the package on PyPI is built from
  the tagged commit with pinned build tools.

### Fixed

- **Extracted texts hold no HTML.** Character references are decoded before tags are removed, and a
  tag cut off at the end of a text goes too, if it has an attribute or is a closing tag; a
  comparison such as `A<B` stays. 86 easymode descriptions lose a trailing `<br />`, and
  four a trailing space. `help_kind_of` is the whole help text now instead of its first words.
- **Words in angle brackets stay.** Four UI labels per language are there now, such as
  `<Systemvorgabe>` / `<default>`, and `generaldevicerenamechannelhinttooltip` reads
  "Gerätename<Trennzeichen>Kanalnummer". A consumer that shows a text as HTML has to escape it.
- The English help texts `serial_format` and `serial_format_v2` have their line breaks.

# Version 2026.12.13 (2026-12-31)

## What's Changed

### Fixed

- **`LONG_PROFILE_ACTION_TYPE` has its own name**: "Profilaktion (lang)" / "Profile action type
  (long)". The extracted text is "Langer Tastendruck" / "Long keypress", which names the keypress
  and not the setting, so an editor showed it next to "Profilaktion (kurz)" as if it were a heading.

# Version 2026.12.12 (2026-12-30)

## What's Changed

### Added

- **Images for the homebrew devices.** 69 own line drawings (MIT) take the place of the `hb-*.png`
  files that are under Icons8 and Flaticon licenses in OpenCCU. Every file `device_icons` names is
  there again, so a consumer needs no fallback for them. The drawings show what a device does, not
  its real housing; the SVG sources are in `artwork/homebrew_device_images/`.

# Version 2026.12.11 (2026-12-30)

## What's Changed

### Changed

- **The extracted data is on OpenCCU 3.89.16.20261223** (OpenCCU-Base 3.89.16, `26b0a778`).
  `device_icons` grows from 535 to 625 models, mostly homebrew (`HB-*`) devices, and the
  translations gain about 250 parameter names, 135 parameter values and 590 UI labels per language.
  Ten UI labels that OpenCCU removed are gone, and `hmip-esi-ind` is now `hmip-esi-i`. Many texts
  are corrected upstream.
- **Link profiles cover every sender type** of a receiver: 494 sender entries in the existing files
  and eight new receiver types (`AIRFLAP`, `FAN`, `JPWNDCTRL`, `SERVO`, `SIGNAL_CHIMEHB`,
  `SIGNAL_LEDHB`, `SIGNAL_LEDHBOURGBWLEDFX`, `SIGNAL_LEDHBRC6`). The earlier files came from a
  running CCU, where the extractor only finds the sender types of a fixed list. Existing entries
  change in their texts only. `easymode_extract.json.gz` gains the same eight types.
- **Images of homebrew devices are not included**, except `hb-lc-bl2-rd.png` and `hb-cdl-6.png`: the
  others are under Icons8 and Flaticon licenses. `device_icons` still names them, so a consumer
  needs a fallback for a file that is not there.

### Fixed

- The translation extractor took a `//` inside a string for a comment. One such label in OpenCCU
  3.89.16 made it drop the whole file `translate.lang.extension.js` in both languages.
- The profile extractor reads ISO-8859-1 files of a local checkout correctly, and no longer takes
  the helper files `TEMPLATE.tcl` and `getOutputBehaviour.tcl` for sender types. This removes the
  placeholder sender `TEMPLATE` from the `HMW_BLIND`, `HMW_DIMMER` and `HMW_SWITCH` profiles.

# Version 2026.12.10 (2026-12-30)

## What's Changed

### Changed

- **The redaction rules find BidCos serials in free text.** The pattern of the scrubber step
  `device_address` in `redaction_rules.json` also matches three capital letters and seven digits,
  with or without a channel (`DEQ1234567:1`). A producer that reads the pattern from the file needs
  no change; one that carries its own copy takes it over.

# Version 2026.12.9 (2026-12-24)

## What's Changed

### Added

- **Feature `device.firmware_files`** in the feature catalogue: list, upload and delete the device
  firmware files stored on a CCU. openccu-loom offers it on a CCU; openccu-lite manages these files
  on its own page, and a direct connection does not have it.

### Changed

- **The condition of `hub.sysvars.push` names the OpenCCU release** instead of a nightly build:
  the `ValueChange.*` methods of the JSON-RPC API are part of OpenCCU 3.89.16.20261223. The
  requirement itself stays the capability `valuechange`.
- **The package carries the text of the Homematic Software License 2.0**, which covers the extracted
  data, and its metadata names both licences (`MIT AND LicenseRef-HMSL-2.0`). `NOTICE.md` states the
  conditions of that licence instead of a summary.

# Version 2026.12.8 (2026-12-19)

## What's Changed

### Changed

- **Step `check-callback-allowlist` of `callback-source-refused` fits a switch as well as a list**
  (openccu-data#73). The text asked to add the CCU's address to the allowed callback sources or to
  empty the list; a consumer whose allow-list is a switch derived from the configured CCU hosts
  (openccu-loom `callback.restrict_source_ips`) has no list to edit. It now asks to make sure the
  callbacks come from an address the allowed sources accept, or to turn the restriction off. The
  step id is unchanged.

# Version 2026.12.7 (2026-12-19)

## What's Changed

### Added

- **Diagnosis code `callback-source-refused`** (openccu-data#71): the allowed callback sources
  refuse the CCU's own callbacks on a listener. Kind `ccu-reachability`, severity error,
  responsibility user (the allow-list is the operator's configuration), placeholders
  `interface_id` and `listener`. It ranks below `call-retry-exhausted` and above
  `ccu-reported-error` and `callback-unreachable-from-ccu`, whose overdue PONGs it explains.
- **Diagnosis code `callback-shared-registration`** (openccu-data#71): at least two PONGs carried
  the interface's own id while no ping of it was owed, the trace of a second client registered
  under the same id. Severity warning, responsibility environment, placeholder `interface_id`.
  One such PONG is not enough, since a PONG of an earlier run's ping produces it too. It ranks
  last.

### Changed

- **Signal record v1 of `ccu-reachability` gains `callback_refused` and
  `pong_unasked_not_owed`**, both read from go-hmrpc v0.2.14 (`receiver.Config.OnPeerRefused`,
  `ccu.PongUnasked` of kind `UnaskedNotOwed`). Every fixture of the kind carries them; six new
  fixtures pin both codes, the threshold and their rank.

# Version 2026.12.6 (2026-12-19)

## What's Changed

### Added

- **Diagnosis code `call-retry-exhausted`** (openccu-data#69, openccu-loom #1289): a call that
  failed on its last allowed retry attempt while the connection itself is healthy — the case the
  incident journal recorded as `retry_exhausted` and no other code covered. Kind
  `ccu-reachability`, severity warning, responsibility open, placeholders `interface_id` and
  `method`. It ranks below every `failure_reason` code and above the two codes from a connection
  whose calls still succeed (`ccu-reported-error`, `callback-unreachable-from-ccu`).

### Changed

- **Signal record v1 of `ccu-reachability` gains `retry_exhausted_method`**: the method of the
  newest call that exhausted its retries, `null` once a call of that method succeeds on the
  interface. Every fixture of the kind carries it; three new fixtures pin the code and its rank.

# Version 2026.12.5 (2026-12-17)

## What's Changed

### Added

- **Diagnosis kind `command`** (openccu-data#66, openccu-loom #1283): fourteen codes for the
  outcome of one write — target, paramset or parameter unknown, device not answering, config
  pending, queued for wake-up, unconfirmed, CCU-reported error, CCU unreachable, reply lost,
  timeout, circuit open, shed, permission denied — with en/de summary and steps. Only codes with
  a detectable signal enter; a fault code is mapped only where rfd or hs485d states its meaning,
  so every HmIP fault stays `command-ccu-reported-error`. Duty cycle, a busy radio and an invalid
  value stay candidates.
- Signal record v1 of `command` in the fixture schema and one fixture per code, plus the records
  that separate -5 after an unsupported receive mode, -1 on a reachable device, an HmIP -2 and a
  device with both BURST and WAKEUP.

### Changed

- **Every catalogue code names its `signal`** — the condition on its kind's signal record, with
  the firmware line where the CCU states it. The field is required; the thirteen
  `ccu-reachability` codes carry theirs.

# Version 2026.12.4 (2026-12-17)

## What's Changed

### Added

- **Backend-neutral diagnosis object** (openccu-loom ADR 0098 point 8). New module
  `openccu_data.diagnosis` with `DiagnosisObject` (key, code, parent chain, kind, severity,
  responsibility, shared, likely, scope, placeholders, report id, state, since) and
  `DiagnosisScope`, read from and written to openccu-loom's wire form (`from_wire` / `to_wire`,
  the item of `GET /api/v1/diagnoses` and the payload of `diagnosis.changed`). The type lives
  here, next to the catalogue, so homematicip_local reads one object whichever backend
  produced it.
- `DiagnosisSet`, the open set a consumer reconciles against: `replace` takes a full snapshot
  and reports a key that left the set as `cleared` (a change missed while disconnected heals
  there); `apply` takes one change, where a code change on the same key replaces the code.

# Version 2026.12.3 (2026-12-16)

## What's Changed

### Added

- **CCU diagnosis catalogue** (openccu-loom ADR 0098, step 1). New curated document
  `data/diagnosis_catalog.json` with the `diagnosis_catalog` accessor module: one entry per CCU
  diagnosis code with its kinds, responsibility, likely flag, HA severity, optional action
  (`reauth`), parent and origin, and an en/de summary and guided steps with stable ids. Seeded
  with the thirteen first-wave codes of kind `ccu-reachability`, each with origin `loom` until an
  aiohomematic producer is confirmed.
- **Shared classifier fixtures** under `data/diagnosis_fixtures/<kind>/`: a normalised signal record
  and the code and responsibility every producer must derive from it. Every code has one fixture at
  least; a fixture without a diagnosis guards against a classifier that always fires.
- **Redaction rule list** `data/redaction_rules.json` for the public variant of a diagnostic report:
  identifier classes, per-report HMAC tokens that keep their class (`device#a1b2c3d4`), the
  allow-list for attribute keys and the free-text scrubber order.
- JSON Schemas for the three documents under `data/schemas/`.

### Changed

- New test dependency `jsonschema` 4.26.0 (MIT) for the schema conformance tests.

# Version 2026.12.2 (2026-12-16)

## What's Changed

### Fixed

- **Feature catalog.** `hub.sysvars.push` and `hub.sysvars.change_time` are openccu-loom feature keys now
  (origin `loom`, listed right after `hub.sysvars` in loom's order). Pushed device values on CCU-Jack
  (direct) are conditional instead of supported: aiohomematic polls CCU-Jack by default and receives
  pushed values only when the integration delivers them via MQTT.

# Version 2026.12.1 (2026-12-16)

## What's Changed

### Added

- **Feature catalog.** New curated document `data/feature_catalog.json` with the
  `feature_catalog` accessor module: one entry per backend feature — the
  openccu-loom feature keys verbatim plus catalog-only keys (pushed system
  variable values, persisted change time, pushed device values, direct links,
  parameter sets, week schedules, the loom daemon features) — with en/de names,
  the default delivery (push / poll / hybrid / on demand) and one support cell
  per system variant (CCU, OpenCCU, OpenCCU HA app, OpenCCU Lite, CCU-Jack,
  Homegear) and access path (direct, via openccu-loom). A conditional cell names
  what it requires: a token scope, an add-on, a backend capability or a
  configuration switch. Features of OpenCCU nightly builds are a capability
  requirement, never a version. The loader validates the document on load.

# Version 2026.12.0 (2026-12-13)

## What's Changed

### Changed

- The package data is unchanged. The tests also run on Python 3.15, and the development tooling moves to ruff
  0.17.7 (the pre-commit hook now runs the same ruff as the test requirements).

# Version 2026.9.1 (2026-09-29)

## What's Changed

### Added

- **Device images.** `openccu_data/data/device_images/250/` now carries the
  CCU WebUI device images — the 250 px variant, including the `coupling/`
  subdirectory — as byte-identical copies of
  `www/config/img/devices/250/` from OpenCCU-Base (297 PNGs, ~7.5 MB). The
  new `openccu-extract-device-images` extractor (`make extract-device-images`)
  copies them and then checks that every filename referenced by the
  `device_icons` table exists; a missing one is listed and fails the run.
  Consumers without a WebUI can render device images from this tree. The
  images are not part of the Python package data.

# Version 2026.9.0 (2026-09-07)

## What's Changed

### Added

- **Channel-typed labels for `CHANNEL_OPERATION_MODE` on the HmIP door-lock
  drive.** The parameter appears on three channel types of an HmIP-DLP with a
  different VALUE_LIST on each, and no source carries a label for any of the
  tokens: not the extract, not the CCU's own `stringtable_de.txt`, not the
  WebUI language files, not the OpenCCU-Base sources. Consumers fell back to
  whatever the unqualified `channel_operation_mode=<index>` entries happened
  to say, which came from an unrelated device. The curated overlay now names
  all three enums, keyed by channel type so no other type can borrow them:

  - `door_lock_transceiver`: `IGNORE_DOOR_OPEN`, `SKIP_HOLD_TIME_OPENING`,
    `SKIP_RELOCK_DELAY_CLOSING`,
    `SKIP_HOLD_TIME_OPENING_RELOCK_DELAY_CLOSING`
  - `acceleration_transceiver`: `OFF`, `TILT_DETECTION`, `ANY_MOTION`,
    `TILT_AND_MOTION_DETECTION`
  - `door_state_transceiver`: `OFF`, `ON`, `ON_AUTO_CALIBRATION`

  The wording is derived from the CCU's own terms for the neighbouring
  settings (`stringTableDoorLockHoldTime` "Haltezeit beim Öffnen",
  `stringTableAutoRelockDelay` "Wartezeit vor Auto Relock"), because the CCU
  has none for the enum values themselves. The VALUE_LISTs were captured
  read-only from a live HmIP-DLP on CCU firmware via
  `Interface.getParamsetDescription`.

### Fixed

- **`channel_types_de[door_lock_transceiver]` said "Tüschlossantrieb".** The
  typo is upstream — `translate.lang.channelDescription.js` carries
  `chType_DOOR_LOCK_TRANSCEIVER = Tüschlossantrieb` while every neighbouring
  string in the same file, `chType_DOOR_LOCK_STATE_TRANSMITTER` included,
  spells "Türschlossantrieb". The curated overlay corrects it.

# Version 2026.8.1 (2026-08-28)

## What's Changed

### Changed

- **Breaking (extraction only):** the local source is now an
  [OpenCCU-Base](https://github.com/homematicip/OpenCCU-Base) checkout instead
  of an OCCU checkout. The extractors read from `<checkout>/www/` — the
  `WebUI/` level of the old OCCU layout is gone — and the environment variable
  `OCCU_PATH` is renamed to `OPENCCUBASE_PATH`. Existing `.env` files and CI
  jobs need the new name; the published data artifacts and their format are
  unaffected.
- All three extractors now resolve a relative `OPENCCUBASE_PATH` against the
  repository root. Previously only `easymodes` did; `translations` resolved
  against the current working directory and `profiles` not at all, so a
  relative path only worked when invoked from the repo root.
- Both source layouts are accepted: `<checkout>/www/` (OpenCCU-Base) and
  `<checkout>/WebUI/www/` (an OCCU tree, including the patched one the OpenCCU
  firmware build produces). The layout is detected by which candidate carries
  `config/`, so the same command works against either checkout.
- `easymode_extract.json.gz` and `translation_extract.json.gz` are now written
  reproducibly (`mtime=0`, empty filename in the gzip header), matching what
  the profile extractor already did. Previously every run produced a different
  file even when the extracted data was unchanged.
- New [`DATA_SOURCES.md`](./DATA_SOURCES.md) documenting where the artifacts
  come from: the three upstream trees (OpenCCU-Base, the OpenCCU build system,
  a running CCU), why a live CCU is still required today, the transition to
  OpenCCU-Base under way upstream, and the deferred plan to generate the
  artifacts on each OpenCCU release.
- Documentation and metadata now refer to OpenCCU-Base and
  [OpenCCU](https://github.com/OpenCCU/OpenCCU) instead of OCCU and
  RaspberryMatic. `NOTICE.md` names the applicable upstream license as HMSL 2.0
  per OpenCCU-Base's `licenses/licenses.md`.

# Version 2026.7.2 (2026-08-01)

## What's Changed

### Fixed

- The easymode and profile extractors now decode HTML character references
  (`&auml;`, `&amp;`, `&nbsp;`, …) in display strings via `html.unescape`,
  matching what the translation extractor has always done. Regenerated the
  affected artifacts: 36 profile files (197 strings) and the easymode
  archive — every change is a decoded reference, a stripped tag, or an
  `&nbsp;` folded to a plain space. A parametrised test now asserts the
  property over every artifact.

### Added

- `Makefile` wrapping the common dev tasks (`make help` lists all targets).

# Version 2026.7.1 (2026-07-21)

## What's Changed

### Changed

- Regenerated `easymode_extract.json.gz`, `translation_extract.json.gz` and the
  `BLIND_VIRTUAL_RECEIVER`, `SHUTTER_VIRTUAL_RECEIVER` and
  `WATER_SWITCH_VIRTUAL_RECEIVER` profiles from the latest OCCU sources.
  Notable data changes: new `SHORT_OUTPUT_BEHAVIOUR` parameter in the
  water-switch profiles, `LONG_PROFILE_ACTION_TYPE` narrowed to a fixed
  value in the blind/shutter profiles, and revised German/English help
  texts and value labels in the translation extract.

# Version 2026.7.0 (2026-07-19)

## What's Changed

### Added

- New curated artifact `data/device_semantics.json` with a
  `device_semantics` accessor module: shared device classifications for
  downstream consumers. First classification: `doorbell_models`
  (`HM-Sen-DB-PCB`, `HmIP-DBB`, `HmIP-DSD-PCB`) — devices whose
  press/ring channel is a doorbell rather than a generic button, so
  aiohomematic/homematicip_local and openccu-loom map the ring press
  onto their platform's doorbell semantics (e.g. Home Assistant's
  standard `ring` event type) from one source of truth.

# Version 2026.6.1 (2026-06-27)

## What's Changed

### Fixed

- Restored the curated device-model labels for `HmIP-DLP`, `HmIP-UDI-SMI55`,
  `HmIP-SMO230` and `HmIP-SWDO-PL-2` in `translation_custom/device_models_{de,en}.json`.
  These models ship only as `device_icons` in the extract (no `device_models`
  entry), so without the curated overlay label they fall back to the raw model
  id in downstream consumers.

# Version 2026.6.0 (2026-06-27)

## What's Changed

### Changed

- Regenerated `easymode_extract.json.gz` and `translation_extract.json.gz`
  from the latest OCCU sources.

# Version 2026.5.0 (2026-05-10)

## What's Changed

### Changed

- Regenerated `easymode_extract.json.gz` and `translation_extract.json.gz`
  from the latest OCCU sources.

# Version 2026.4.1 (2026-04-24)

## What's Changed

### Added

- Initial release.
- Easymode metadata extractor (relocated from `aiohomematic/script/extract_ccu_easymodes.py`).
- CCU WebUI translation extractor (relocated from `aiohomematic/script/extract_ccu_translations.py`).
- Easymode link-profile extractor (relocated from `aiohomematic-config/script/parse_easymode_profiles.py`,
  python-dotenv dependency replaced with stdlib `_load_dotenv`).
- Vendored data artifacts (`easymode_extract.json.gz`, `translation_extract.json.gz`,
  `translation_custom/*.json`, `profiles/*.json.gz`) for downstream consumers.
- Per-receiver profile files written gzipped (`<RECEIVER>.json.gz`) for
  significantly smaller repository size while preserving lazy loading.
- Project documentation (`README.md`, `CLAUDE.md`, `NOTICE.md`).
- `.pre-commit-config.yaml` with ruff, codespell, bandit, yamllint, prettier,
  mypy.
- GitHub workflows: `test-run.yaml` (pytest + coverage), `pre-commit.yml`
  (prek hook validation), `release-on-tag.yml`, `python-publish.yml`.
- Bootstrap scripts (`script/setup`, `script/bootstrap`, `script/run-in-env.sh`).
