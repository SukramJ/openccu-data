# Feature catalog and feature overview — plan (2026-12)

Status: PLANNED (owner decisions 2026-12-14). Spans openccu-data,
go-openccu-data, openccu-loom, openccu-loom-client, aiohomematic,
homematicip_local, homematicip-local-frontend.

## Goal

A user can see, on every surface they use, **which backend they have,
what it can do, how each feature is delivered (push / poll), and what
another variant would add** — e.g. "CCU3: no backup; OpenCCU: backup;
OpenCCU nightly: pushed sysvar values; via openccu-loom: alarm panel,
persisted sysvar change time".

## Owner decisions (2026-12-14)

| #   | Decision                                                                                                                                                                                               |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| d1  | Single source of truth is a **curated catalog in openccu-data** (precedent: `device_semantics.json`), shipped to Go via go-openccu-data and to Python via the openccu-data package. No hand mirroring. |
| d2  | First-round surfaces: **loom SPA page, HA config panel, generated docs, HA diagnostics** — all four.                                                                                                   |
| d3  | Presentation: **own state + comparison columns** (CCU, OpenCCU, OpenCCU Lite, …, via loom), own column highlighted, unlock hint per missing feature.                                                   |

## Findings this plan rests on

- loom already has per-central feature state with reasons
  (`pkg/hmenum/feature.go`, 33 keys; `internal/central/features.go`;
  CCU table `adapter/south_ccu_hub.go:49-82`, lite table
  `adapter/lite_features.go`; REST `GET /system/ccu`, WS
  `central.features_changed`; ADR 0074). SPA has `lib/features.ts`.
- openccu-loom-client reduces that map to `has_backup` /
  `has_system_update` (`compat/aiohomematic/central/adapter.py:2404-2415`);
  daemon capabilities (`GET /info`) never reach HA.
- aiohomematic: `BackendCapabilities` per interface
  (`client/backends/capabilities.py`), `SystemInformation.ccu_type`
  only CCU / OPENCCU / UNKNOWN; CCU-Jack reports model "CCU"; nothing
  of this beyond `has_backup`/`has_system_update`/`ccu_type` reaches the
  panel (`websocket_api.py:1798`).
- Push vs poll is decided per job/config, never stated: device values
  push (XML-RPC/BIN-RPC callback, occulited); hub data polled
  (loom `internal/central/jobs.go:571-579`); sysvars hybrid only with
  ValueChange.
- **Nightly is not detectable by version** (`<compat>.<YYYYMMDD>` for
  release and nightly alike). Only a probe works (ValueChange →
  MethodNotFound), and both loom and aiohomematic only log the result.
- Existing hand-written matrices: `homematicip_local/docs/homeassistant_integration.md:67-82`
  (+ `.de.md`), `docs/loom.md:5-8,145-178`, `docs/features/backup.md`.

## Catalog model (openccu-data)

`openccu_data/data/feature_catalog.json` (+ `feature_catalog.py`
loader, schema test). Per feature key:

- `key` — loom's existing keys verbatim (`hub.sysvars`,
  `system.backup.create`, …) plus new ones (below).
- `group`, `i18n` key stem (`feature.name.<key>`), en/de names shipped
  in the catalog so all surfaces share wording.
- `delivery` default: `push` | `poll` | `hybrid` | `on_demand`.
- `variants`: per system variant → `supported` | `unsupported` |
  `conditional` with a `requires` list:
  `{kind: system|capability|addon|scope|backend|config, value, note}`.
  Variants: `ccu` (CCU2/3, piVCCU, debmatic), `openccu`,
  `openccu_ha_app`, `openccu_lite`, `ccu_jack`, `homegear`, each as
  `direct` (aiohomematic) and `loom` where applicable.
