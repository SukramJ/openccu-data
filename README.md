# openccu-data

Extract and distribute Homematic CCU configuration metadata
(translations, easymodes, link profiles, device images) from
[OpenCCU-Base](https://github.com/OpenCCU/OpenCCU-Base) /
[OpenCCU](https://github.com/OpenCCU/OpenCCU).

This repository is the **single source of truth** for the data artifacts that
are consumed by [aiohomematic](https://github.com/sukramj/aiohomematic) and
[aiohomematic-config](https://github.com/sukramj/aiohomematic-config). Both
projects vendor the produced JSON archives at runtime.

## What this provides

| Extractor                       | Source                               | Output                                                                                 |
| ------------------------------- | ------------------------------------ | -------------------------------------------------------------------------------------- |
| `openccu-extract-easymodes`     | TCL config under `config/easymodes/` | `openccu_data/data/easymode_extract.json.gz`                                           |
| `openccu-extract-translations`  | JS translation files + stringtable   | `openccu_data/data/translation_extract.json.gz` + `translation_custom/`                |
| `openccu-extract-profiles`      | TCL link-profile files per receiver  | `openccu_data/data/profiles/<RECEIVER_TYPE>.json.gz` (+ `_receiver_type_aliases.json`) |
| `openccu-extract-device-images` | PNGs under `config/img/devices/250/` | `openccu_data/data/device_images/250/` (byte-identical, incl. `coupling/`)             |

All four read a local OpenCCU-Base checkout
(`OPENCCUBASE_PATH=/path/to/OpenCCU-Base`). Which revision to use is not a free
choice — see [`DATA_SOURCES.md`](./DATA_SOURCES.md): the artifacts are generated
from the OpenCCU-Base revision an OpenCCU release pins. A running CCU
(`CCU_URL`) is no longer supported as a source: when the variable is set, the
first three print a notice and ignore it.

The device-image extractor runs after the translation extractor: every filename in the `device_icons`
table of `translation_extract.json.gz` must exist in the copied tree, and a
missing one fails the run.

### Images of homebrew devices

The images of homebrew devices (`hb-*.png`) are not the ones the WebUI shows.
According to OpenCCU-Base's `licenses/licenses.md` those come from Icons8 and
Flaticon and keep the licenses of those providers, and it is not settled whether
they may be redistributed. This repository has its own line drawings under the
same file names. They show what a device does, not its real housing.

Only `hb-lc-bl2-rd.png` and `hb-cdl-6.png` are taken from OpenCCU-Base; they are
under the Apache License 2.0. See [`NOTICE.md`](./NOTICE.md).

The sources are the SVG files in `artwork/homebrew_device_images/`. After a
change, `make render-drawings` writes the PNG files (needs `rsvg-convert`). A
homebrew device that is new in OpenCCU needs a drawing before the extractor
succeeds.

## Repository layout

```
openccu-data/
├── LICENSE                MIT (covers the code)
├── NOTICE.md              Data-artifact licensing (EQ-3/HMSL 2.0)
├── DATA_SOURCES.md        Where the artifacts come from; how to regenerate
├── README.md              this file
├── CLAUDE.md              guide for AI assistants
├── AI_POLICY.md           AI contribution policy
├── SECURITY.md            how to report a security problem privately
├── changelog.md
├── Makefile               common dev tasks (`make help`)
├── pyproject.toml
├── openccu_data/
│   ├── const.py
│   ├── easymodes/extractor.py        easymode metadata parser
│   ├── translations/extractor.py     CCU WebUI translation parser
│   ├── profiles/extractor.py         easymode link-profile parser
│   ├── device_images/extractor.py    device image copier + device_icons check
│   └── data/                         committed, vendored output
│       ├── easymode_extract.json.gz
│       ├── translation_extract.json.gz
│       ├── translation_custom/*.json
│       ├── profiles/*.json.gz (+ _receiver_type_aliases.json)
│       ├── feature_catalog.json      curated, MIT
│       ├── diagnosis_catalog.json    curated, MIT (see below)
│       ├── diagnosis_fixtures/<kind>/*.json
│       ├── redaction_rules.json
│       ├── schemas/*.schema.json
│       └── device_images/250/*.png (+ coupling/*.png)
├── script/                           CLI wrappers
└── tests/
```

## Installation

```bash
python -m pip install -e .[test]
```

No third-party runtime dependencies; only the standard library.

## Usage

### Console scripts

After installation, four console scripts are available on the PATH:

```bash
OPENCCUBASE_PATH=/path/to/OpenCCU-Base openccu-extract-easymodes
OPENCCUBASE_PATH=/path/to/OpenCCU-Base openccu-extract-translations
OPENCCUBASE_PATH=/path/to/OpenCCU-Base openccu-extract-profiles
OPENCCUBASE_PATH=/path/to/OpenCCU-Base openccu-extract-device-images
```

Output lands in `openccu_data/data/` by default. Override via `OUTPUT_DIR`.

### Without installation

```bash
OPENCCUBASE_PATH=/path/to/OpenCCU-Base python script/extract_easymodes.py
OPENCCUBASE_PATH=/path/to/OpenCCU-Base python script/extract_translations.py
OPENCCUBASE_PATH=/path/to/OpenCCU-Base python script/extract_profiles.py
OPENCCUBASE_PATH=/path/to/OpenCCU-Base python script/extract_device_images.py
```

### Environment variables

| Variable           | Purpose                                                                                                                                         |
| ------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `OPENCCUBASE_PATH` | Path to a local source checkout — `www/` (OpenCCU-Base) and `WebUI/www/` (OCCU) layouts both work; relative paths resolve against the repo root |
| `ALLOW_SHRINK`     | `1` accepts a result that misses entries of the artifacts it replaces; without it the run fails and changes nothing                             |
| `OUTPUT_DIR`       | Override the default output directory; the profiles go to `profiles/` below it                                                                  |
| `RECEIVERS`        | (`extract_profiles` only) comma-separated list of receiver channel types                                                                        |

`.env` files at the repository root are auto-loaded (existing env vars win).

## What a consumer can rely on

- While the `schema_version` of a document stays, entries and fields are only added. None is
  removed or renamed. The archives have no `schema_version`; the same holds for the keys of
  their translation tables, channel types, sender types, option presets and profile ids. The parameters listed
  for a channel type follow the WebUI. A removal of a wrong entry is named in the changelog.
  `tests/released_keys.json` lists the keys, and a test compares it with the data.
- A loader raises `ValueError` for a damaged document.
- The wheel holds everything below `data/` except `device_images/`, which is only in the repository.

## CCU diagnosis catalogue

The normative contract of openccu-loom
[ADR 0098](https://github.com/SukramJ/openccu-loom/blob/main/docs/adr/0098-ccu-diagnostic-reports.md):
a CCU fault reads the same in Home Assistant whether homematicip_local runs on
aiohomematic or on openccu-loom. Both producers emit codes from one catalogue,
and every text a user reads comes from it. Three curated documents (MIT), each
with a JSON Schema under `openccu_data/data/schemas/`; the module
`openccu_data.diagnosis_catalog` loads and validates them.

### `diagnosis_catalog.json` — the codes

`schema_version`, `codes{}`, `fallback.summary{en,de}` (placeholder `{code}`
only); keys starting with `_` are documentation. Per code:

| Field                                        | Meaning                                                                               |
| -------------------------------------------- | ------------------------------------------------------------------------------------- |
| `kinds[]`                                    | report kinds the code belongs to: `ccu-reachability`, `command`                       |
| `responsibility`                             | who has to act: `user`, `environment`, `ccu`, `device`, `loom`, `open`, `none`        |
| `shared[]`                                   | further responsibilities that may be involved; never repeats `responsibility`         |
| `likely`                                     | the verdict is inferred, not observed; the evidence says what could not be told apart |
| `severity`                                   | HA issue severity: `warning`, `error`, `critical`                                     |
| `action`                                     | `null` or `reauth`: the consumer starts the flow, not a hard-coded code               |
| `learn_more_url`                             | `null` or an `https://` URL                                                           |
| `parent`                                     | `null` or a code a consumer falls back to when it does not know this one              |
| `origin`                                     | which producers emit it: `both`, `loom`, `direct` (aiohomematic)                      |
| `signal`                                     | how it is detected: the condition on the kind's signal record, with the firmware line |
| `summary{en,de}`, `steps[{id, text{en,de}}]` | the texts; `{name}` placeholders only                                                 |
| `placeholders[]`                             | the placeholders a producer supplies; every text uses a subset                        |

Rules the loader and the tests enforce:

- **No reserved codes.** A code enters only with a fixture, and with a producer
  on each side its `origin` names. A code enters as `loom` and is widened to
  `both` only once aiohomematic's producer is confirmed.
- **Step ids are stable.** A text change keeps the id; a new step gets a new id.
  `tests/data/diagnosis_step_ids.json` records every published id; one leaves
  the catalogue only by moving to `retired`.
- A text uses only placeholders its code declares; en and de are both present.
- `parent` names an existing code, and the chain has no cycle.

### `diagnosis_fixtures/<kind>/*.json` — shared classifier fixtures

`{name, signals{…}, expect{code, responsibility}}`. The signal record is
normalised: the schema defines every name and value, and every signal is
required, so no fixture leaves a value to a producer's default. Each producer
maps its own observations onto the record and runs the fixtures in its own CI.
A fixture with `expect` null for both fields states that the record raises no
diagnosis. Signal record v1 of `ccu-reachability`:

| Signal            | Values                                                                                                                                        |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `failure_reason`  | `none`, `auth`, `timeout`, `network`, `circuit_breaker`, `internal`, `exhausted`, `unknown` — `timeout` wins over `network`                   |
| `rega_marker`     | boot marker `GET /ise/checkrega.cgi`: `serving` (answered `OK`), `not_serving`, `no_answer`, `unsupported` (401/403/404), `null` = not probed |
| `init`            | callback registration: `accepted`, `refused`, `no_callback_host`, `null` = not attempted                                                      |
| `pong_missed`     | consecutive overdue PONGs                                                                                                                     |
| `listener_bound`  | every callback listener the interface needs is bound                                                                                          |
| `advertised_host` | announced callback host; `""` = undetermined, `null` = not chosen yet                                                                         |
| `ccu_error`       | last `error(code, message)` callback of the CCU, or `null`                                                                                    |
| `stop`            | `operator`, `central_removed`, or `null`                                                                                                      |

Signal record v1 of `command`, one write attempt:

| Signal           | Values                                                                                                            |
| ---------------- | ----------------------------------------------------------------------------------------------------------------- |
| `outcome`        | `ok`, `fault`, `no_connection`, `reply_lost`, `timeout`, `circuit_open`, `shed` (never sent), `permission_denied` |
| `fault_code`     | the fault code when `outcome` is `fault`, else `null`                                                             |
| `interface`      | `bidcos_rf` (rfd), `bidcos_wired` (hs485d), `hmip_rf`, `hmip_wired`, `other`                                      |
| `method`         | `set_value`, `put_paramset`                                                                                       |
| `paramset`       | `values`, `master`, `link`                                                                                        |
| `rx_mode_sent`   | receive mode passed with the call: `none`, `wakeup`, `burst`, `other`                                             |
| `device_rx_mode` | `RX_MODE` bit set of the device description (1 ALWAYS, 2 BURST, 4 CONFIG, 8 WAKEUP, 16 LAZY_CONFIG), `0` = none   |
| `unreach`        | `UNREACH` on channel 0 true at the write or within the window                                                     |
| `config_pending` | `CONFIG_PENDING` on channel 0 true after the write                                                                |
| `confirmation`   | `confirmed`, `unconfirmed` (optimistic window closed without an event), `none` (no optimistic value)              |

Only fault codes whose meaning the open firmware states are mapped (rfd and
hs485d); every other fault, HmIP's included, is `command-ccu-reported-error`.
Duty cycle, a busy radio and an invalid value have no wire signal and stay
candidates.

### `redaction_rules.json` — the public variant of a report

Each producer implements these rules in its own language. The method source is
go-fabric's `diagreport/redact.go` (`Public`, `token`, `attrs`, `scrubber`);
the rules are restated here, not copied.

- **Identifier classes:** `host`, `ccu_serial`, `device`, `sysvar`, `program`,
  `central`, `url`; in free text also `mac` and `opaque` (long hex runs), and
  `value` for an unclassified attribute value. An IP address is tokenised in its
  address class (`ipv4-private`, `global`, …), so the class stays readable.
- **Tokens** are `<class>#<hash>`: the first 4 bytes of an HMAC-SHA256 over the
  value with a random per-report salt of 16 bytes, hex-encoded. One value keeps
  one token within a report and links to nothing outside it. `#` separates
  because address classes contain `-`.
- **Allow-list default:** an attribute value stays readable only if its key is
  a known descriptive key, or the value is a number, a bool or a duration. A key
  of `attribute_keys.identifier` is tokenised in its class; any other value
  becomes a `value` token, so a key added later is hidden until it is
  classified.
- **Interface ids** (`<central>-<interface>`) get no class of their own: the
  central part is a known identifier and is replaced, the interface name
  (`HmIP-RF`) stays readable.
- **URLs** keep their scheme; the host becomes a `host` token; user info, path
  and query are dropped.
- **Free-text scrubber, in order:** known identifiers (every value the report
  tokenised, at least 3 characters, longest first, case-insensitive); URIs; long
  hex runs; device addresses; MACs; IP addresses; device addresses and MACs next
  to an underscore. The patterns rely on this order, and a step name can occur
  twice, so apply the list as it is.
- **Python consumers compile the patterns with `re.ASCII`.** `\b` and `\s` are
  Unicode-aware in Python and ASCII-only in Go's RE2. With the flag both give the
  same result; without it Python misses an identifier next to a letter such as
  "ä". `tests/data/redaction_scrubber_cases.json` lists what is replaced and what
  stays, for a consumer to run as its own test.
- **Long hex runs:** 15 digits or more if one is a letter, 21 or more if all are
  decimal; a UUID; the SGTIN of a HomematicIP device in groups of four.
- **Device addresses:** the pattern matches two forms, each with an optional
  `:channel`: the 14-digit hex form HmIP-RF reports on a CCU, and the BidCos
  form of three letters and seven digits. OpenCCU-Base describes the latter with
  capital letters, in commented-out code (`www/config/ic_common.tcl:1959-1962` at
  `dcd29dcd`); matching lower case as well is this repository's own widening.
  Addresses of other forms are caught as known identifiers when the report names
  them.
- **MACs:** pairs with `:` or `-`, groups of four with dots, and 12 or 13 hex
  digits without a separator. The last two forms need a letter, because a Unix
  timestamp in milliseconds has 13 decimal digits and a version can look like
  `1000.2000.3000`. A MAC of decimal digits only is not found in these forms.
- **Next to an underscore:** RE2 has no lookaround, so a MAC takes the underscore
  before it along, and a BidCos address takes the one before and after it
  (`id_LEQ0123456` becomes `iddevice#…`), together with a number (`LEQ0123456_3`),
  another address or a MAC that follows. A long hex run and a 14-digit address
  with a letter leave their surroundings as they are.
- **Replaced although it can be harmless:** 12 or more hex digits with a letter,
  such as an image or commit id; a number of 14 digits (a compact timestamp such
  as `20261231195400`) or of 21 and more; a word of three letters and seven digits
  (`pid1234567`). Hiding too much is preferred to hiding too little.
- **Not replaced:** decimal numbers of 15 to 20 digits, because the fraction of a
  floating-point number and a time in microseconds or nanoseconds look the same.
- **Secrets** are removed at the source, in both the full and the public
  variant.

## Vendoring into consumer projects

The committed artifacts in `openccu_data/data/` are the **source of truth**.
Consumers maintain their own runtime copies:

| Consumer              | Vendored copy                                                              |
| --------------------- | -------------------------------------------------------------------------- |
| `aiohomematic`        | `aiohomematic/ccu_data/easymode_extract.json.gz`                           |
| `aiohomematic`        | `aiohomematic/ccu_data/translation_extract.json.gz`                        |
| `aiohomematic`        | `aiohomematic/ccu_data/translation_custom/*.json`                          |
| `aiohomematic-config` | `aiohomematic_config/profiles/*.json.gz` (+ `_receiver_type_aliases.json`) |

After regenerating any artifact, copy the relevant files into the consumer
repository and open a PR there as well.

## Development

The common tasks are wrapped in a `Makefile`:

```bash
make setup       # install dev dependencies + prek hooks
make test        # run the pytest suite
make lint        # ruff check
make format      # ruff format
make typecheck   # mypy
make check       # lint + typecheck + test
```

`make help` lists all targets, including `make extract` /
`make extract-<name>` to regenerate the data artifacts. The same commands
also work without make:

```bash
python -m pip install -e .[test]
pytest tests/
ruff check openccu_data/ tests/
mypy
```

Parts of openccu-data are developed with agentic AI assistance, primarily
[Claude Code](https://www.anthropic.com/claude-code). Submitted issues are
also triaged and analyzed with agentic help. Every change is still reviewed
by a human maintainer and must pass the project's tests before it lands —
AI accelerates the work, it does not replace the review gate.

Contributions may use AI tools as well — see [AI_POLICY.md](./AI_POLICY.md)
for the rules that apply.

## Security

Report a security problem privately, see [SECURITY.md](./SECURITY.md).

## License

- **Code**: [MIT](./LICENSE).
- **Data artifacts** under `openccu_data/data/`: derivative of OpenCCU-Base/OpenCCU
  and under the Homematic Software License 2.0 of eQ-3
  ([text](./licenses/HMSL-2.0.txt), see [NOTICE.md](./NOTICE.md)). The curated
  `translation_custom/` overrides are MIT.

"Homematic" and "HomematicIP" are trademarks of eQ-3 AG. This project is not
affiliated with or endorsed by eQ-3 AG.
