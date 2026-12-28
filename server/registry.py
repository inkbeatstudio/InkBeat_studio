import argparse
import hashlib
import json
import re
import sqlite3
import ssl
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
SCHEMA = """
CREATE TABLE IF NOT EXISTS song(id INTEGER PRIMARY KEY, uid TEXT UNIQUE NOT NULL, owner TEXT NOT NULL, day INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS song_owner ON song(owner, day);
CREATE TABLE IF NOT EXISTS gram(h INTEGER NOT NULL, song INTEGER NOT NULL, PRIMARY KEY(h, song)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS gram_song ON gram(song);
"""


class Bad(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class Store:
    def __init__(self, path):
        self.lock = threading.Lock()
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

    def forget(self, owner):
        with self.lock:
            self.db.execute("DELETE FROM gram WHERE song IN (SELECT id FROM song WHERE owner = ?)", (owner,))
            n = self.db.execute("DELETE FROM song WHERE owner = ?", (owner,)).rowcount
            self.db.commit()
        return n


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
            return self.reply(200, {"ok": True, "songs": self.server.store.songs()})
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
