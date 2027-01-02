import io
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.engine import living as LV, sidework as SW
from app.engine.arranger import profiles as PR

UI = Path(__file__).resolve().parents[1] / "app" / "ui"


def test_every_genre_has_a_description():
    assert set(PR.PROFILES) <= set(LV.STYLE)
    for g in PR.PROFILES:
        t = LV.prompt(g, "dark", "live strings")
        assert "dark moody" in t and "live strings" in t and "vocals," not in t and t.isascii()


def test_request_keeps_the_song():
    a = LV.request({"level": "soft", "genre": "hiphop", "bpm": 90, "seed": 4}, {"key": {"tonic": 9, "mode": "minor"}, "meter": {"numerator": 4}})
    assert a["task"] == "cover" and a["instrumental"] and a["key"] == "A minor" and a["bpm"] == 90 and a["strength"] == 1.0
    for g in PR.PROFILES:
        a, b, c = (LV.force(g, x) for x in ("soft", "live", "free"))
        assert 0.25 <= a < b < c < 0.72
    assert LV.request({"level": "x"}, {})["denoise"] == LV.BASE and all(g in PR.PROFILES for gs in LV.FORCE.values() for g in gs)
    assert LV.force("rock", "live") < LV.force("kpop", "live") < LV.force("trap", "live")


def _song(path, seed, shift=0):
    sr, y = 22050, np.zeros(22050 * 12)
    rng = np.random.default_rng(seed)
    for k in range(24):
        f = 220 * 2 ** (int(rng.integers(0, 12)) / 12)
        a = int(k * 0.5 * sr) + shift
        t = np.arange(int(0.45 * sr)) / sr
        y[a:a + len(t)] += (np.sin(2 * np.pi * f * t) * np.exp(-5 * t))[: max(0, len(y) - a)]
    sf.write(path, y * 0.5, sr)
    return path


def test_a_lost_song_is_made_again_more_carefully(tmp_path):
    src = _song(tmp_path / "s.wav", 1)
    assert not LV.lost(LV.likeness(src, src), "live")
    calls = []

    def make(a, folder, progress):
        calls.append(a["denoise"])
        return _song(folder / f"{len(calls)}.wav", 9 if len(calls) == 1 else 1, 5000 if len(calls) == 1 else 0)

    rows = LV.create({"denoise": 0.55, "level": "live"}, tmp_path, src, make)
    out, like = rows[0]["path"], rows[0]["like"]
    assert calls == [0.55, 0.43] and out.name == "2.wav" and like["harmony"] > 0.95 and not (tmp_path / "1.wav").exists()
    calls.clear()
    rows = LV.create({"denoise": 0.5, "level": "live"}, tmp_path, src, lambda a, f, p: calls.append(1) or _song(f / "ok.wav", 1))
    assert len(calls) == 1 and rows[0]["path"].exists()


def test_finish_matches_loudness_and_length(tmp_path):
    rng = np.random.default_rng(1)
    src, made = tmp_path / "a.wav", tmp_path / "b.wav"
    sf.write(src, rng.normal(0, 0.12, (44100 * 5, 2)).clip(-1, 1), 44100)
    sf.write(made, rng.normal(0, 0.05, (48000 * 6, 2)), 48000)
    r = LV.finish(made, src)
    y, sr = sf.read(made)
    from app.engine import polish as PO
    from app.engine.album import lufs

    assert sr == 48000 and abs(len(y) / sr - 5) < 0.01 and np.abs(y).max() <= 0.98 and abs(lufs(y.T, sr) - PO.LOUD) < 1.0 and r["seconds"] == 5.0


