import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CODE = "import sys\nfor f in sys.argv[1:]:\n    compile(open(f, encoding='utf-8').read(), f, 'exec')\n"


def test_sources_compile_on_the_shipped_python():
    py = shutil.which("python3.11")
    if not py:
        pytest.skip("python3.11 is not installed")
    files = [str(f) for d in ("app", "tools", "tests") for f in (ROOT / d).rglob("*.py")] + [str(ROOT / "run.py")]
    r = subprocess.run([py, "-c", CODE, *files], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-600:]
