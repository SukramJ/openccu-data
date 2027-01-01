#!/usr/bin/env python3
"""
Check a built wheel: it holds every data file of the repository, and its loaders read them.

The tests run on the checkout, where a file that the package configuration does not name is
there all the same. Only a user would notice that it is missing.

Usage:
    python script/check_wheel.py dist/openccu_data-*.whl
"""

from __future__ import annotations

from pathlib import Path
import subprocess  # nosec B404 - runs this interpreter with a fixed program
import sys
import tempfile
import zipfile

_ROOT = Path(__file__).resolve().parent.parent
# Not part of the wheel, see README.md
_NOT_PACKAGED = "openccu_data/data/device_images/"
_LOAD = """
import sys
sys.path.insert(0, sys.argv[1])
import openccu_data
assert openccu_data.__file__.startswith(sys.argv[1]), openccu_data.__file__
from openccu_data.device_semantics import doorbell_models
from openccu_data.diagnosis_catalog import diagnosis_catalog, diagnosis_fixtures, redaction_rules
from openccu_data.feature_catalog import feature_catalog
assert doorbell_models() and diagnosis_catalog().codes and diagnosis_fixtures() and redaction_rules().scrubber
assert feature_catalog().features
"""


def missing_files(names: set[str], *, root: Path = _ROOT) -> list[str]:
    """Return the files of the package that are not among the names of a wheel."""
    package = {
        path.relative_to(root).as_posix()
        for path in (root / "openccu_data").rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and not path.name.startswith(".")
    }
    return sorted(name for name in package - names if not name.startswith(_NOT_PACKAGED))


def main() -> int:
    """Check the wheel named on the command line."""
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    with zipfile.ZipFile(sys.argv[1]) as wheel, tempfile.TemporaryDirectory() as target:
        if missing := missing_files(set(wheel.namelist())):
            print("ERROR: not in the wheel:", *missing, sep="\n  ", file=sys.stderr)
            return 1
        wheel.extractall(target)
        # -I keeps the checkout off the path
        result = subprocess.run(  # nosec B603
            [sys.executable, "-I", "-c", _LOAD, str(Path(target).resolve())], check=False, cwd=target
        )
    print("wheel complete" if result.returncode == 0 else "ERROR: the wheel cannot be used")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
