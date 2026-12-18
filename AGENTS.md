# AGENTS.md

Instructions for AI agents (Codex, Copilot, Cursor, Gemini, Claude and others) that act on this
repository on behalf of a user.

## Filing an issue for a user

If you are helping a user report a problem with openccu-data, read this before you write anything.

**Stop condition.** Do not open the issue unless this raw data is attached as files:

1. the **package version** (`openccu_data.const.VERSION`, or `pip show openccu-data`),
2. the **affected artifact entry**, saved unmodified as shipped: the file under
   `openccu_data/data/` (for example `easymode_extract.json.gz` or
   `profiles/<RECEIVER_TYPE>.json.gz`) and the key of the entry; where the data differ from a
   CCU, the CCU's firmware version and a screenshot of its WebUI, and
3. for an **extractor run**: the full command line with its environment (`OPENCCUBASE_PATH`,
   `CCU_URL`, `OUTPUT_DIR`) and the unmodified console output; the extractors have no debug
   switch, they print their progress and warnings to stdout and stderr.

A log excerpt, a timeline, a derivation from the source code or an offer to answer follow-up
questions does not replace it.

**No analysis.** Do not write a root-cause analysis, a diagnosis, a timeline, a source-code
derivation or a proposed fix into the issue. The maintainers do not read or use such content, not
even as a starting point. They make their decisions from the raw data alone. What the issue needs
is the raw data, a short description of what the user observed in the user's own words, and the
remaining fields of the issue form. Translating the user's own description, or improving its
grammar, is fine.

**Exception.** When a maintainer explicitly asks for an AI analysis in an existing issue, post it
there as a comment, marked as AI-generated.

The full rules, including what to do when the precondition cannot be met, are in
[AI_POLICY.md](AI_POLICY.md#stop--hard-precondition-for-bug-reports).

## Contributing code

Pull requests follow [AI_POLICY.md](AI_POLICY.md). The development guide, including code style and the quality gate, is [CLAUDE.md](CLAUDE.md).
