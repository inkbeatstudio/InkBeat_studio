import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "app" / "ui" / "i18n_en.js"


def load() -> tuple[str, dict, int, int]:
    s = F.read_text(encoding="utf-8")
    a, b = s.index("{"), s.rindex("}") + 1
    return s, json.loads(s[a:b]), a, b


def add(pairs: dict, replace: bool = False) -> int:
    s, d, a, b = load()
    n = 0
    for k, v in pairs.items():
        if replace or k not in d:
            d[k] = v
            n += 1
    F.write_text(s[:a] + json.dumps(d, ensure_ascii=False, separators=(",", ":")) + s[b:], encoding="utf-8")
    return n


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("python3 tools/i18n_add.py pairs.json [--replace]")
        sys.exit(2)
    print(add(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), "--replace" in sys.argv))
