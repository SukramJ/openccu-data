#!/usr/bin/env bash
# Run all extractors on the OpenCCU-Base revision that a release of OpenCCU pins.
# Expects the repositories OpenCCU and OpenCCU-Base next to this one.
set -euo pipefail

rel="${1:?usage: script/extract_release.sh <tag of OpenCCU, e.g. 3.89.16.20261223>}"
cd "$(dirname "$0")/.."

pin="$(git -C ../OpenCCU show "$rel:buildroot-external/package/openccu-base/openccu-base.mk" |
  sed -n 's/^OPENCCU_BASE_VERSION = *//p')"
[ -n "$pin" ] || { echo "ERROR: $rel pins no OpenCCU-Base revision" >&2; exit 1; }
echo "OpenCCU $rel pins OpenCCU-Base $pin"

src="$(mktemp -d)"
trap 'rm -rf "$src"' EXIT
git -C ../OpenCCU-Base archive "$pin" www | tar -x -C "$src"
OPENCCUBASE_PATH="$src" make extract
