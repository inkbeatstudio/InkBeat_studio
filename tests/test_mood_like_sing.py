import statistics

import numpy as np

from app.engine.arranger import engine as E, mood as MD, novelty as NV, profiles as PR, prompt as PP, reference as REF, singing as SI


def _mid(genre, mood, seeds=5):
    vals = []
    for s in range(seeds):
        sp = E.generate({"preset": genre, "seconds": 70, "seed": s, **({"mood": mood} if mood else {})})
        assert not sp["warnings"]
        vals.append(statistics.mean(n["pitch"] for n in NV.main_line(sp)))
    return statistics.mean(vals)


def test_mood_is_understood_from_words():
    assert MD.parse("трап темний") == "dark" and MD.parse("dark trap") == "dark" and MD.parse("моторошний дрил") == "dark"
    assert MD.parse("щось низьке й глибоке") == "low" and MD.parse("deep house") is None and MD.parse("глибокий хаус") is None
    assert MD.parse("не темний трап") is None and MD.parse("весела поп-пісня") == "bright" and MD.parse("просто трап") is None
    sp = E.generate({"prompt": "темний трап", "seconds": 60, "seed": 1})
    assert sp["mood"] == "dark" and sp["key"]["mode"] == "minor"


def test_dark_music_sits_lower_in_every_genre():
    for g in PR.PROFILES:
        assert _mid(g, "dark", 3) <= _mid(g, None, 3) - 2, g


def test_dark_keeps_low_layer_and_reroll_keeps_mood():
    sp = E.generate({"preset": "trap", "mood": "dark", "seconds": 60, "seed": 4})
    ch = next(t for t in sp["tracks"] if t["role"] == "chords")
    assert min(n["pitch"] for n in ch["notes"]) <= 52
    again = E.compose(sp, roles=["pad"], seed=9)[0]["notes"]
    assert again and max(n[2] for n in again) <= MD.CAP["dark"]["pad"]


def test_new_ukrainian_genres_are_found_by_words():
    for text, g in (("мелодійний реп про осінь", "ua_poprap"), ("сумний хаус", "ua_pophouse"), ("ремікс для клубу", "ua_slap"), ("пост-панк про місто", "ua_wave"), ("бум-бек", "boombap"), ("хаус", "house"), ("реп", "ua_rap")):
        assert PR.match(text) == g, text


def test_lyrics_are_laid_over_the_song_form():
    text = "рядок один\nрядок два\n\nприспів раз\nприспів два\n\nдругий куплет\nще рядок"
    secs = [{"kind": k} for k in ("intro", "verse", "chorus", "verse", "chorus", "outro")]
    out = SI.lay(text, secs).split("\n\n")
    assert [x.split("\n")[0] for x in out] == ["[intro]", "[verse]", "[chorus]", "[verse]", "[chorus]", "[outro]"]
    assert "приспів раз" in out[2] and out[2] == out[4] and "другий куплет" in out[3]
    assert SI.lay("Куплет 1\nа б в\n\nПриспів:\nг ґ д", secs).startswith("[verse]") and "[chorus]" in SI.lay("Куплет 1\nа б в\n\nПриспів:\nг ґ д", secs)
    for n in range(1, 9):
        t = "\n\n".join(f"строфа {i} альфа\nстрофа {i} бета" for i in range(n))
        got = SI.lay(t, secs)
        assert all(f"строфа {i} альфа" in got for i in range(n)), n


def _voice(notes, sr=16000):
    y = []
    for m in notes:
        t = np.arange(int(0.5 * sr)) / sr
        f = 440 * 2 ** ((m - 69) / 12)
        y.append(0.3 * np.hanning(t.size) ** 0.3 * sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 6)))
    return np.concatenate(y).astype(np.float32)


def test_take_that_fits_the_song_wins():
    chords, scale = [{"start": 0, "end": 99, "root": 9, "quality": "m"}], [9, 11, 0, 2, 4, 5, 7]
    good = SI.rate(_voice([57, 60, 64, 62, 60, 57, 64, 69] * 2), 16000, chords, scale, [(0, 8)])
    bad = SI.rate(_voice([57.5, 60.5, 63.4, 61.5, 58.5, 56.5, 63.5, 68.5] * 2), 16000, chords, scale, [(0, 8)])
    none = SI.rate(np.zeros(32000, np.float32), 16000, chords, scale, [(0, 2)])
    assert good["total"] > bad["total"] + 0.1 and none["total"] == 0


def test_reference_register_and_even_kick():
    ref = {"height": 57.0, "key": {"mode": "minor"}, "lines": {"lead": []}}
    assert REF.register(ref) == "dark" and REF.register({**ref, "height": 66.0}) is None and REF.register({**ref, "height": None}) is None
    got = REF.even_kick([[4, 36, 100], [4, 38, 90], [8, 36, 100], [8, 38, 90], [12, 36, 100], [12, 38, 90]])
    assert {st for st, c, _ in got if c == 36} == {0, 4, 8, 12} and {st for st, c, _ in got if c == 38} == {4, 12}


def test_new_song_does_not_copy_the_reference_melody():
    line = [[i * 0.5, 0.45, p, 90] for i, p in enumerate([69, 72, 71, 67, 64, 69, 74, 72, 67, 65, 69, 71, 64, 62, 67, 72] * 4)]
    sp = E.generate({"preset": "ua_pop", "seconds": 60, "seed": 2})
    assert REF.copied(sp, {"lines": {"lead": line}}) == 0
    from app.engine.arranger import originality as OR

    sp = next(x for x in (E.generate({"preset": "trap", "seconds": 60, "seed": i}) for i in range(20)) if len(OR.fingerprint(x)) > 6)
    ppq = sp["ppq"]
    own = [[n["start_tick"] / ppq, 0.4, n["pitch"], 90] for n in NV.main_line(sp)]
    assert REF.copied(sp, {"lines": {"lead": own}}) >= 2


def test_songs_never_start_with_an_ending():
    for g in PR.PROFILES:
        for s in range(40):
            k = [x["kind"] for x in E.plan({"preset": g, "seconds": 90, "seed": s})["sections"]]
            assert k[0] not in ("outro", "bridge") and "outro" not in k[:-1] and "intro" not in k[1:], (g, s, k)
