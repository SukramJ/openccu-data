# Security audit profile

What a security audit of this package starts from. It is the input of the
owner's `security-audit` method, which several repositories share and which is
kept outside this one. The page describes structure, assumptions and decisions.
It never names an open finding.
[`SECURITY.md`](../../SECURITY.md) says how to report a security problem
privately, and what is in scope.

openccu-data is a data package: extracts of OpenCCU-Base and curated documents,
with small loaders. A consumer gives it no input at run time but the wire form
of a diagnosis. What can go wrong is delivery, and data a consumer renders or
uses as a rule.

## What is worth protecting

1. **The release on PyPI**, which aiohomematic, aiohomematic-config and
   homematicip_local install into Home Assistant.
2. **The personal access token** that starts the regeneration in go-openccu-data.
3. **The redaction rules**, which decide what a public diagnostic report of a
   consumer still contains.
4. **Texts and images** a consumer shows.

## Attackers

| Attacker                                    | Has                                             | In scope                    |
| ------------------------------------------- | ----------------------------------------------- | --------------------------- |
| Whoever can change what is released         | a commit, a tag or a dependency of the build    | yes, the reference attacker |
| Author of a pull request from a fork        | a workflow run with a read token and no secrets | yes                         |
| Compromised action or build tool            | code execution in the job that uses it          | yes                         |
| Source of an extraction                     | the files of a checkout                         | yes                         |
| Producer of a diagnosis (CCU, openccu-loom) | the wire form that `DiagnosisObject` reads      | yes                         |
| Consumer                                    | read access to the packaged data                | no                          |

## Entry points

| Entry point              | Default     | Protection                                                                                                                          | Code                                          |
| ------------------------ | ----------- | ----------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------- |
| Tag                      | maintainers | commit on `main`, equal to `VERSION`, tests, a section of `changelog.md`                                                            | `.github/workflows/release-on-tag.yml`        |
| Dispatch after a release | on          | the tag checked again, pinned build tools, Trusted Publishing, environment `pypi`; only the publishing job can request a PyPI token | `.github/workflows/python-publish.yml`        |
| Dependency updates       | on          | Python packages only, no major version, required checks                                                                             | `.github/workflows/dependabot-auto-merge.yml` |
| Extraction from a folder | by hand     | a pinned revision, see `DATA_SOURCES.md`; HTML tags removed from texts; images: no symbolic link, PNG signature                     | `openccu_data/*/extractor.py`                 |
| Wire form of a diagnosis | on          | every field's type is checked, unknown ones ignored                                                                                 | `openccu_data/diagnosis.py`                   |
| Packaged documents       | on          | validated when loaded                                                                                                               | `diagnosis_catalog.py`, `feature_catalog.py`  |

## Outbound connections

| To                              | Trust              | Code                 |
| ------------------------------- | ------------------ | -------------------- |
| GitHub, SukramJ/go-openccu-data | the same owner     | `release-on-tag.yml` |
| PyPI                            | Trusted Publishing | `python-publish.yml` |

The loaders and the extractors connect to nothing.

## Expected from libraries

None; the package has no runtime dependency.

## Expected by consumers

- The redaction rules compile in Python (with `re.ASCII`) and in RE2 and give the
  same result. A consumer applies the steps in list order.
- Texts are plain text or Markdown; a consumer encodes them for its target.
- A text uses only the placeholders its code declares.

## Checks that already run

| Check                                                | Covers                                                                                            | Does not cover                                     |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------- | -------------------------------------------------- |
| `tests/`                                             | the documents, their schemas, layout of a checkout, tags in texts, the redaction rules by a table | the workflows                                      |
| mypy, ruff, bandit, codespell, yamllint through prek | the Python code and the form of the YAML files                                                    | what a workflow is allowed to do                   |
| zizmor through prek, offline                         | the workflows and `dependabot.yml`                                                                | the prek hooks themselves, which are pinned by tag |
| CodeQL                                               | the Python code and the workflows                                                                 | an alert does not fail the job                     |
| Secret scanning with push protection                 | committed secrets                                                                                 | generated archives                                 |

Required on `main`: `Run pre-commit hooks` and `Python 3.14`. CodeQL is not
among them.

## Accepted by decision

| Decision                                                                   | Where it is recorded                           |
| -------------------------------------------------------------------------- | ---------------------------------------------- |
| The artifacts come from a pinned OpenCCU-Base revision, without a CCU      | `DATA_SOURCES.md`                              |
| The extractors have no CCU source                                          | `DATA_SOURCES.md`                              |
| A public report hides some harmless text rather than showing an identifier | `README.md`, section on `redaction_rules.json` |
| Images of homebrew devices are this project's own drawings                 | `NOTICE.md`                                    |

## Slices

The topic letters are those of the method's catalogue: E parsers, F injection,
G files, I secrets, K supply chain.

| #   | Slice            | Files                                                                           | Topics  | Last audit                             |
| --- | ---------------- | ------------------------------------------------------------------------------- | ------- | -------------------------------------- |
| 1   | Delivery         | `.github/`, `script/`, `Makefile`, `pyproject.toml`, `requirements_release.txt` | F, I, K | 2026-12-31, `624c54e`                  |
| 2   | Loaders and data | `openccu_data/*.py`, `openccu_data/data/`                                       | E, F, I | 2026-12-31, `624c54e`                  |
| 3   | Extractors       | `openccu_data/*/extractor.py`                                                   | E, G    | 2026-12-31, `624c54e`, parsers in part |
