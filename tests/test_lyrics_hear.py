import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_hear_")
os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ.setdefault("TORCH_HOME", tempfile.mkdtemp(prefix="inkbeat_models_"))

import numpy as np
import pytest

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}


def _voice(spans, total=40.0, sr=16000):
    y = np.zeros(int(total * sr), np.float32)
    for a, b in spans:
        t = np.arange(int((b - a) * sr)) / sr
        y[int(a * sr): int(a * sr) + len(t)] += 0.3 * np.sin(2 * np.pi * 220 * t)
    return y


def test_vad_cut_and_merge():
    from app.engine import lyricsync as L

    segs = L.vad_segments(_voice([(1, 4), (4.5, 7), (12, 50)], total=60))
    assert segs[0][0] < 1 and 6.9 < segs[0][1] < 7.5
    assert all(b - a <= 30.5 for a, b in segs)
    assert sum(1 for a, b in segs if a >= 11.5) >= 2
    assert L.vad_segments(np.zeros(16000 * 5, np.float32)) == []


def test_lines_and_structure():
    from app.engine import lyricsync as L

    W = lambda a, b, w, f=False, p=0.9: [a, b, w, p, f]
    words = [W(0, .3, "сонце", True), W(.35, .6, "над"), W(.65, 1, "містом,"), W(1.6, 1.9, "ми"), W(1.95, 2.3, "йдемо"), W(2.35, 2.8, "до"), W(2.85, 3.3, "моря."),
             W(10, 10.3, "літо", True), W(10.4, 10.8, "літо"), W(10.9, 11.4, "моє", p=0.3), W(12, 12.3, "ти"), W(12.4, 12.9, "зі"), W(13, 13.4, "мною"),
             W(30, 30.3, "літо", True), W(30.4, 30.8, "літо"), W(30.9, 31.4, "моє"), W(32, 32.3, "ти"), W(32.4, 32.9, "зі"), W(33, 33.4, "мною")]
    lines = L.build_lines(words)
    assert [l["text"] for l in lines] == ["Сонце над містом", "Ми йдемо до моря", "Літо літо моє", "Ти зі мною", "Літо літо моє", "Ти зі мною"]
    assert lines[2]["probs"][2] == 0.3 and len(lines[0]["ws"]) == 3
    st = L.structure(lines, [(0, 8, "verse"), (9, 20, "chorus"), (28, 40, "Chorus")])
    assert [b["title"] for b in st["blocks"]] == ["Куплет 1", "Приспів", "Приспів"]
    assert st["text"].startswith("Куплет 1\nСонце над містом")
    st2 = L.structure(lines, [])
    assert [b["title"] for b in st2["blocks"]] == ["Куплет 1", "Приспів", "Приспів"]
    assert L._section_title("Intro") == "Інтро" and L._section_title("outro 2") == "Аутро"
    assert len(L._squash([[i, i + 0.1, "ла", 1, False] for i in range(9)])) == 4


def test_noise_segments_dropped():
    from app.engine import lyricsync as L

    assert L._bad(NS(text=" Дякую за перегляд!", compression_ratio=1.2, no_speech_prob=0.1, avg_logprob=-0.2))
    assert L._bad(NS(text=" ♪ ♪ ", compression_ratio=1.2, no_speech_prob=0.1, avg_logprob=-0.2))
    assert L._bad(NS(text=" ла ла ла ла ла ла", compression_ratio=3.1, no_speech_prob=0.1, avg_logprob=-0.2))
    assert not L._bad(NS(text=" Сонце над містом", compression_ratio=1.1, no_speech_prob=0.1, avg_logprob=-0.3))


class FakeModel:
    def __init__(self):
        self.langs = []

    def detect_language(self, audio):
        return "uk", 0.9, [("uk", 0.9), ("ru", 0.05)]

    def transcribe(self, audio, language=None, **kw):
        self.langs.append(language)
        dur = len(audio) / 16000
        ws = [NS(start=0.2, end=0.6, word=" Сонце", probability=0.95), NS(start=0.7, end=1.2, word=" світить", probability=0.4)]
        good = NS(text=" Сонце світить", words=ws, compression_ratio=1.1, no_speech_prob=0.05, avg_logprob=-0.2, end=dur)
        bad = NS(text=" Дякую за перегляд", words=[NS(start=1.5, end=2.0, word=" Дякую", probability=0.9)], compression_ratio=1.0, no_speech_prob=0.1, avg_logprob=-0.2, end=dur)
        return iter([good, bad]), NS(language=language)


