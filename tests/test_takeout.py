import json
import urllib.error
import zipfile

import pytest


def play(who, title="Song", header="YouTube Music", url="https://music.youtube.com/watch?v=a", day="2026-11-02"):
    return {"header": header, "title": title, "titleUrl": url.replace("music.youtube.com/watch", "www.youtube.com/watch") if header == "YouTube" else url, "subtitles": [{"name": who}], "time": f"{day}T10:00:00Z"}


CARD = '<div class="outer-cell mdl-cell"><div class="header-cell"><p class="mdl-typography--title">{h}<br></p></div><div class="content-cell">Ви переглянули <a href="https://music.youtube.com/watch?v=1">{t}</a><br><a href="https://www.youtube.com/channel/UC">{w}</a><br>2 лист. 2026 р., 10:00:00 EET<br></div></div>'
BASE = {"Скрябін": [("synth-pop", 2)], "Trap Man": [("trap", 5), ("american", 9)], "Drake": [("hip hop", 4)]}


@pytest.fixture()
def ls(tmp_path, monkeypatch):
    from app.engine.arranger import listens as LS, takeout as TO

    monkeypatch.setattr(LS, "path", lambda: tmp_path / "l.json")
    monkeypatch.setattr(TO, "SEEN", {})
    monkeypatch.setattr(TO.time, "sleep", lambda s: None)
    monkeypatch.setattr(TO, "_ask", lambda names: [{"name": n, "tags": [{"name": t, "count": c} for t, c in BASE[n]]} for n in names if n in BASE] + [{"name": "Інший", "aliases": [{"name": "Псевдо"}], "tags": [{"name": "phonk", "count": 1}]}])
    return LS


def test_archive_with_translated_names_gives_genres(ls, tmp_path):
    rows = [play("Trap Man - Topic")] * 6 + [play("Скрябін - Topic")] * 3 + [play("Скрябін – Тема", day="2023-01-05")] * 2 + [play("Псевдо - Topic")] + [play("Коти", "Watched Cats - part 1", "YouTube")] * 40
    f = tmp_path / "t.zip"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("Takeout/YouTube та YouTube Music/історія/історія переглядів.json", json.dumps(rows, ensure_ascii=False))
        z.writestr("Takeout/YouTube та YouTube Music/історія/пошук.json", json.dumps(rows[:1]))
        z.writestr("Takeout/фото.jpg", b"0")
    st = ls.take(f)
    assert st["file"]["plays"] == 12 and st["file"]["artists"] == 3
    assert [g["id"] for g in st["file"]["genres"]] == ["trap", "synthwave", "phonk"]
    assert {ls.pick(s) for s in range(200)} == {None, "trap", "synthwave", "phonk"}
    assert "Скрябін" not in ls.path().read_text(encoding="utf-8")


def test_html_and_cut_json_are_read(ls, tmp_path):
    a = tmp_path / "a.html"
    a.write_text("<html><body>" + CARD.format(h="YouTube Music", t="A &amp; B", w="Drake - Topic") * 3 + CARD.format(h="YouTube Music", t="Trap Man, Drake - Hit", w="Some Channel") + "</body></html>", encoding="utf-8")
    st = ls.take(a)
    assert st["file"]["plays"] == 4 and [g["id"] for g in st["file"]["genres"]] == ["ua_rap", "trap"]
    b = tmp_path / "b.json"
    b.write_text(json.dumps([play("Drake - Topic")] * 5)[:-60], encoding="utf-8")
    assert ls.take(b)["file"]["plays"] == 4


def test_file_and_diary_live_together(ls, tmp_path, monkeypatch):
    f = tmp_path / "a.json"
    f.write_text(json.dumps([play("Trap Man - Topic")]), encoding="utf-8")
    ls.take(f)
    monkeypatch.setattr(ls, "_get", lambda u: {"result": [{"genre": "deep house", "listen_count": 10}]})
    st = ls.connect("me")
    assert st["file"] and ls.shares() == {"trap": 0.5, "deephouse": 0.5}
    assert ls.disconnect()["file"] and ls.shares() == {"trap": 1.0}
    assert ls.drop_file() == {"name": "", "genres": [], "file": None} and not ls.path().exists()


def test_wrong_files_and_no_network_are_explained(ls, tmp_path, monkeypatch):
    from app.engine.arranger import takeout as TO

    for name, body in (("x.json", b"[]"), ("y.zip", b"PK\x03\x04zz"), ("z.html", b"<html>youtube.com/watch</html>"), ("w.json", json.dumps([play("Cats", header="YouTube")]).encode())):
        (tmp_path / name).write_bytes(body)
        with pytest.raises(ValueError):
            ls.take(tmp_path / name)
    f = tmp_path / "a.json"
    f.write_text(json.dumps([play("Drake - Topic")]), encoding="utf-8")
    TO.SEEN.clear()
    ok, calls = TO._ask, []

    def busy(names):
        calls.append(1)
        if len(calls) < 4:
            raise urllib.error.HTTPError("u", 503, "busy", {}, None)
        return ok(names)

    monkeypatch.setattr(TO, "_ask", busy)
    assert ls.take(f)["file"]["genres"][0]["id"] == "ua_rap"

    def off(names):
        raise urllib.error.URLError("no")

    monkeypatch.setattr(TO, "_ask", off)
    TO.SEEN.clear()
    with pytest.raises(ValueError):
        ls.take(f)
    assert ls.status()["file"]


def test_upload_route_runs_and_cleans_up(ls, tmp_path, monkeypatch):
    import io
    import threading

    from app import server as SV

    monkeypatch.setattr(SV.P, "workspace", lambda: tmp_path)
    c = SV.app.test_client()
    assert c.post("/api/arrange/history").status_code == 400
    r = c.post("/api/arrange/history", data={"file": (io.BytesIO(json.dumps([play("Drake - Topic")]).encode()), "watch-history.json")})
    for _ in range(200):
        j = c.get(f"/api/process/{r.get_json()['job']}").get_json()
        if j["status"] not in ("queued", "running"):
            break
        threading.Event().wait(0.05)
    assert j["status"] == "done" and j["result"]["file"]["plays"] == 1
    assert not list((tmp_path / "_generated").glob("history_*"))
