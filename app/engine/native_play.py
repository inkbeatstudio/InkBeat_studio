from __future__ import annotations

import atexit
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import native_render as NR


START_TIMEOUT = 30.0
STAGES = {"plan": "reading the plan", "samples": "loading samples", "render": "first blocks", "buffer": "filling the buffer", "device": "starting the audio device"}


def binary() -> Path | None:
    env = os.environ.get("INKBEAT_NATIVE_PLAY_BIN")
    names = ["inkbeat-play.exe", "inkbeat-play"] if sys.platform == "win32" else ["inkbeat-play"]
    cands = [Path(env)] if env else []
    r = NR.binary()
    if r:
        cands += [r.parent / n for n in names]
    cands += [NR.APP / "bin" / n for n in names]
    for c in cands:
        if c.is_file() and os.access(c, os.X_OK):
            return c
    return None


class Player:
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.args: list[str] = []
        self.lock = threading.Lock()
        self.cv = threading.Condition()
        self.events: list[dict] = []
        self.dropped = 0
        self.state: dict = {"playing": False}
        self.device: dict = {}
        self.plan_dir = Path(tempfile.mkdtemp(prefix="inkbeat_play_"))
        self.seq = 0
        self.stage = ""

    def _push(self, ev: dict) -> None:
        self.events.append(ev)
        extra = len(self.events) - 50
        if extra > 0:
            del self.events[:extra]
            self.dropped += extra

    def _mark(self) -> int:
        with self.cv:
            return self.dropped + len(self.events)

    def _reader(self, proc: subprocess.Popen):
        for line in proc.stdout:
            if proc is not self.proc:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            with self.cv:
                kind = ev.get("ev")
                if kind in ("pos", "ended"):
                    self.state.update(ev, playing=kind == "pos", ended=kind == "ended")
                elif kind == "stopped":
                    self.state.update(ev, playing=False)
                elif kind == "playing":
                    self.state = dict(ev, playing=True, ended=False, beat=ev.get("from", 0), underruns=0)
                elif kind == "device":
                    self.device = ev
                elif kind == "stage":
                    self.stage = str(ev.get("stage") or "")
                if kind not in ("pos", "stage"):
                    self._push(ev)
                self.cv.notify_all()
        with self.cv:
            if proc is not self.proc:
                return
            self.state = dict(self.state, playing=False)
            self._push({"ev": "exit"})
            self.cv.notify_all()

    def _ensure(self, sr: int, capture: Path | None = None) -> None:
        b = binary()
        if not b:
            raise RuntimeError("native player is not installed")
        args = [str(b), "--sr", str(int(sr))]
        if capture is not None:
            args += ["--capture", str(capture)]
        elif os.environ.get("INKBEAT_NATIVE_PLAY_BACKEND"):
            args += ["--backend", os.environ["INKBEAT_NATIVE_PLAY_BACKEND"]]
        if self.proc and self.proc.poll() is None and self.args == args:
            return
        self.close()
        flags = 0x08000000 if sys.platform == "win32" else 0
        self.events = []
        self.dropped = 0
        self.device = {}
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1, creationflags=flags)
        self.args = args
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()
        if capture is None:
            ev = self._wait({"device", "error", "exit"}, 10.0)
            if not ev or ev.get("ev") != "device":
                err = (ev or {}).get("error") or "audio device unavailable"
                self.close()
                raise RuntimeError(err)

    def _send(self, cmd: dict) -> None:
        if not self.proc or self.proc.poll() is not None:
            raise RuntimeError("native player is not running")
        self.proc.stdin.write(json.dumps(cmd) + "\n")
        self.proc.stdin.flush()

    def _wait(self, kinds: set[str], timeout: float, after: int = 0) -> dict | None:
        end = time.monotonic() + timeout
        with self.cv:
            while True:
                for ev in self.events[max(0, after - self.dropped):]:
                    if ev.get("ev") in kinds:
                        return ev
                left = end - time.monotonic()
                if left <= 0:
                    return None
                self.cv.wait(left)

    def play(self, plan: dict, project_dir: Path, from_beat: float, sr: int, library: Path, capture: Path | None = None) -> dict:
        with self.lock:
            self._ensure(sr, capture)
            self.seq += 1
            pf = self.plan_dir / f"plan{self.seq % 2}.json"
            pf.write_text(json.dumps(NR.prepare(dict(plan, full_audio=True), project_dir)), encoding="utf-8")
            mark = self._mark()
            self.stage = ""
            self._send({"cmd": "load", "plan": str(pf), "library": str(library)})
            self._send({"cmd": "play", "from": float(from_beat)})
            ev = self._wait({"playing", "error", "exit"}, START_TIMEOUT, mark)
            if not ev:
                self.close()
                raise RuntimeError(f"native player did not start: {STAGES.get(self.stage, self.stage or '—')}, {START_TIMEOUT:.0f} s")
            if ev.get("ev") != "playing":
                self.close()
                raise RuntimeError(ev.get("error") or "native player stopped")
            return ev

    def stop(self) -> dict:
        with self.lock:
            if self.proc and self.proc.poll() is None:
                mark = self._mark()
                self._send({"cmd": "stop"})
                self._wait({"stopped", "exit"}, 3.0, mark)
            return self.status()

    def mix(self, tracks: list[dict], master: float | None) -> None:
        with self.lock:
            for t in tracks:
                cmd = {"cmd": "mix", "track": str(t.get("id") or "")}
                for k in ("vol", "pan"):
                    if isinstance(t.get(k), (int, float)):
                        cmd[k] = float(t[k])
                for k in ("mute", "solo"):
                    if isinstance(t.get(k), bool):
                        cmd[k] = t[k]
                self._send(cmd)
            if master is not None:
                self._send({"cmd": "master", "vol": float(master)})

    def status(self) -> dict:
        with self.cv:
            return {k: v for k, v in self.state.items() if k != "ev"}

    def wait_events(self, kinds: set[str], timeout: float) -> dict | None:
        return self._wait(kinds, timeout)

    def close(self) -> None:
        p = self.proc
        self.proc = None
        self.args = []
        if not p:
            return
        try:
            if p.poll() is None:
                p.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                p.stdin.flush()
                p.wait(timeout=3)
        except Exception:
            pass
        if p.poll() is None:
            p.kill()
            p.wait()


PLAYER = Player()
atexit.register(PLAYER.close)


def status() -> dict:
    return {"available": bool(binary()), "device": PLAYER.device}