def test_transcribe_pipeline_with_stub(monkeypatch):
    from app.engine import lyricsync as L

    fm = FakeModel()
    monkeypatch.setattr(L, "_model", lambda: fm)
    seen = []
    res = L.transcribe(_voice([(1, 4), (12, 15)]), 16000, None, seen.append)
    assert res["lang"] == "uk" and fm.langs and set(fm.langs) == {"uk"}
    texts = [l["text"] for l in res["lines"]]
    assert texts == ["Сонце світить", "Сонце світить"] and "Дякую" not in " ".join(texts)
    assert 0.9 < res["lines"][0]["t0"] < 1.1 and res["lines"][1]["t0"] > 11
    assert seen[-1] > 0.95
    with pytest.raises(ValueError):
        L.transcribe(np.zeros(16000 * 3, np.float32), 16000)


def test_pro_module_preferred(monkeypatch):
    from app.engine import extra_models as X
    from app.engine import lyricsync as L

    assert "lyrics_pro" in X.CATALOG and X.ORDER.index("lyrics_pro") < X.ORDER.index("vocal")
    monkeypatch.setattr(X, "path", lambda k: Path("/x") if k in ("lyrics", "lyrics_pro") else None)
    assert L._best() == "lyrics_pro"
    monkeypatch.setattr(X, "path", lambda k: Path("/x") if k == "lyrics" else None)
    assert L._best() == "lyrics"


def test_hear_api_guard():
    from app.server import app

    c = app.test_client()
    c.get("/", headers=HOST)
    r = c.post("/api/project/nope/lyrics_hear", json={}, headers=OWN)
    assert r.status_code in (400, 404)


@pytest.mark.skipif(not shutil.which("node"), reason="node")
def test_timed_lyrics_feed_subtitles_and_exports():
    script = r"""
const fs=require('fs'),vm=require('vm');const R=process.argv[1];
const ctx={console,S:{B:{project:{title:'Пісня'}},mix:{lyrics:"Куплет 1\nСонце над містом\nМи йдемо\n\nПриспів\nЛіто моє",lyrtime:{lines:[{b0:1,b1:3,t0:0.5,t1:1.5,text:'Сонце над містом',wb:[[1,1.5],[1.6,2],[2.1,3]],ws:[[0.5,0.7],[0.8,1],[1.05,1.5]],words:['Сонце','над','містом']},{b0:4,b1:5,t0:2,t1:2.5,text:'Ми йдемо',wb:[[4,4.5],[4.6,5]],ws:[[2,2.2],[2.3,2.5]],words:['Ми','йдемо']},{b0:8,b1:9,t0:4,t1:4.5,text:'Літо моє',wb:[[8,8.5],[8.6,9]],ws:[[4,4.2],[4.3,4.5]],words:['Літо','моє']}]}}},
 MENUS:{"Інструменти":()=>[]},needProject:f=>f,vsPhrases:()=>[{start:0,end:1,text:'base'}],lyIsHeader:(l)=>/^(куплет|приспів)(\s*\d+)?$/i.test(l.trim())};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(R+'/hear.js','utf8')+';this.hrExport=hrExport;this.vsP=vsPhrases;',ctx);
const a=ctx.vsP();ctx.S.mix.lyrics="Інший текст зовсім";const b=ctx.vsP();
const L=ctx.S.mix.lyrtime.lines;
console.log(JSON.stringify({a,b,srt:ctx.hrExport(L,'srt'),lrc:ctx.hrExport(L,'lrc'),vtt:ctx.hrExport(L,'vtt')}));
"""
    r = subprocess.run(["node", "-e", script, str(ROOT / "app" / "ui")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, r.stderr[-600:]
    o = json.loads(r.stdout.strip().splitlines()[-1])
    assert [x["text"] for x in o["a"]] == ["Сонце над містом", "Ми йдемо", "Літо моє"] and o["a"][0]["wb"][2] == [2.1, 3]
    assert o["b"][0]["text"] == "base"
    assert o["srt"].startswith("1\n00:00:00,500 --> 00:00:01,700\nСонце над містом")
    assert "[00:00.50]<00:00.50>Сонце <00:00.80>над" in o["lrc"]
    assert o["vtt"].startswith("WEBVTT") and "<00:00:00.800>над" in o["vtt"]


def test_hear_ui_wired():
    ui = ROOT / "app" / "ui"
    html = (ui / "index.html").read_text(encoding="utf-8")
    assert html.index("/ui/hear.js") > html.index("/ui/video.js") and html.index("/ui/hear.js") > html.index("/ui/create.js")
    for f, needle in (("studio.js", "lyr-hear"), ("lyrics.js", "ly-hear"), ("vedit_ui.js", "veHearNew"), ("karaoke.js", "ka-hear"), ("video.js", "openHear")):
        assert needle in (ui / f).read_text(encoding="utf-8"), f
    src = (ui / "hear.js").read_text(encoding="utf-8")
    assert "//" not in src.replace("://", "") and "/*" not in src
