"""FR-022: importing any module has no side effects."""

import importlib
import pkgutil
import subprocess
import sys

import jwstcomp

MODULES = sorted(
    f"jwstcomp.{m.name}" for m in pkgutil.iter_modules(jwstcomp.__path__) if m.name != "__main__"
)

PROBE = r"""
import builtins, io, os, sys
sys.argv = ["probe", "SHOULD-NOT-BE-READ"]
opened = []
real_open = builtins.open
def tracking_open(file, mode="r", *a, **k):
    if any(c in mode for c in "wax+"):
        opened.append(str(file))
    return real_open(file, mode, *a, **k)
builtins.open = tracking_open
before = set(os.listdir("."))
import importlib
for name in sys.argv_modules:
    importlib.import_module(name)
assert set(os.listdir(".")) == before, "files created on import"
assert not opened, f"files opened for writing on import: {opened}"
print("ok")
"""


def test_modules_list_is_complete():
    assert {"jwstcomp.align", "jwstcomp.cli", "jwstcomp.compose", "jwstcomp.config"} <= set(MODULES)


def test_import_has_no_side_effects(tmp_path):
    code = PROBE.replace("sys.argv_modules", repr(MODULES))
    result = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"
    assert result.stderr == ""  # nothing printed or logged


def test_modules_import_cleanly():
    for name in MODULES:
        importlib.import_module(name)
