import argparse
import hashlib
import json
import re
import sqlite3
import ssl
import statistics
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAX_BODY = 512 * 1024
MAX_SETS = 40
MAX_GRAMS = 1500
MAX_VALUE = 1 << 40
PER_MINUTE = 60
PER_DAY = 400
TOP = 5_000_000
UID = re.compile(r"^[0-9a-f]{32}$")
GENRE = re.compile(r"^[a-z0-9_]{2,24}$")
KNOW_DAY = 80
KNOW_OWNER = 600
KNOW_TOTAL = 300_000
KNOW_READ = 3000
OWNERS = 3
SONGS = 8
MODEL_AGE = 900.0
FEATS = {"verse": (0, 32), "chorus": (0, 32), "range": (0, 60), "off": (0, 1), "long": (0, 1), "rest": (0, 1), "center": (24, 108)}
TABLES = {"half": (0, 255, 0, 255), "ioi": (1, 64, 1, 64), "step": (-7, 7, -7, 7)}
SCHEMA = """
CREATE TABLE IF NOT EXISTS song(id INTEGER PRIMARY KEY, uid TEXT UNIQUE NOT NULL, owner TEXT NOT NULL, day INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS song_owner ON song(owner, day);
CREATE TABLE IF NOT EXISTS gram(h INTEGER NOT NULL, song INTEGER NOT NULL, PRIMARY KEY(h, song)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS gram_song ON gram(song);
CREATE TABLE IF NOT EXISTS know(uid TEXT PRIMARY KEY, owner TEXT NOT NULL, day INTEGER NOT NULL, genre TEXT NOT NULL, data TEXT NOT NULL) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS know_owner ON know(owner, day);
CREATE INDEX IF NOT EXISTS know_genre ON know(genre);
"""