- Nightly is expressed as a **capability requirement**
  (`capability: valuechange`, note "OpenCCU nightly since
  3.89.14.20261204"), never as a channel; when it ships, a
  `min_version` is added.

New keys beyond loom's 33: `hub.sysvars.push` (ValueChange),
`hub.sysvars.change_time` (persisted change time, #1264/#1271),
`device.values.push`, `device.links`, `device.paramsets`,
`device.schedules` (direct-only panel features), loom daemon
capabilities as `loom.*` (`alarm`, `matter_bridge`, `mqtt`,
`measurements`, `mcp`, `webhook`).

Runtime state (not in the catalog) per surface:
`{key, available, reason, delivery, poll_interval_s?, unlock[]}`,
reasons = loom's four + `not_configured` (opt-in off) +
`probe_failed` (opt-in on, backend lacks it).

## Phases

**P0 — openccu-data catalog.** JSON + loader + schema/consistency
tests (every loom key present, every variant cell set). Release;
go-openccu-data regenerates and exposes `FeatureCatalog()`.

**P1 — openccu-loom.**

- `hmenum` keys checked against the catalog in a test (catalog leads).
- `FeatureState` gains `delivery`, `poll_interval_s`, `unlock`.
- New features: `hub.sysvars.push` from the ValueChange listener's
  probe result (`sysvar_value_change.go:120-135`), `hub.sysvars.change_time`.
- `GET /system/feature-catalog`; openapi + WS payload update.
- SPA page "Features" (next to About/Diagnostics), reusing
  `lib/features.ts`, comparison columns per d3.
- Check/fix `get_backend_info.fn` `(!sProduct == "debmatic")`.
- `ccuFeatures` (`south_ccu_hub.go`): `hub.system_update` and
  `hub.system_update.install` are OpenCCU-only (`/bin/checkFirmwareUpdate.sh`
  ships only in the OpenCCU overlay); `install` also absent on the HA app
  (`IsHaApp`, Supervisor-managed). Today loom marks both available on every
  CCU; the catalog (fixed 2026-12-15) leads.

**P2 — aiohomematic.**

- Depend on the openccu-data release with the catalog.
- `central.feature_overview` derived from `ccu_type`, per-interface
  `BackendCapabilities`, `is_ha_app`, push config, and the **stored**
  ValueChange probe result (today log-only,
  `central/sysvar_value_change.py:218-231`).
- Distinguish CCU-Jack/Homegear as variants (backend + interfaces).
- Same `get_backend_info.fn` fix.

**P3 — openccu-loom-client.** Keep full `SystemCCUEntry.features` and
`Info.capabilities`; expose `feature_overview` on the compat adapter
with the same shape as aiohomematic's.

**P4 — homematicip_local.**

- WS `homematicip_local/integration/get_feature_overview`
  (backend, variant, features, catalog) for both backends.
- Diagnostics: add the overview.
- Docs: generate the backend matrix (en/de) from the catalog, replace
  the hand-written tables in `homeassistant_integration.md`, `loom.md`,
  `features/backup.md`.

**P5 — homematicip-local-frontend.** `panel-api` call + types;
`views/feature-overview.ts` reachable from the Integration tab (shown
for both backends); en/de translations; own column highlighted,
push/poll badge, unlock hint.

Order: P0 → (P1 ∥ P2) → P3 → P4 → P5. Releases only when the owner says.

## Repo rules that apply (openccu-data CLAUDE.md)

- The catalog is **curated, not extracted** (like `device_semantics.json`):
  own work, MIT → `NOTICE.md` must list it outside the HMSL 2.0 boundary.
- Bump `const.py:VERSION` + `changelog.md`; sync the vendored copy into
  aiohomematic (`aiohomematic/ccu_data/`) with a companion PR.
- Fable roles run on Opus (owner rule 2026-11-24).

## Open points

- Catalog i18n: names in the catalog vs. per-surface translation files
  (default: catalog carries en/de, surfaces may override).
- Whether `openccu_ha_app` needs its own column or a note on `openccu`.
