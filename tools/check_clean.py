import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = ("app/ui/vendor/", "native/third_party/", "THIRD_PARTY_NOTICES", "app/ui/i18n_en.js", "docs/")
HOME = re.compile(r"/home/[A-Za-z]+")
NAME_HASHES = {'3ea125d0bff386e6', '487b91042c7cf27a', '5d72436256ada538', 'c70eca6b0f88f44d', '7d3194f79e645c42', '053ea4804ef1bb33', 'c857d09db23e6822', '60965168ce762e94', '57de4cf40144bdf7'}
SIGN = re.compile(r"згенеровано (за допомогою|штучним)|generated (by|with) ", re.I)
WORD = re.compile(r"[A-Za-z]+")

PY_COMMENT = re.compile(r"^\s*#(?!!)")
JS_COMMENT = re.compile(r"^\s*(//|/\*|\*\s|\*/)")
CPP_COMMENT = JS_COMMENT


def added_lines(base: str) -> dict[str, list[tuple[int, str]]]:
    diff = subprocess.run(["git", "diff", "-U0", base, "--"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout
    diff += subprocess.run(["git", "diff", "-U0", "--cached", base, "--"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout
    out: dict[str, list[tuple[int, str]]] = {}
    cur, line = None, 0
    for raw in diff.splitlines():
        if raw.startswith("+++ "):
            cur = raw[6:] if raw.startswith("+++ b/") else None
            continue
        m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", raw)
        if m:
            line = int(m.group(1))
            continue
        if cur and raw.startswith("+") and not raw.startswith("+++"):
            out.setdefault(cur, []).append((line, raw[1:]))
            line += 1
    for f in subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True).stdout.split():
        p = ROOT / f
        if p.is_file() and p.suffix in (".py", ".js", ".cpp", ".hpp", ".h", ".css", ".html", ".md", ".json", ".txt"):
            out[f] = [(i + 1, l) for i, l in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines())]
    return out


def check(base: str = "HEAD") -> list[str]:
    bad = []
    for f, lines in added_lines(base).items():
        if any(f.startswith(s) or s in f for s in SKIP) or (f.endswith(".md") and "/" not in f):
            continue
        ext = Path(f).suffix
        for n, text in lines:
            text = HOME.sub("", text)
            if SIGN.search(text) or any(hashlib.sha256(w.lower().encode()).hexdigest()[:16] in NAME_HASHES for w in WORD.findall(text)):
                bad.append(f"{f}:{n}: заборонена назва: {text.strip()[:120]}")
            if ext == ".py" and PY_COMMENT.match(text):
                bad.append(f"{f}:{n}: коментар: {text.strip()[:120]}")
            if ext in (".js", ".css") and JS_COMMENT.match(text):
                bad.append(f"{f}:{n}: коментар: {text.strip()[:120]}")
            if ext in (".cpp", ".hpp", ".h") and CPP_COMMENT.match(text):
                bad.append(f"{f}:{n}: коментар: {text.strip()[:120]}")
    return bad


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else "HEAD"
    bad = check(base)
    for b in bad:
        print(b)
    print(f"{len(bad)} проблем" if bad else "Чисто: коментарів і заборонених назв немає")
    sys.exit(1 if bad else 0)