class Bad(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class Store:
    def __init__(self, path):
        self.lock = threading.Lock()
        self.model_lock = threading.Lock()
        self.cache = None
        self.db = sqlite3.connect(str(path), check_same_thread=False, timeout=20)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)
        self.db.commit()

    def songs(self):
        with self.lock:
            return self.db.execute("SELECT count(*) FROM song").fetchone()[0]

    def _near(self, grams, owner):
        if not grams:
            return 0
        best = {}
        for i in range(0, len(grams), 400):
            part = grams[i:i + 400]
            rows = self.db.execute(f"SELECT g.song, count(*) FROM gram g JOIN song s ON s.id = g.song WHERE g.h IN ({','.join('?' * len(part))}) AND s.owner <> ? GROUP BY g.song", (*part, owner))
            for song, n in rows:
                best[song] = best.get(song, 0) + n
        return max(best.values(), default=0)

    def check(self, owner, sets):
        with self.lock:
            return [self._near(g, owner) for g in sets]

    def add(self, owner, items):
        day = int(time.time() // 86400)
        out = {}
        with self.lock:
            used = self.db.execute("SELECT count(*) FROM song WHERE owner = ? AND day = ?", (owner, day)).fetchone()[0]
            total = self.db.execute("SELECT count(*) FROM song").fetchone()[0]
            try:
                for uid, grams in items:
                    near = self._near(grams, owner)
                    if not self.db.execute("SELECT 1 FROM song WHERE uid = ?", (uid,)).fetchone():
                        if used >= PER_DAY or total >= TOP:
                            break
                        cur = self.db.execute("INSERT INTO song(uid, owner, day) VALUES(?, ?, ?)", (uid, owner, day))
                        self.db.executemany("INSERT OR IGNORE INTO gram(h, song) VALUES(?, ?)", [(g, cur.lastrowid) for g in grams])
                        used += 1
                        total += 1
                    out[uid] = near
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
        return out

    def learn(self, owner, items):
        day = int(time.time() // 86400)
        saved = []
        with self.lock:
            today = self.db.execute("SELECT count(*) FROM know WHERE owner = ? AND day = ?", (owner, day)).fetchone()[0]
            mine = self.db.execute("SELECT count(*) FROM know WHERE owner = ?", (owner,)).fetchone()[0]
            every = self.db.execute("SELECT count(*) FROM know").fetchone()[0]
            for uid, genre, data in items:
                if today >= KNOW_DAY or mine >= KNOW_OWNER or every >= KNOW_TOTAL:
                    break
                n = self.db.execute("INSERT OR IGNORE INTO know(uid, owner, day, genre, data) VALUES(?, ?, ?, ?, ?)", (uid, owner, day, genre, json.dumps(data, separators=(",", ":")))).rowcount
                today, mine, every = today + n, mine + n, every + n
                saved.append(uid)
            self.db.commit()
        return saved

    def model(self):
        with self.model_lock:
            if self.cache is None or time.monotonic() - self.cache[0] > MODEL_AGE:
                self.cache = (time.monotonic(), self._model())
            return self.cache[1]

    def _model(self):
        with self.lock:
            genres = [g for (g,) in self.db.execute("SELECT genre FROM know GROUP BY genre HAVING count(DISTINCT owner) >= ? AND count(*) >= ?", (OWNERS, SONGS))]
        out = {}
        for g in genres:
            with self.lock:
                rows = self.db.execute("SELECT owner, data FROM know WHERE genre = ? ORDER BY day DESC LIMIT ?", (g, KNOW_READ)).fetchall()
            people = {}
            for owner, data in rows:
                people.setdefault(owner, []).append(json.loads(data))
            if len(people) >= OWNERS:
                out[g] = combine(people)
        return out

    def unlearn(self, owner):
        with self.lock:
            n = self.db.execute("DELETE FROM know WHERE owner = ?", (owner,)).rowcount
            self.db.commit()
        self.cache = None
        return n

    def forget(self, owner):
        with self.lock:
            self.db.execute("DELETE FROM know WHERE owner = ?", (owner,))
            self.db.execute("DELETE FROM gram WHERE song IN (SELECT id FROM song WHERE owner = ?)", (owner,))
            n = self.db.execute("DELETE FROM song WHERE owner = ?", (owner,)).rowcount
            self.db.commit()
        self.cache = None
        return n


def combine(people):
    out = {"songs": sum(len(v) for v in people.values()), "people": len(people)}
    for part in TABLES:
        acc, who = {}, {}
        for owner, songs in people.items():
            for s in songs:
                total = sum(sum(r.values()) for r in s[part].values()) or 1
                for a, row in s[part].items():
                    for b, v in row.items():
                        k = (a, b)
                        acc[k] = acc.get(k, 0.0) + v / total / len(songs) / len(people)
                        who.setdefault(k, set()).add(owner)
        table = {}
        for (a, b), v in sorted(acc.items(), key=lambda kv: -kv[1])[:900]:
            if len(who[(a, b)]) >= 2:
                table.setdefault(a, {})[b] = round(v * 1000, 4)
        table.setdefault("s", {"0": 1.0} if part != "ioi" else {"4": 1.0})
        out[part] = table
    mid = lambda get: [statistics.median(x) for x in [[v for s in songs for v in [get(s)] if v is not None] for songs in people.values()] if x]
    feat = {}
    for k in FEATS:
        x = mid(lambda s: s["feat"].get(k))
        if len(x) >= OWNERS:
            feat[k] = round(statistics.median(x), 3)
    out["feat"] = feat
    out["bpm"] = round(statistics.median(mid(lambda s: s["bpm"])))
    return out


class Limits:
    def __init__(self):
        self.lock = threading.Lock()
        self.minute = 0
        self.seen = {}

    def ok(self, who):
        now = int(time.time() // 60)
        with self.lock:
            if now != self.minute:
                self.minute, self.seen = now, {}
            self.seen[who] = self.seen.get(who, 0) + 1
            return self.seen[who] <= PER_MINUTE


def _owner(data):
    v = data.get("id")
    if not isinstance(v, str) or not UID.match(v):
        raise Bad(400, "id")
    return hashlib.sha256(v.encode()).hexdigest()[:32]


def _grams(v):
    if not isinstance(v, list) or len(v) > MAX_GRAMS or not all(type(x) is int and 0 <= x < MAX_VALUE for x in v):
        raise Bad(400, "grams")
    return sorted(set(v))


def _num(v, lo, hi):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise Bad(400, "number")
    return v


def _key(v, lo, hi):
    if v == "s":
        return v
    if not re.match(r"^-?[0-9]{1,3}$", v) or not lo <= int(v) <= hi:
        raise Bad(400, "key")
    return str(int(v))


def _know(x):
    if not isinstance(x, dict) or not isinstance(x.get("uid"), str) or not UID.match(x["uid"]) or not isinstance(x.get("genre"), str) or not GENRE.match(x["genre"]):
        raise Bad(400, "item")
    out = {"bpm": _num(x.get("bpm"), 30, 300), "minor": int(_num(x.get("minor"), 0, 1))}
    feat = x.get("feat")
    if not isinstance(feat, dict):
        raise Bad(400, "feat")
    out["feat"] = {k: _num(feat[k], *lim) for k, lim in FEATS.items() if feat.get(k) is not None}
    for part, (a0, a1, b0, b1) in TABLES.items():
        t = x.get(part)
        if not isinstance(t, dict) or not t or len(t) > 260:
            raise Bad(400, part)
        rows, cells = {}, 0
        for a, row in t.items():
            if not isinstance(row, dict) or len(row) > 260:
                raise Bad(400, part)
            cells += len(row)
            if cells > 1500:
                raise Bad(400, part)
            rows[_key(a, a0, a1)] = {_key(b, b0, b1): int(_num(v, 0, 20000)) for b, v in row.items()}
        out[part] = rows
    return x["uid"], x["genre"], out


def answer(store, path, data):
    if not isinstance(data, dict):
        raise Bad(400, "body")
    owner = _owner(data)
    if path == "/v1/check":
        sets = data.get("sets")
        if not isinstance(sets, list) or len(sets) > MAX_SETS:
            raise Bad(400, "sets")
        return {"matches": store.check(owner, [_grams(x) for x in sets]), "songs": store.songs()}
    if path == "/v1/add":
        items = data.get("items")
        if not isinstance(items, list) or len(items) > MAX_SETS:
            raise Bad(400, "items")
        rows = []
        for x in items:
            if not isinstance(x, dict) or not isinstance(x.get("uid"), str) or not UID.match(x["uid"]):
                raise Bad(400, "uid")
            rows.append((x["uid"], _grams(x.get("grams"))))
        return {"saved": store.add(owner, rows), "songs": store.songs()}
    if path == "/v1/know/add":
        items = data.get("items")
        if not isinstance(items, list) or len(items) > MAX_SETS:
            raise Bad(400, "items")
        return {"saved": store.learn(owner, [_know(x) for x in items])}
    if path == "/v1/know/forget":
        return {"removed": store.unlearn(owner)}
    if path == "/v1/know/model":
        return {"genres": store.model()}
    if path == "/v1/forget":
        return {"removed": store.forget(owner)}
    raise Bad(404, "path")


class Handler(BaseHTTPRequestHandler):
    server_version = "InkBeatRegistry"
    sys_version = ""
    timeout = 15

    def log_message(self, *a):
        pass

    def setup(self):
        self.request.settimeout(self.timeout)
        if isinstance(self.request, ssl.SSLSocket):
            self.request.do_handshake()
        super().setup()

    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/health":
            return self.reply(200, {"ok": True, "songs": self.server.store.songs(), "know": True})
        self.reply(404, {"error": "path"})

    def do_POST(self):
        self.close_connection = True
        try:
            if not self.server.limits.ok(self.client_address[0]):
                raise Bad(429, "rate")
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= MAX_BODY:
                raise Bad(413, "size")
            self.reply(200, answer(self.server.store, self.path, json.loads(self.rfile.read(n))))
        except Bad as e:
            self.reply(e.code, {"error": str(e)})
        except ValueError:
            self.reply(400, {"error": "body"})
        except OSError:
            pass
        except Exception:
            self.reply(500, {"error": "server"})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, store, cert=None, key=None):
        super().__init__(addr, Handler)
        self.store = store
        self.limits = Limits()
        self.slots = threading.BoundedSemaphore(48)
        if cert:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            ctx.load_cert_chain(cert, key)
            self.socket = ctx.wrap_socket(self.socket, server_side=True, do_handshake_on_connect=False)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            return self.shutdown_request(request)
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        pass


def backup(db, folder, keep=7):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / time.strftime("registry-%Y%m%d.db")
    src, dst = sqlite3.connect(str(db)), sqlite3.connect(str(dest))
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    for old in sorted(folder.glob("registry-*.db"))[:-keep]:
        old.unlink()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--cert")
    ap.add_argument("--key")
    ap.add_argument("--backup")
    a = ap.parse_args()
    if a.backup:
        return backup(a.db, a.backup)
    Server((a.host, a.port), Store(a.db), a.cert, a.key).serve_forever()


if __name__ == "__main__":
    main()
