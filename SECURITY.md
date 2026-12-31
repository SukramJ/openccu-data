# Security policy

## Supported versions

Only the latest release of `openccu-data` receives fixes. A project that pins a
version or ships a copy of the data takes a fix over with a release of its own.

## Reporting a security problem

Report it privately through GitHub:
<https://github.com/SukramJ/openccu-data/security/advisories/new>.
Do not open a public issue. Include the version (`openccu_data.const.VERSION`),
and the file, key, rule or workflow concerned with the steps that reproduce it.
If a redaction rule missed something, describe its form with invented digits; do
not send the real identifier.

## Scope

The package is data plus the scripts that extract it, so the scope is its
delivery and what the data can do in a consumer:

- the workflows and requirements that build and publish the package, and a
  release that does not match the tag it names;
- a rule in `redaction_rules.json` that leaves an identifier or a secret in a
  public report;
- a text or an image that is harmful where a consumer shows it.

Out of scope: the CCU firmware the extracts come from, and how a consumer
decodes and shows the data. A wrong text or value without a security effect is
an ordinary issue.
