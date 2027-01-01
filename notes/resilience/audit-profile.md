# Resilience profile

Input for the owner's `resilience-audit` method. Describes structure and promises, never open findings.

openccu-data is a data package with small loaders. It has no process, writes nothing at run time and connects to nothing. "State" is what consumers keep that depends on it, "events" are a new release of the data, a damaged installation, and an interrupted regeneration.

## What a user would lose

1. The setup of homematicip_local: it loads the feature and the diagnosis catalogue there, and a document that is refused ends it.
2. Texts, profiles and the order of the configuration page, if an extraction is released incomplete.
3. The assignment of a device class or a repair issue, if a key is renamed.
4. Private data in a public report, if the redaction rules are missing or wrong.

## State

| State                               | Where it is kept            | Written when                 | Can it be recreated               | Version mark                                       | Code                                                                |
| ----------------------------------- | --------------------------- | ---------------------------- | --------------------------------- | -------------------------------------------------- | ------------------------------------------------------------------- |
| Extracted archives and images       | repository and wheel        | by hand, with the extractors | yes, from the pinned OpenCCU-Base | none                                               | `easymodes/`, `translations/`, `profiles/`, `device_images/`        |
| Curated documents                   | repository and wheel        | by hand                      | no, only from git                 | `schema_version`; `device_semantics.json` has none | `feature_catalog.py`, `diagnosis_catalog.py`, `device_semantics.py` |
| Codes and keys that consumers store | repair issues, translations | by the consumer              | -                                 | -                                                  | `diagnosis_catalog.json`, `feature_catalog.json`                    |
| Open diagnoses                      | memory of the consumer      | with each message            | yes, from the next snapshot       | -                                                  | `diagnosis.py`                                                      |

## Supported upgrades

| From                                 | To                                                                    | Way back | Where it is promised                           |
| ------------------------------------ | --------------------------------------------------------------------- | -------- | ---------------------------------------------- |
| older openccu-data, newer consumer   | refused by the lower limit                                            | -        | `pyproject.toml` of the consumers              |
| newer openccu-data, older consumer   | works while `schema_version` stays: entries and fields are only added | -        | decision of the owner, 2027-01-01; `README.md` |
| wire form with fields not known here | read, the fields are ignored                                          | -        | `DiagnosisObject.from_wire`                    |

homematicip_local pins exact versions of all packages. aiohomematic, aiohomematic-config and openccu-loom-client only have a lower limit.

## Dependencies

| Needs                      | If it is gone at start                                                        | If it goes while running                           | Code                              |
| -------------------------- | ----------------------------------------------------------------------------- | -------------------------------------------------- | --------------------------------- |
| its own files in the wheel | the loader raises `ValueError`, or `FileNotFoundError` if the file is missing | loaded once, stays                                 | the loaders                       |
| OpenCCU-Base checkout      | an extractor ends with an error                                               | less data than before: refused, nothing is changed | `extraction.py`, `*/extractor.py` |

## Promises

| Event                                           | What the documentation promises              | Where                                   |
| ----------------------------------------------- | -------------------------------------------- | --------------------------------------- |
| A malformed document                            | `ValueError` when it is loaded               | docstrings of the loaders               |
| A missed change of a diagnosis                  | the next snapshot corrects it                | `DiagnosisSet.replace`                  |
| A source with unexpected images                 | nothing is changed                           | `device_images/extractor.py`            |
| An extraction that is interrupted or finds less | the former files stay                        | `DATA_SOURCES.md`                       |
| A code or key that is renamed or removed        | does not happen while `schema_version` stays | `README.md`, `tests/released_keys.json` |
| A diagnosis with an unknown rating              | read as `error` or `open`                    | `DiagnosisObject.from_wire`             |

## Growth

| What grows with time or use | Limit                               | Code           |
| --------------------------- | ----------------------------------- | -------------- |
| Open diagnoses              | the conditions the producer reports | `diagnosis.py` |
| Loaded documents            | one of each                         | the loaders    |

## Checks that already run

| Check                                                                  | Covers                                                                | Does not cover                        |
| ---------------------------------------------------------------------- | --------------------------------------------------------------------- | ------------------------------------- |
| `tests/test_feature_catalog.py`, `test_diagnosis*.py`                  | the curated documents and their schemas                               | -                                     |
| `tests/test_*extractor*.py`, `test_html_*.py`, `test_device_images.py` | parsers, source layout, tags in texts                                 | -                                     |
| `script/check_wheel.py` in the tests and before a release              | the files of the wheel and its loaders                                | -                                     |
| `tests/test_released_keys.py`                                          | no released key is missing; a damaged document is a `ValueError`      | the meaning of a key                  |
| `tests/test_regeneration.py`                                           | incomplete sources, an interrupted write, control characters in texts | which revision of the source was read |
| Python 3.14 and 3.15 in the workflow                                   | the tests                                                             | consumers with this release           |

## Accepted by decision

| Limit                                                    | Where it is recorded |
| -------------------------------------------------------- | -------------------- |
| The artifacts come from a pinned revision, without a CCU | `DATA_SOURCES.md`    |

## Slices

| #   | Slice (event, process)                                                         | Files                                                       | Catalogue topics | Last audit           |
| --- | ------------------------------------------------------------------------------ | ----------------------------------------------------------- | ---------------- | -------------------- |
| 1   | A new release of the data meets consumers: keys, formats, content of the wheel | `openccu_data/*.py`, `openccu_data/data/`, `pyproject.toml` | A, C, I, J, M    | 2027-01-01, aa5cd2d7 |
| 2   | Regeneration that is interrupted or reads an incomplete source                 | `openccu_data/*/extractor.py`, `script/`, `Makefile`        | C, I             | 2027-01-01, aa5cd2d7 |