def test_long_sound_is_encoded_in_pieces_without_seams():
    torch = pytest.importorskip("torch")
    sizes = []

    def encode(x):
        sizes.append(x.shape[-1])
        return x[..., : x.shape[-1] // SW.HOP * SW.HOP].reshape(1, 2, -1, SW.HOP).mean(-1)

    for n in (SW.HOP * 20, SW.HOP * 501 + 700, SW.HOP * 1000):
        x = torch.randn(1, 2, n)
        whole = encode(x)
        sizes.clear()
        parts = SW.chunked(encode)(x)
        assert parts.shape == whole.shape and torch.allclose(parts, whole) and max(sizes) <= SW.HOP * 110


def test_denoise_reaches_the_module(monkeypatch, tmp_path):
    from app.engine import compose as CM

    src = tmp_path / "s.wav"
    sf.write(src, np.zeros((44100 * 12, 2)), 44100)
    seen = {}
    monkeypatch.setattr(CM, "need", lambda k: None)
    monkeypatch.setattr(CM, "models_dir", lambda k: tmp_path)
    monkeypatch.setattr(CM, "_song_run", lambda payload, out, *a: seen.update(payload) or out)
    CM.song(dict(LV.request({"level": "live"}, {}), src=str(src), title="x"), tmp_path)
    assert seen["denoise"] == 0.5 and seen["task"] == "cover" and seen["duration"] == 12 and seen["lyrics"] == "[Instrumental]"


def test_server_creates_and_adds_the_sound(monkeypatch, tmp_path):
    import time

    from app import server as SV
    from app.engine import compose as CM, extra_models as XM, extras as X, project as P

    monkeypatch.setattr(P, "workspace", lambda: tmp_path / "w")
    (tmp_path / "w").mkdir()
    pid = X.create_empty("Пісня", 120, 4, 0, "minor", 8)
    c = SV.app.test_client()
    head = {"X-InkBeat": "1"}
    b = io.BytesIO()
    sf.write(b, np.random.default_rng(0).normal(0, 0.1, (44100 * 6, 2)), 44100, format="WAV")
    b.seek(0)
    up = c.post("/api/song/upload", data={"file": (b, "s.wav")}, headers=head).get_json()
    assert up["seconds"] == 6.0
    monkeypatch.setattr(XM, "path", lambda k: None)
    assert c.post(f"/api/project/{pid}/living", json={"src_id": up["id"]}, headers=head).status_code == 400
    monkeypatch.setattr(XM, "path", lambda k: tmp_path)

    def fake(args, folder, progress=None):
        assert args["task"] == "cover" and args["denoise"] == LV.force(None, "soft")
        out = folder / "жива.wav"
        sf.write(out, np.random.default_rng(0).normal(0, 0.05, (48000 * 6, 2)), 48000)
        return out

    monkeypatch.setattr(CM, "song", fake)
    j = c.post(f"/api/project/{pid}/living", json={"src_id": up["id"], "level": "soft"}, headers=head).get_json()["job"]
    for _ in range(100):
        r = c.get(f"/api/process/{j}", headers=head).get_json()
        if r["status"] != "running":
            break
        time.sleep(0.05)
    assert r["status"] == "done", r
    assert c.get(r["result"]["url"], headers=head).status_code == 200
    t = c.post(f"/api/project/{pid}/living/track", json={"name": "жива.wav"}, headers=head).get_json()
    assert any(x["id"] == t["track"] and x["name"] == "Живе звучання" for x in P.load_project(pid)["tracks"])
    s = c.post("/api/song/reveal", json={"name": "жива.wav", "open": False}, headers=head).get_json()
    assert Path(s["path"]).exists()
    assert c.post("/api/song/reveal", json={"name": "../x.wav"}, headers=head).status_code == 404


def test_button_is_in_the_interface():
    assert "/ui/living.js" in (UI / "index.html").read_text(encoding="utf-8")
    assert 'data-pc="living"' in (UI / "songflow.js").read_text(encoding="utf-8")


def test_the_melody_can_be_played_live():
    for g in PR.PROFILES:
        a = LV.request({"genre": g, "melody": "guide"}, {})
        b = LV.request({"genre": g}, {})
        assert b["melody"] == "mine" and (b["denoise"] < a["denoise"] or g in LV.CALM) and a["denoise"] <= LV.CEILING and a["prompt"].startswith(LV.soloist(g)) and not b["prompt"].startswith(LV.soloist(g))
        assert a["prompt"].isascii()
    assert "saxophone" in LV.request({"genre": "trap", "melody": "new", "player": "sax"}, {})["prompt"]
    assert all(g in PR.PROFILES for gs in LV.LEAD.values() for g in gs)
    r = {"harmony": 0.6, "rhythm": 0.4}
    assert LV.lost(r, "live") and not LV.lost(r, "live", "guide")


def test_every_player_is_offered():
    js = (UI / "living.js").read_text(encoding="utf-8")
    for k in list(LV.PLAYERS) + list(LV.MELODY):
        assert f'["{k}", "' in js


FORM = [{"kind": k, "start_tick": a * 1920, "end_tick": b * 1920} for k, a, b in (("intro", 0, 4), ("verse", 4, 12), ("chorus", 12, 20), ("verse", 20, 28), ("chorus", 28, 36))]


def _tone(hz, sec, sr, gain):
    t = np.arange(int(sec * sr)) / sr
    return np.stack([gain * np.sin(2 * np.pi * hz * t)] * 2, 1).astype("float32")


def test_song_has_an_arc():
    from app.engine import arc as AC
    from app.engine.album import lufs

    sr = 22050
    rows = AC.spans(FORM, 960, 0.5)
    y = np.concatenate([_tone(440, b - a, sr, {"intro": 0.01, "verse": 0.25, "chorus": 0.2}[k]) for k, a, b in rows])
    z = AC.level(y, sr, rows)
    now = [float(lufs(z[int(a * sr):int(b * sr)].T, sr)) for _, a, b in rows]
    assert now[2] - now[1] > 1.2 and now[4] - now[3] > 0.8 and abs(now[2] - now[4]) < 0.3
    assert now[2] - now[0] < 14 and now[0] - float(lufs(y[:int(rows[0][2] * sr)].T, sr)) > 10
    assert AC.spans([{"kind": "verse"}], 960, 0.5) == [] and AC.level(y, sr, rows[:1]) is y


def test_refrain_repeats_only_when_the_harmony_is_the_same():
    sr = 22050
    rows = [(s["kind"], s["start_tick"] / 1920, s["end_tick"] / 1920) for s in FORM]
    src = np.concatenate([_tone({"chorus": 330}.get(k, 440), b - a, sr, 0.2) for k, a, b in rows])
    other = src.copy()
    other[28 * sr:] = _tone(466.16, 8, sr, 0.2)
    assert LV.refrain(src, sr, src, sr, rows) == [(28.0, 12.0, 8.0)] and LV.refrain(src, sr, other, sr, rows) == []
    made = np.random.default_rng(1).normal(0, 0.1, src.shape).astype("float32")
    out = LV.repeat(made, sr, [(28.0, 12.0, 8.0)])
    assert np.allclose(out[13 * sr:19 * sr], made[29 * sr:35 * sr]) and np.allclose(out[:11 * sr], made[:11 * sr]) and np.allclose(out[21 * sr:], made[21 * sr:])


def test_request_knows_the_form():
    a = LV.request({"genre": "rock", "bpm": 120}, {"ppq": 960, "sections": FORM})
    assert a["arc"][2] == ("chorus", 12.0, 20.0) and "arc" not in LV.request({"genre": "rock"}, {})


def _wav(path, hz, gain=0.2, sec=16, sr=22050):
    import soundfile as sf

    sf.write(str(path), _tone(hz, sec, sr, gain), sr)
    return str(path)


def _power(y, sr, hz):
    z = np.abs(np.fft.rfft(y[:, 0] * np.hanning(len(y))))
    k = int(round(hz * len(y) / sr))
    return float(z[k - 3:k + 4].max())


def _play(tmp_path, genre, extra=None):
    import soundfile as sf

    beds = {"whole": _wav(tmp_path / "w.wav", 300), "music": _wav(tmp_path / "m.wav", 400), "rhythm": _wav(tmp_path / "r.wav", 100), "notes": _wav(tmp_path / "n.wav", 200)}
    a = dict(LV.request(dict({"genre": genre, "melody": "guide", "bpm": 120, "seed": 1}, **(extra or {})), (extra or {}).get("meta") or {}), beds=beds)
    heard = []

    def make(args, folder, say):
        heard.append(args)
        x, sr = sf.read(args["src"], always_2d=True)
        f = folder / f"made{len(heard)}.wav"
        sf.write(str(f), _tone(800, len(x) / sr, sr, 0.05), sr)
        return f

    rows = LV.create(a, tmp_path / "g", Path(beds["whole"]), make)
    y, sr = sf.read(str(rows[0]["path"]), always_2d=True)
    return y, sr, heard


def test_drums_and_bass_stay_in_bass_music(tmp_path):
    y, sr, heard = _play(tmp_path, "dnb", {"rhythm": "mine"})
    assert _power(y, sr, 100) > 0 and 0.5 < _power(y, sr, 100) / _power(y, sr, 800) < 2 and _power(y, sr, 200) < 0.05 * _power(y, sr, 100)
    assert "no drums" in heard[0]["prompt"] and "breakbeat" not in heard[0]["prompt"]


def test_one_melody_at_a_time(tmp_path):
    y, sr, heard = _play(tmp_path, "rock")
    assert _power(y, sr, 200) < 0.05 * _power(y, sr, 800) and "distorted electric guitar" in heard[0]["prompt"]
    y, sr, heard = _play(tmp_path, "ua_pop")
    assert _power(y, sr, 200) < 0.05 * _power(y, sr, 800) and _power(y, sr, 100) < 0.05 * _power(y, sr, 800)


def test_turns_use_their_own_way(tmp_path):
    rows = [{"kind": k, "start_tick": a * 1920, "end_tick": b * 1920} for k, a, b in (("verse", 0, 8), ("chorus", 8, 16))]
    y, sr, heard = _play(tmp_path, "rock", {"meta": {"fusion": ["house"], "fusion_way": "turns", "ppq": 960, "sections": rows}})
    a, b = y[sr:7 * sr], y[9 * sr:15 * sr]
    assert len(heard) in (2, 4) and all(_power(x, sr, 800) > 10 * _power(x, sr, 200) for x in (a, b))


def test_what_the_window_must_record():
    assert LV.needs(["dnb"], "mine") == ["music", "rhythm"] and LV.needs(["rock", "house"]) == ["whole"] and LV.needs(["ua_pop"]) == ["whole"]
    assert LV.needs(["dnb"], "live") == ["whole"] and LV.needs(["ua_pop"], "mine") == ["music", "rhythm"]


def test_the_record_follows_the_form_and_sounds_alive():
    meta = {"ppq": 960, "fusion": ["rock"], "sections": [{"kind": "verse", "start_tick": 0, "end_tick": 15360}, {"kind": "prechorus", "start_tick": 15360, "end_tick": 23040}, {"kind": "chorus", "start_tick": 23040, "end_tick": 38400}]}
    a = LV.request({"level": "record", "genre": "ua_pop", "bpm": 110}, meta)
    assert a["denoise"] == LV.RECORD and a["melody"] == "mine" and a["form"] == ["verse", "pre-chorus", "chorus"] and LV.PLAYED in a["prompt"] and "fusion" in a["prompt"]
    b = LV.request({"level": "record", "genre": "ua_pop", "bpm": 110}, dict(meta, fusion_way="turns"))
    assert "form" not in b and all(t["denoise"] == LV.RECORD for t in b["turns"])


def test_automatic_record_is_a_file_and_not_a_track():
    js = (UI / "living.js").read_text(encoding="utf-8")
    auto = js[js.index("if (opts.auto || opts.save)"):js.index("if (opts.auto && o.ready)")]
    assert "/api/song/reveal" in auto and "livingTrack" not in auto


def test_heavy_and_club_music_keep_their_players():
    ask = lambda g: LV.request({"level": "record", "genre": g, "bpm": 120}, {})["prompt"]
    assert ask("edm").startswith(LV.CLUB) and ask("rnb").startswith(LV.PLAYED)
    assert all(g in PR.PROFILES for gs in LV.BANDS.values() for g in gs)


def test_the_record_keeps_the_beat_where_it_makes_the_genre(tmp_path):
    ask = lambda g, **k: LV.request(dict({"level": "record", "genre": g, "bpm": 120}, **k), k.pop("meta", {}))
    for g in ("rock", "metal", "dnb", "dubstep", "techno"):
        a = ask(g)
        assert a["mode"] == "hybrid" and a["trim"] == LV.KEEP_TRIM and "no drums" in a["prompt"] and LV.needs([g], None, "record") == ["music", "rhythm"]
    for g in ("hiphop", "ua_pop", "house", "trap", "rnb"):
        assert ask(g)["mode"] == "full" and "trim" not in ask(g) and LV.needs([g], None, "record") == ["whole"]
    assert ask("rock", rhythm="live")["mode"] == "full" and LV.mode("rock") == "full"
    assert LV.request({"level": "record", "genre": "hiphop", "bpm": 90}, {"fusion": ["rock"]})["mode"] == "full"
    assert all(g in PR.PROFILES for g in LV.KEEP_BEAT)


def test_own_drums_are_not_a_lost_rhythm():
    r = {"harmony": 0.8, "rhythm": 0.1}
    assert LV.lost(r, "record") and not LV.lost(r, "record", beat=False) and LV.lost({"harmony": 0.3, "rhythm": 0.9}, "record", beat=False)
