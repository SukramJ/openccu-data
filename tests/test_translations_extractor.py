"""Tests for the translation extraction module."""

from __future__ import annotations

from openccu_data.translations import extractor as _EXTRACT


def _wrap(body: str) -> str:
    return 'jQuery.extend(true, langJSON, {\n  "de" : {\n' + body + "\n  }\n});\n"


def test_double_slash_inside_a_string_is_not_a_comment() -> None:
    # OpenCCU-Base 3.89.16, translate.lang.extension.js: one such string made
    # the whole file unparsable and dropped every label in it.
    content = _wrap('    "hint" : "nur \\"! \\": \\"//\\" und \\"/*\\" nicht.",\n    "other" : "x"')
    assert _EXTRACT.parse_jquery_extend(content, locale="de") == {
        "hint": 'nur "! ": "//" und "/*" nicht.',
        "other": "x",
    }


def test_line_comments_are_removed_and_urls_kept() -> None:
    content = _wrap('    // "old" : "gone",\n    "url" : "http://a.b/c", // trailing "note"\n    "last" : "y"')
    assert _EXTRACT.parse_jquery_extend(content, locale="de") == {"url": "http://a.b/c", "last": "y"}
