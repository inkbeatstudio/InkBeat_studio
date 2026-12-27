from app.engine.arranger import engine as E, originality as O


def test_index_finds_a_transposed_copy(tmp_path, monkeypatch):
    line = [[0, 60], [1, 62], [1.5, 65], [2, 64], [3, 69], [3.5, 67], [4, 62], [5, 64], [6, 60], [6.5, 59], [7, 64], [8, 62]]
    f = tmp_path / "i.bin"
    O.save(set(O.grams(line)), 1, f)
    monkeypatch.setattr(O, "INDEX", f)
    O.index.cache_clear()
    try:
        assert O.index()[1] == 1
        assert O.matches([[a * 2 + 3, p + 5] for a, p in line]) >= 3
        assert O.matches([[a, p + (i % 2)] for i, (a, p) in enumerate(line)]) == 0
        assert O.grams([[i, 60 + i] for i in range(16)]) == []
    finally:
        O.index.cache_clear()


def test_created_songs_do_not_match_known_melodies():
    assert O.index()[1] > 800
    for g in ("trap", "ua_pop", "rock"):
        sp = E.generate_best({"preset": g, "seconds": 60, "quality": "studio", "taste": False, "seed": 5}, [], 6, audio=False)
        assert sp["originality"]["matches"] == 0 and sp["originality"]["songs"] > 800
