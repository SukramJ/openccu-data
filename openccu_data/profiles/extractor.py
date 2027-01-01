#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
Parse OpenCCU-Base easymode TCL files and generate JSON profile definitions.

Parse TCL easymode profile files from a local OpenCCU-Base checkout and output
structured JSON profile files for use by the ProfileStore.

Usage:
    OPENCCUBASE_PATH=/path/to/OpenCCU-Base openccu-extract-profiles

    # Only specific receiver types
    OPENCCUBASE_PATH=/path/to/OpenCCU-Base RECEIVERS=DIMMER_VIRTUAL_RECEIVER \
        openccu-extract-profiles

Environment Variables:
    OPENCCUBASE_PATH  Path to local OpenCCU-Base checkout (required)
    RECEIVERS         Comma-separated list of receiver channel types to parse (optional, default: all)
    OUTPUT_DIR        Output directory (default: openccu_data/data); the files go to profiles/ below it

Per-receiver profile files are written gzipped (``<RECEIVER>.json.gz``) since
they grow up to several megabytes. ``_receiver_type_aliases.json`` stays
plain because it is tiny and eagerly loaded at module import time.
"""

from __future__ import annotations

import gzip
import html
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

from openccu_data.extraction import compress, read_text, refuse_shrunk, replace_file, unquote_windows

# Regex patterns for TCL parsing
_PROFILES_MAP_RE = re.compile(r'set\s+PROFILES_MAP\((\d+)\)\s+"?\\?\$\{(\w+)\}"?')
_PROFILE_PARAM_RE = re.compile(r"set\s+PROFILE_(\d+)\((\w+)\)\s+(.*)")
_RANGE_RE = re.compile(r"\{([\d.]+)\s+range\s+([\d.]+)\s+-\s+([\d.]+)\}")
_LIST_RE = re.compile(r"^\{([\d.\s]+)\}$")
_LOC_RE = re.compile(r'"(\w+)"\s*:\s*"((?:[^"\\]|\\.)*)"')
_SOURCE_PROFILE_RE = re.compile(r"source\s+\[file join .+?easymodes/(\w+(?:\([^)]*\))?)/(\w+)\.tcl\]")
_LINK_ALIAS_RE = re.compile(
    r'set\s+(?:ACTOR|dev_descr_receiver\(TYPE\))\s+(?:\$ACTOR|"?(\w+)"?)',
)
# Internal TCL keys to skip
_SKIP_KEYS = frozenset(
    {
        "UI_HINT",
        "UI_DESCRIPTION",
        "UI_TEMPLATE",
        "UI_WHITELIST",
        "UI_BLACKLIST",
    }
)

# Directories within easymodes/ that are NOT receiver types
_SKIP_DIRS = frozenset({"etc", "hmip", "js", "MASTER_LANG"})

# TCL helper files within receiver directories that are NOT sender types
_SKIP_TCL_FILES = frozenset(
    {
        "TEMPLATE",
        "getColorElement",
        "getColorTempElement",
        "getOutputBehaviour",
        "getSoundSelector",
        "profiles",
        "profilesTunableWhite",
        "profiles_shutter",
        "signal_type",
    }
)

# Supported locales
_LOCALES = ("de", "en")

# Easymode base path within WebUI
_EASYMODE_BASE = "config/easymodes"

# Default output directory (relative to project root)
# A backslash before a quotation mark, also a typographic one
_ESCAPED_QUOTE_RE = re.compile(r"\\(?=[\"“”„])")
_ALIASES_FILENAME = "_receiver_type_aliases.json"
_DEFAULT_OUTPUT_DIR = str(Path(__file__).resolve().parent.parent / "data")
_PROFILES_DIR = "profiles"

# ---------------------------------------------------------------------------
# TCL / Localization parsing
# ---------------------------------------------------------------------------


def _resolve_tcl_value(raw: str, constants: dict[str, float]) -> float | None:
    """Resolve a single TCL token (number or $variable) to a float."""
    raw = raw.strip()
    if raw.startswith("$"):
        var_name = raw[1:]
        # Skip PROFILE_N(...) references like $PROFILE_1(UI_DESCRIPTION)
        if "(" in var_name:
            return None
        return constants.get(var_name)
    try:
        return float(raw)
    except ValueError:
        return None


_SET_CONST_RE = re.compile(r"^set\s+(\w+)\s+(\d+(?:\.\d+)?)\s*$", re.MULTILINE)


def _collect_tcl_constants(tcl_content: str) -> dict[str, float]:
    """Collect top-level 'set VAR number' constants from TCL content."""
    constants: dict[str, float] = {}
    for match in _SET_CONST_RE.finditer(tcl_content):
        name = match.group(1)
        # Skip PROFILE_* and PROFILES_MAP entries
        if name.startswith("PROFILE"):
            continue
        constants[name] = float(match.group(2))
    return constants


_SUBST_RE = re.compile(r"^\[subst\s+\{(.*)\}\]$")


def _parse_constraint(
    raw_value: str,
    constants: dict[str, float] | None = None,
) -> dict[str, Any] | None:
    """Parse a TCL constraint value into a JSON-serializable dict."""
    raw_value = raw_value.strip()
    if constants is None:
        constants = {}

    # Strip trailing TCL comments: 149 ;# match with profile 4
    if ";#" in raw_value:
        raw_value = raw_value.split(";#")[0].strip()

    # TCL [subst {$VAR1 $VAR2 ...}] — strip wrapper, process inner list
    subst_match = _SUBST_RE.match(raw_value)
    if subst_match:
        raw_value = "{" + subst_match.group(1) + "}"

    # Range constraint: {default range min - max}
    m = _RANGE_RE.match(raw_value)
    if m:
        return {
            "constraint_type": "range",
            "default": float(m.group(1)),
            "min_value": float(m.group(2)),
            "max_value": float(m.group(3)),
        }

    # List constraint: {val1 val2 ...} or {$VAR1 $VAR2 ...}
    if raw_value.startswith("{") and raw_value.endswith("}"):
        inner = raw_value[1:-1].strip()
        if "range" not in inner:
            tokens = inner.split()
            values: list[float] = []
            for token in tokens:
                resolved = _resolve_tcl_value(token, constants)
                if resolved is not None:
                    values.append(resolved)
            if len(values) > 1:
                return {"constraint_type": "list", "values": values}
            if len(values) == 1:
                return {"constraint_type": "fixed", "value": values[0]}
            return None

    # Single value: numeric or $variable reference
    resolved = _resolve_tcl_value(raw_value, constants)
    if resolved is not None:
        return {"constraint_type": "fixed", "value": resolved}

    return None


# HTML element names: the elements of the HTML standard, the obsolete ones and the
# two embedded roots svg and math. A word in angle brackets that is not on the
# list is text ("Gerätename<Trennzeichen>Kanalnummer") unless it has an attribute.
# The other extractors carry the same rule; tests/test_html_tags.py compares them.
_HTML_ELEMENT_NAMES = (
    "a|abbr|acronym|address|applet|area|article|aside|audio|b|base|basefont|bdi|bdo|bgsound|big|blink|blockquote|"
    "body|br|button|canvas|caption|center|cite|code|col|colgroup|command|content|data|datalist|dd|del|details|dfn|"
    "dialog|dir|div|dl|dt|em|embed|fieldset|figcaption|figure|font|footer|form|frame|frameset|h1|h2|h3|h4|h5|h6|"
    "head|header|hgroup|hr|html|i|iframe|image|img|input|ins|isindex|kbd|keygen|label|legend|li|link|listing|main|"
    "map|mark|marquee|math|menu|menuitem|meta|meter|multicol|nav|nextid|nobr|noembed|noframes|noscript|object|ol|"
    "optgroup|option|output|p|param|picture|plaintext|portal|pre|progress|q|rb|rbc|rp|rt|rtc|ruby|s|samp|script|"
    "search|section|select|selectedcontent|slot|small|source|spacer|span|strike|strong|style|sub|summary|sup|svg|"
    "table|tbody|td|template|textarea|tfoot|th|thead|time|title|tr|track|tt|u|ul|var|video|wbr|xmp"
)

# A tag in one of four forms: a comment or declaration, a tag of a known element
# (a ">" inside a quoted attribute value does not end it), an unknown element with
# an attribute, and a known element that the end of the text cuts off. The last one
# needs an attribute or a closing tag: "A<B dann" is a comparison.
_HTML_TAG_RE = re.compile(
    r"<!--.*?(?:-->|$)|<[!?][a-z][^>]*(?:>|$)"
    rf"|</?(?:{_HTML_ELEMENT_NAMES})(?:[\s/](?:\"[^\"]*\"|'[^']*'|[^\"'<>])*>|[\s/][^<>]*>|>)"
    r"|<[a-z][^\s<>/]*[\s/][^<>=]*=[^<>]*>"
    rf"|<(?:{_HTML_ELEMENT_NAMES})[\s/]+[a-z][\w:-]*\s*=[^<>]*$|</(?:{_HTML_ELEMENT_NAMES})(?:\s[^<>]*)?$",
    re.IGNORECASE | re.DOTALL,
)


def _strip_tags(text: str) -> str:
    """Remove HTML tags from text whose character references are decoded."""
    while (stripped := _HTML_TAG_RE.sub("", text)) != text:
        # Removing a tag can join the parts around it to a new one.
        text = stripped
    return text


def _strip_html(text: str) -> str:
    """Decode character references and strip HTML tags.

    The OpenCCU-Base localisation files are WebUI fragments: a profile named
    "Bewässerungsaktor" is stored as "Bew&auml;sserungsaktor". Consumers
    render these as plain text, so a surviving reference is shown to the
    operator verbatim.

    html.unescape covers every named and numeric reference, including the
    ones a hand-maintained table would miss on the next OpenCCU-Base release. It
    also matches what the translation extractor already does, so the three
    artefacts agree on what a display string looks like.
    """
    text = _ESCAPED_QUOTE_RE.sub("", text)
    # Decoding comes first, so a tag written with references does not survive.
    text = _strip_tags(html.unescape(text))
    # "&nbsp;" decodes to U+00A0, which the previous hand-maintained table
    # mapped to a plain space. Keep that: consumers treat these as plain
    # text and a non-breaking space there only surprises string comparison.
    return text.replace("\u00a0", " ").strip()


def _parse_loc_content(content: str) -> dict[str, str]:
    """Parse localization text content and return key-value pairs."""
    result: dict[str, str] = {}
    for match in _LOC_RE.finditer(content):
        # Every value is cleaned, not just the ones that open with a tag:
        # "Bew&auml;sserungsaktor" carries neither a tag nor a backslash,
        # which is exactly how the references survived into the artefacts.
        result[match.group(1)] = _strip_html(unquote_windows(match.group(2)))
    return result


def _parse_tcl_profiles(
    *,
    tcl_content: str,
    loc_en: dict[str, str],
    loc_de: dict[str, str],
) -> list[dict[str, Any]]:
    """Parse TCL content into profile definitions."""
    # Extract profile map (id -> localization key)
    profile_map: dict[int, str] = {}
    for match in _PROFILES_MAP_RE.finditer(tcl_content):
        profile_id = int(match.group(1))
        loc_key = match.group(2)
        profile_map[profile_id] = loc_key

    # Collect TCL constants (set NOP 0, set RAMP_ON 1, etc.)
    constants = _collect_tcl_constants(tcl_content)

    # Extract profile parameters
    profile_params: dict[int, dict[str, dict[str, Any]]] = {}
    for match in _PROFILE_PARAM_RE.finditer(tcl_content):
        profile_id = int(match.group(1))
        param_name = match.group(2)
        raw_value = match.group(3)

        if param_name in _SKIP_KEYS:
            continue

        constraint = _parse_constraint(raw_value, constants)
        if constraint is not None:
            if profile_id not in profile_params:
                profile_params[profile_id] = {}
            profile_params[profile_id][param_name] = constraint

    # Build profile definitions
    profiles: list[dict[str, Any]] = []

    # Always add Expert profile (id=0) first
    profiles.append(
        {
            "id": 0,
            "name": {"en": "Expert", "de": "Experte"},
            "description": {"en": "", "de": ""},
        }
    )

    for profile_id in sorted(profile_map.keys()):
        if profile_id == 0:
            continue

        loc_key = profile_map[profile_id]
        name_en = loc_en.get(loc_key, f"Profile {profile_id}")
        name_de = loc_de.get(loc_key, name_en)

        desc_key = f"description_{profile_id}"
        desc_en = loc_en.get(desc_key, "")
        desc_de = loc_de.get(desc_key, desc_en)

        profile: dict[str, Any] = {
            "id": profile_id,
            "name": {"en": name_en, "de": name_de},
            "description": {"en": desc_en, "de": desc_de},
        }
        if profile_id in profile_params:
            profile["params"] = profile_params[profile_id]

        profiles.append(profile)

    return profiles


# ---------------------------------------------------------------------------
# Auto-discovery
# ---------------------------------------------------------------------------


def _resolve_www_root(base_path: Path) -> Path:
    """
    Return the WebUI document root inside a source checkout.

    Two layouts are in use: OpenCCU-Base keeps the document root at ``www/``,
    while an OCCU tree — including the patched one the OpenCCU firmware build
    produces — keeps it at ``WebUI/www/``. Pick whichever actually carries the
    ``config/`` directory the extractors read; fall back to ``www/`` so the
    caller reports a missing path against the modern layout.
    """
    for candidate in (base_path / "www", base_path / "WebUI" / "www"):
        if (candidate / "config").is_dir():
            return candidate
    return base_path / "www"


def _discover_receiver_types_local(openccubase_path: Path) -> list[str]:
    """Discover all receiver type directories from a local OpenCCU-Base checkout."""
    base = _resolve_www_root(openccubase_path) / _EASYMODE_BASE
    if not base.exists():
        print(f"  WARNING: Easymodes directory not found: {base}", file=sys.stderr)
        return []

    receiver_types: list[str] = []
    for entry in sorted(base.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name in _SKIP_DIRS:
            continue
        if any(entry.glob("*.tcl")):
            receiver_types.append(entry.name)

    return receiver_types


# ---------------------------------------------------------------------------
# Local OpenCCU-Base source loading
# ---------------------------------------------------------------------------


def _read_file(path: Path) -> str:
    """Read a source file."""
    return read_text(path)


def _load_localization_local(
    *,
    easymode_base: Path,
    receiver_type: str,
    sender_type: str,
    locale: str,
) -> dict[str, str]:
    """Load and merge localization strings from local OpenCCU-Base files."""
    strings: dict[str, str] = {}

    # 1. Generic strings
    generic_file = easymode_base / "etc" / "localization" / locale / "GENERIC.txt"
    if generic_file.exists():
        strings.update(_parse_loc_content(_read_file(generic_file)))

    # 2. Receiver-specific generic strings
    receiver_generic = easymode_base / receiver_type / "localization" / locale / "GENERIC.txt"
    if receiver_generic.exists():
        strings.update(_parse_loc_content(_read_file(receiver_generic)))

    # 3. Sender-specific strings
    sender_file = easymode_base / receiver_type / "localization" / locale / f"{sender_type}.txt"
    if sender_file.exists():
        strings.update(_parse_loc_content(_read_file(sender_file)))

    return strings


def _resolve_sourced_content_local(
    tcl_content: str,
    easymode_base: Path,
) -> str:
    """Prepend content from `source`d profile TCL files to the sender content."""
    sourced_parts: list[str] = []
    for match in _SOURCE_PROFILE_RE.finditer(tcl_content):
        sourced_receiver = match.group(1)
        sourced_name = match.group(2)
        # Only follow profile includes, not helper files
        if not sourced_name.startswith("profile"):
            continue
        sourced_path = easymode_base / sourced_receiver / f"{sourced_name}.tcl"
        if sourced_path.exists():
            sourced_parts.append(_read_file(sourced_path))
    if sourced_parts:
        return "\n".join(sourced_parts) + "\n" + tcl_content
    return tcl_content


def _parse_receiver_local(
    *,
    openccubase_path: Path,
    receiver_type: str,
) -> dict[str, Any]:
    """Parse all sender profiles for a receiver type from local OpenCCU-Base."""
    result: dict[str, Any] = {}
    base = _resolve_www_root(openccubase_path) / _EASYMODE_BASE
    receiver_dir = base / receiver_type

    if not receiver_dir.exists():
        print(f"  WARNING: Directory not found: {receiver_dir}", file=sys.stderr)
        return result

    for tcl_file in sorted(receiver_dir.glob("*.tcl")):
        sender_type = tcl_file.stem
        # Skip helper TCL files (e.g. getColorElement, profiles, signal_type)
        if sender_type in _SKIP_TCL_FILES:
            continue
        tcl_content = _read_file(tcl_file)
        # Inline content from sourced profile TCL files
        tcl_content = _resolve_sourced_content_local(tcl_content, base)

        loc_en = _load_localization_local(
            easymode_base=base,
            receiver_type=receiver_type,
            sender_type=sender_type,
            locale="en",
        )
        loc_de = _load_localization_local(
            easymode_base=base,
            receiver_type=receiver_type,
            sender_type=sender_type,
            locale="de",
        )

        profiles = _parse_tcl_profiles(
            tcl_content=tcl_content,
            loc_en=loc_en,
            loc_de=loc_de,
        )

        if profiles:
            result[sender_type] = {"profiles": profiles}
            print(f"  {sender_type}: {len(profiles)} profiles")

    return result


# ---------------------------------------------------------------------------
# Receiver type alias extraction
# ---------------------------------------------------------------------------

_LINK_FILE_RE = re.compile(r"linkHmIP_(\w+)\.tcl$")


_IF_RE = re.compile(r"^\s*if\s+\{")
_CLOSE_BRACE_RE = re.compile(r"^\s*\}")


def _extract_alias_from_link_tcl(tcl_content: str, original_type: str) -> str | None:
    """
    Extract unconditional receiver type aliases from a linkHmIP_*.tcl file.

    Only extracts aliases that are set unconditionally (not inside if blocks).
    Example (unconditional — extracted):
        if {$ACTOR == "OPTICAL_SIGNAL_RECEIVER"} {
            set ACTOR DIMMER_VIRTUAL_RECEIVER
        }
    This pattern checks the ACTOR equals the original type and remaps it,
    so it is effectively unconditional for that receiver type.

    Example (conditional — skipped):
        if {[string equal $chnMode "shutter"] == 1} {
            set dev_descr_receiver(TYPE) "SHUTTER_VIRTUAL_RECEIVER"
        }
    This depends on runtime state and cannot be statically resolved.

    Returns the alias type if different from original_type, else None.
    """
    lines = tcl_content.splitlines()
    if_depth = 0

    for line in lines:
        stripped = line.strip()

        # Skip comments
        if stripped.startswith("#"):
            continue

        # Track if/brace nesting (simplified)
        if _IF_RE.match(stripped):
            # Check if this is the simple self-check pattern:
            # if {$ACTOR == "ORIGINAL_TYPE"} { set ACTOR NEW_TYPE }
            if f'$ACTOR == "{original_type}"' in stripped:
                # This is an unconditional remap for this specific type
                pass  # Don't increment depth — treat as unconditional
            else:
                if_depth += 1
        if stripped.startswith("}") and if_depth > 0:
            if_depth -= 1
            continue

        # Only match unconditional set statements (depth 0)
        if if_depth > 0:
            continue

        # Match: set ACTOR SOME_TYPE  or  set dev_descr_receiver(TYPE) SOME_TYPE
        if "set ACTOR" in stripped or "set dev_descr_receiver(TYPE)" in stripped:
            # Skip the initial assignment: set ACTOR $dev_descr_receiver(TYPE)
            if "$dev_descr_receiver(TYPE)" in stripped and "set ACTOR" in stripped:
                continue
            m = _LINK_ALIAS_RE.match(stripped)
            if m and m.group(1) and m.group(1) != original_type:
                return m.group(1)

    return None


def _extract_aliases_local(openccubase_path: Path) -> dict[str, str]:
    """Extract receiver type aliases from local OpenCCU-Base linkHmIP_*.tcl files."""
    aliases: dict[str, str] = {}
    base = _resolve_www_root(openccubase_path) / _EASYMODE_BASE

    for tcl_file in sorted(base.glob("linkHmIP_*.tcl")):
        m = _LINK_FILE_RE.search(tcl_file.name)
        if not m:
            continue
        original_type = m.group(1)
        tcl_content = _read_file(tcl_file)
        alias = _extract_alias_from_link_tcl(tcl_content, original_type)
        if alias:
            aliases[original_type] = alias

    return aliases


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def _load_dotenv(env_file: Path) -> None:
    """Load environment variables from a .env file (stdlib-only)."""
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


def inventory(results: dict[str, dict[str, Any]], aliases: dict[str, str]) -> dict[str, list[str]]:
    """Return the entries of each receiver type. A German text counts if it is not the English one it falls back to."""
    entries = {"aliases": [f"{alias} = {target}" for alias, target in aliases.items()]}
    for receiver_type, senders in results.items():
        profiles = [
            (f"{sender_type} {profile['id']}", profile)
            for sender_type, sender in senders.items()
            for profile in sender["profiles"]
        ]
        entries[f"{receiver_type}: sender types"] = list(senders)
        entries[f"{receiver_type}: profiles"] = [key for key, _ in profiles]
        entries[f"{receiver_type}: names"] = [
            f"{key} {locale}"
            for key, profile in profiles
            for locale, name in profile["name"].items()
            if not name.startswith("Profile ") and (locale == "en" or name != profile["name"].get("en"))
        ]
        entries[f"{receiver_type}: descriptions"] = [
            f"{key} {locale}"
            for key, profile in profiles
            for locale, description in profile.get("description", {}).items()
            if description and (locale == "en" or description != profile["description"].get("en"))
        ]
        entries[f"{receiver_type}: parameters"] = [
            f"{key} {parameter}" for key, profile in profiles for parameter in profile.get("params", ())
        ]
    return entries


def main() -> int:
    """Parse easymode profiles from OpenCCU-Base source."""
    project_root = Path(__file__).resolve().parent.parent.parent
    _load_dotenv(project_root / ".env")

    openccubase_path_str = os.environ.get("OPENCCUBASE_PATH")
    receivers_str = os.environ.get("RECEIVERS")
    output_dir_str = os.environ.get("OUTPUT_DIR", _DEFAULT_OUTPUT_DIR)

    if os.environ.get("CCU_URL"):
        print(
            "NOTICE: CCU_URL is no longer supported and is ignored; the only source is OPENCCUBASE_PATH.",
            file=sys.stderr,
        )
    if not openccubase_path_str:
        print("ERROR: Set OPENCCUBASE_PATH (local OpenCCU-Base checkout).", file=sys.stderr)
        return 1

    # Resolve the checkout path (relative paths resolve against the repo root)
    openccubase_path = Path(openccubase_path_str)
    if not openccubase_path.is_absolute():
        openccubase_path = project_root / openccubase_path
    openccubase_path = openccubase_path.resolve()

    # Resolve output directory (absolute paths used as-is, relative to repo root)
    output_dir = Path(output_dir_str)
    if not output_dir.is_absolute():
        output_dir = project_root / output_dir
    output_dir /= _PROFILES_DIR

    print(f"Using local OpenCCU-Base checkout: {openccubase_path}")

    # Determine receiver types to parse
    if receivers_str:
        receivers = [r.strip() for r in receivers_str.split(",") if r.strip()]
        print(f"\nParsing {len(receivers)} specified receiver type(s)...")
    else:
        receivers = _discover_receiver_types_local(openccubase_path)
        print(f"\nAuto-discovered {len(receivers)} receiver type(s) from local OpenCCU-Base.")

    if not receivers:
        print("ERROR: No receiver types found.", file=sys.stderr)
        return 1

    results: dict[str, dict[str, Any]] = {}
    for receiver_type in receivers:
        print(f"\nParsing {receiver_type}...")

        if data := _parse_receiver_local(openccubase_path=openccubase_path, receiver_type=receiver_type):
            results[receiver_type] = data
        elif receivers_str:
            print(f"ERROR: No profiles found for {receiver_type}", file=sys.stderr)
            return 1
        else:
            print(f"  No profiles found for {receiver_type}")

    # Extract receiver type aliases from linkHmIP_*.tcl files
    print("\nExtracting receiver type aliases...")
    aliases = _extract_aliases_local(openccubase_path=openccubase_path)
    for orig, target in sorted(aliases.items()):
        print(f"  {orig} -> {target}")

    # All receivers are parsed and checked before the first file is replaced
    former_dir = output_dir if any(output_dir.glob("*.json.gz")) else Path(_DEFAULT_OUTPUT_DIR) / _PROFILES_DIR
    former_files = {path.name.removesuffix(".json.gz"): path for path in former_dir.glob("*.json.gz")}
    former = {
        receiver_type: json.loads(gzip.decompress(path.read_bytes()))
        for receiver_type, path in former_files.items()
        if not receivers_str or receiver_type in results
    }
    former_aliases_file = former_dir / _ALIASES_FILENAME
    former_aliases = (
        json.loads(former_aliases_file.read_text(encoding="utf-8")) if former_aliases_file.is_file() else {}
    )
    if refuse_shrunk(former=inventory(former, former_aliases), new=inventory(results, aliases)):
        return 1

    for receiver_type, data in results.items():
        payload = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        replace_file(output_dir / f"{receiver_type}.json.gz", compress(payload))
    replace_file(
        output_dir / _ALIASES_FILENAME, (json.dumps(aliases, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )
    if not receivers_str:
        for path in output_dir.glob("*.json.gz"):
            if path.name.removesuffix(".json.gz") not in results:
                print(f"  Removed {path.name}, its receiver type is gone")
                path.unlink()

    print(f"\nDone. {len(results)} profile file(s) written to {output_dir}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
