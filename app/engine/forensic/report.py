from __future__ import annotations

import base64
import csv
import html
import io
import json
import time
from pathlib import Path

from . import detect as D
from . import session as S
from . import spectro as SP

CERT = {"confirmed": "Підтверджено", "probable": "Ймовірно", "hypothesis": "Гіпотеза"}
SEV = {1: "Незначна", 2: "Помірна", 3: "Помітна", 4: "Серйозна", 5: "Критична"}
FIELDS = ["id", "track", "kind", "type", "name", "category", "t0", "t1", "dur", "f_lo", "f_hi", "f_c", "level_db", "channel", "severity",
          "confidence", "certainty", "method", "cause", "explain", "impact", "fix", "side_effects", "status", "recheck"]
HEAD_UA = {"id": "ID", "track": "Доріжка", "kind": "Тип доріжки", "type": "Код", "name": "Дефект", "category": "Категорія", "t0": "Початок, с",
           "t1": "Кінець, с", "dur": "Тривалість, с", "f_lo": "Нижня частота, Гц", "f_hi": "Верхня частота, Гц", "f_c": "Центральна частота, Гц",
           "level_db": "Рівень, дБ", "channel": "Канал", "severity": "Серйозність", "confidence": "Впевненість", "certainty": "Достовірність",
           "method": "Метод виявлення", "cause": "Ймовірна причина", "explain": "Пояснення", "impact": "Вплив", "fix": "Рекомендоване виправлення",
           "side_effects": "Побічні ефекти", "status": "Статус", "recheck": "Повторна перевірка"}


def collect(sid, tids=None):
    s = S.load(sid)
    rows, tracks = [], []
    for t in s["tracks"]:
        if tids and t["id"] not in tids:
            continue
        an = S.get_analysis(sid, t["id"])
        tracks.append((t, an))
        if not an:
            continue
        for a in an["artifacts"]:
            r = dict(a)
            r["track"] = t["name"]
            r["kind"] = S.KIND_UA.get(t["kind"], t["kind"])
            rows.append(r)
    return s, tracks, rows


def _fix_text(r):
    f = r.get("fix") or ""
    if f and " " not in f:
        from .restore import ALGOS

        al = ALGOS.get(f)
        if al:
            return f"{al['name']}. {al['desc']}"
    return f


def _val(r, k):
    if k == "fix":
        return _fix_text(r)
    v = r.get(k)
    if k == "certainty":
        return CERT.get(v, v)
    if k == "severity" and isinstance(v, (int, float)):
        return f"{int(v)} — {SEV.get(int(v), '')}"
    if k == "confidence" and isinstance(v, (int, float)):
        return f"{v:.2f}"
    if isinstance(v, float):
        return f"{v:.3f}" if abs(v) < 100 else f"{v:.1f}"
    if v is None:
        return ""
    return str(v)


def to_csv(rows) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow([HEAD_UA[k] for k in FIELDS])
    for r in rows:
        w.writerow([_val(r, k) for k in FIELDS])
    return "\ufeff" + buf.getvalue()


def to_json(s, tracks) -> dict:
    return {"generator": "InkBeat — Студія аудіоекспертизи та реставрації", "detector_version": D.VERSION, "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "session": {"id": s["id"], "title": s.get("title")},
            "tracks": [{"id": t["id"], "name": t["name"], "kind": t["kind"], "sr": t["sr"], "channels": t["channels"], "duration": t["duration"],
                        "bits": t.get("bits"), "format": t.get("format"), "version": t["cur"],
                        "operations": next(x for x in t["versions"] if x["v"] == t["cur"])["ops"], "analysis": an} for t, an in tracks]}


def _first(v):
    if isinstance(v, list):
        return max(v) if v else None
    return v


def _png_b64(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode()


def _num(v, nd=1, unit=""):
    if v is None:
        return "—"
    try:
        if v != v or abs(v) == float("inf"):
            return "—"
        return f"{v:.{nd}f}{unit}"
    except TypeError:
        return str(v)


def to_html(s, tracks, rows, with_images=True) -> str:
    e = html.escape
    parts = [f"""<!DOCTYPE html><html lang="uk"><head><meta charset="utf-8"><title>Звіт аудіоекспертизи — {e(s.get('title') or '')}</title>
<style>body{{font:14px/1.5 system-ui,Segoe UI,Roboto,sans-serif;background:#0f1115;color:#e6e8ee;margin:0;padding:28px}}
h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:18px;margin:28px 0 8px;border-bottom:1px solid #2a2f3a;padding-bottom:6px}}
.muted{{color:#8b93a7}}table{{border-collapse:collapse;width:100%;margin:8px 0;font-size:12.5px}}th,td{{border:1px solid #2a2f3a;padding:5px 7px;text-align:left;vertical-align:top}}
th{{background:#181c24}}.kv{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:8px}}.kv div{{background:#161a22;border:1px solid #2a2f3a;border-radius:8px;padding:8px}}
.kv b{{display:block;font-size:16px}}.c-confirmed{{color:#f87171}}.c-probable{{color:#fbbf24}}.c-hypothesis{{color:#93c5fd}}img{{max-width:100%;border-radius:6px;border:1px solid #2a2f3a}}
.note{{background:#161a22;border-left:3px solid #6366f1;padding:8px 12px;margin:10px 0}}@media print{{body{{background:#fff;color:#111}}th{{background:#eee}}.kv div{{background:#f6f6f6}}}}</style></head><body>
<h1>Звіт аудіоекспертизи</h1><div class="muted">{e(s.get('title') or '')} · створено {time.strftime('%d.%m.%Y %H:%M')} · версія детекторів {D.VERSION}</div>
<div class="note">Класи достовірності: <b class="c-confirmed">Підтверджено</b> — дефект виміряно кількома незалежними ознаками; <b class="c-probable">Ймовірно</b> — сильні ознаки, але можливе інше пояснення; <b class="c-hypothesis">Гіпотеза</b> — слабкі або непрямі ознаки, потрібна перевірка на слух.</div>"""]
    total = {"confirmed": 0, "probable": 0, "hypothesis": 0}
    for r in rows:
        total[r.get("certainty", "hypothesis")] = total.get(r.get("certainty", "hypothesis"), 0) + 1
    parts.append(f"<h2>Підсумок</h2><div class='kv'><div><span class='muted'>Доріжок</span><b>{len(tracks)}</b></div><div><span class='muted'>Усього знахідок</span><b>{len(rows)}</b></div>"
                 + "".join(f"<div><span class='muted'>{CERT[k]}</span><b class='c-{k}'>{v}</b></div>" for k, v in total.items()) + "</div>")
    for t, an in tracks:
        parts.append(f"<h2>{e(t['name'])} <span class='muted'>({e(S.KIND_UA.get(t['kind'], t['kind']))})</span></h2>")
        parts.append(f"<div class='muted'>{t['sr']} Гц · {t['channels']} кан. · {_num(t['duration'], 1, ' с')} · {e(str(t.get('format') or ''))} {e(str(t.get('subtype') or ''))} · версія {t['cur']}</div>")
        if not an:
            parts.append("<p class='muted'>Аналіз не виконано.</p>")
            continue
        L, tp, lv, st = an.get("loudness", {}), an.get("true_peak", {}), an.get("levels", {}), an.get("stereo", {})
        kv = [("Інтегральна гучність", _num(L.get("integrated"), 1, " LUFS")), ("Діапазон гучності (LRA)", _num(L.get("lra"), 1, " LU")),
              ("Макс. короткочасна", _num(L.get("short_term_max"), 1, " LUFS")), ("Справжній пік", _num(tp.get("max_dbtp"), 2, " dBTP")),
              ("RMS", _num(_first(lv.get("rms_dbfs")), 1, " дБFS")), ("Пік-фактор", _num(_first(lv.get("crest_db")), 1, " дБ")),
              ("Рівень шуму", _num(lv.get("noise_floor_dbfs"), 1, " дБFS")), ("Динамічний діапазон", _num(lv.get("dynamic_range_db"), 1, " дБ")),
              ("Кореляція каналів", _num(st.get("correlation"), 2)), ("Баланс каналів", _num(st.get("balance_db"), 1, " дБ"))]
        parts.append("<div class='kv'>" + "".join(f"<div><span class='muted'>{e(k)}</span><b>{e(v)}</b></div>" for k, v in kv) + "</div>")
        if with_images:
            try:
                y, sr = S.audio(s, t)
                png = SP.render(f"rep:{s['id']}:{t['id']}:{t['cur']}", y, sr, 0, t["duration"], 1200, 280, "log", "spec", 20, sr / 2, "mix", 90, None)
                parts.append(f"<p><img alt='Спектрограма' src='{_png_b64(png)}'></p>")
            except Exception:
                pass
        arts = an["artifacts"]
        if arts:
            parts.append("<table><tr><th>ID</th><th>Дефект</th><th>Час</th><th>Частоти</th><th>Серйозність</th><th>Достовірність</th><th>Пояснення</th><th>Як виправити</th></tr>")
            for a in sorted(arts, key=lambda x: (-x.get("severity", 0), x.get("t0", 0))):
                fr = f"{_num(a.get('f_lo'), 0)}–{_num(a.get('f_hi'), 0)} Гц" if a.get("f_lo") is not None else "—"
                parts.append(f"<tr><td>{e(a['id'])}</td><td>{e(a.get('name', a['type']))}</td><td>{_num(a.get('t0'), 3)}–{_num(a.get('t1'), 3)} с</td><td>{fr}</td>"
                             f"<td>{e(_val(a, 'severity'))}</td><td class='c-{a.get('certainty')}'>{e(CERT.get(a.get('certainty'), ''))} ({_num(a.get('confidence'), 2)})</td>"
                             f"<td>{e(a.get('explain', ''))}</td><td>{e(_fix_text(a))}</td></tr>")
            parts.append("</table>")
        else:
            parts.append("<p>Дефектів не виявлено.</p>")
        org = an.get("origin")
        if org and org.get("available"):
            parts.append("<h3>Походження: лише виміри</h3><p class='muted'>Нижче наведено виміряні ознаки без висновків і без відсотків «ймовірності». Жодна з ознак окремо не доводить спосіб створення запису.</p><table>")
            rows_o = [("Стабільні вузькі спектральні піки", org.get("stationary_count")), ("Кандидатів у піки", org.get("candidate_peaks")),
                      ("Регулярний крок між піками", _num(org.get("regular_spacing_hz"), 1, " Гц") if org.get("regular_spacing_hz") else "не виявлено"),
                      ("Верхня межа спектра", _num(org.get("cutoff_hz"), 0, " Гц") + (" (різкий зріз)" if org.get("brickwall") else "")),
                      ("Кореляція каналів", _num(org.get("stereo_correlation"), 3))]
            for k, v in rows_o:
                parts.append(f"<tr><td>{e(k)}</td><td>{e(str(v))}</td></tr>")
            parts.append(f"<tr><td>Метод</td><td class='muted'>{e(org.get('method', ''))}</td></tr></table>")
            for n in org.get("notes", []):
                parts.append(f"<p class='muted'>{e(n)}</p>")
        elif org:
            parts.append(f"<p class='muted'>Походження: {e(org.get('reason', 'вимірювання недоступні'))}</p>")
    parts.append("<p class='muted' style='margin-top:30px'>Звіт сформовано програмою InkBeat. Виявлення дефектів засноване на вимірюваннях сигналу; результати класу «Гіпотеза» слід перевіряти на слух.</p></body></html>")
    return "".join(parts)


_TR = {"f": None}


def _t(x):
    return _TR["f"](x) if _TR["f"] else x


def to_pdf(s, tracks, rows, path: Path):
    try:
        return _pdf_reportlab(s, tracks, rows, path)
    except ImportError:
        return _pdf_pillow(s, tracks, rows, path)


def _font_path():
    import os

    cands = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "segoeui.ttf", Path("C:/Windows/Fonts/arial.ttf"),
             Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
             Path("/System/Library/Fonts/Supplemental/Arial.ttf"), Path("/Library/Fonts/Arial.ttf")]
    for c in cands:
        if c.exists():
            return str(c)
    return None


def _pdf_reportlab(s, tracks, rows, path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Image, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.platypus import Paragraph as _Par

    def Paragraph(txt, sty):
        return _Par(_t(txt), sty)

    fp = _font_path()
    fn = "Helvetica"
    if fp:
        pdfmetrics.registerFont(TTFont("IBF", fp))
        fn = "IBF"
    st = ParagraphStyle("b", fontName=fn, fontSize=8.5, leading=11)
    h1 = ParagraphStyle("h1", fontName=fn, fontSize=16, leading=20, spaceAfter=6)
    h2 = ParagraphStyle("h2", fontName=fn, fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=4)
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=_t("Звіт аудіоекспертизи"), author="InkBeat")
    el = [Paragraph("Звіт аудіоекспертизи", h1), Paragraph(html.escape(f"{s.get('title') or ''} · {time.strftime('%d.%m.%Y %H:%M')} · знахідок: {len(rows)}"), st)]
    for t, an in tracks:
        el.append(Paragraph(html.escape(f"{t['name']} ({S.KIND_UA.get(t['kind'], t['kind'])})"), h2))
        if not an:
            el.append(Paragraph("Аналіз не виконано.", st))
            continue
        L, tp, lv = an.get("loudness", {}), an.get("true_peak", {}), an.get("levels", {})
        el.append(Paragraph(html.escape(f"Гучність {_num(L.get('integrated'), 1, ' LUFS')} · LRA {_num(L.get('lra'), 1, ' LU')} · справжній пік {_num(tp.get('max_dbtp'), 2, ' dBTP')} · "
                                        f"RMS {_num(_first(lv.get('rms_dbfs')), 1, ' дБFS')} · шум {_num(lv.get('noise_floor_dbfs'), 1, ' дБFS')}"), st))
        try:
            y, sr = S.audio(s, t)
            png = SP.render(f"rep:{s['id']}:{t['id']}:{t['cur']}", y, sr, 0, t["duration"], 1200, 240, "log", "spec", 20, sr / 2, "mix", 90, None)
            el.append(Image(io.BytesIO(png), width=270 * mm, height=54 * mm))
        except Exception:
            pass
        data = [[_t(x) for x in ["ID", "Дефект", "Час, с", "Серйозність", "Достовірність", "Як виправити"]]]
        for a in sorted(an["artifacts"], key=lambda x: (-x.get("severity", 0), x.get("t0", 0)))[:300]:
            data.append([a["id"], Paragraph(html.escape(a.get("name", a["type"])), st), f"{_num(a.get('t0'), 2)}–{_num(a.get('t1'), 2)}", _t(_val(a, "severity")),
                         _t(CERT.get(a.get("certainty"), "")), Paragraph(html.escape(_fix_text(a)), st)])
        if len(data) > 1:
            tb = Table(data, colWidths=[22 * mm, 60 * mm, 30 * mm, 30 * mm, 28 * mm, 100 * mm], repeatRows=1)
            tb.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), fn), ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8f0")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            el.append(tb)
        else:
            el.append(Paragraph("Дефектів не виявлено.", st))
        el.append(Spacer(1, 6))
    doc.build(el)
    return path


def _pdf_pillow(s, tracks, rows, path):
    from PIL import Image, ImageDraw, ImageFont

    W, H, M = 1754, 1240, 60
    fp = _font_path()

    def font(sz):
        try:
            return ImageFont.truetype(fp, sz) if fp else ImageFont.load_default()
        except Exception:
            return ImageFont.load_default()

    f1, f2, f3 = font(34), font(24), font(17)
    pages = []
    pg = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(pg)
    y = M

    def newpage():
        nonlocal pg, dr, y
        pages.append(pg)
        pg = Image.new("RGB", (W, H), "white")
        dr = ImageDraw.Draw(pg)
        y = M

    def line(txt, f, gap=6, color="black"):
        nonlocal y
        txt = _t(txt)
        words, cur = txt.split(" "), ""
        for w in words:
            test = (cur + " " + w).strip()
            if dr.textlength(test, font=f) > W - 2 * M and cur:
                if y > H - M - 30:
                    newpage()
                dr.text((M, y), cur, fill=color, font=f)
                y += f.size + gap
                cur = w
            else:
                cur = test
        if cur:
            if y > H - M - 30:
                newpage()
            dr.text((M, y), cur, fill=color, font=f)
            y += f.size + gap

    line("Звіт аудіоекспертизи", f1, 12)
    line(f"{s.get('title') or ''} · {time.strftime('%d.%m.%Y %H:%M')} · знахідок: {len(rows)}", f3, 14, "#555")
    for t, an in tracks:
        y += 10
        line(f"{t['name']} ({S.KIND_UA.get(t['kind'], t['kind'])})", f2, 8)
        if not an:
            line("Аналіз не виконано.", f3)
            continue
        L, tp = an.get("loudness", {}), an.get("true_peak", {})
        line(f"Гучність {_num(L.get('integrated'), 1, ' LUFS')} · LRA {_num(L.get('lra'), 1, ' LU')} · справжній пік {_num(tp.get('max_dbtp'), 2, ' dBTP')}", f3, 8, "#333")
        try:
            yy, sr = S.audio(s, t)
            png = SP.render(f"rep:{s['id']}:{t['id']}:{t['cur']}", yy, sr, 0, t["duration"], W - 2 * M, 220, "log", "spec", 20, sr / 2, "mix", 90, None)
            im = Image.open(io.BytesIO(png)).convert("RGB")
            if y + im.height > H - M:
                newpage()
            pg.paste(im, (M, y))
            y += im.height + 10
        except Exception:
            pass
        for a in sorted(an["artifacts"], key=lambda x: (-x.get("severity", 0), x.get("t0", 0)))[:200]:
            line(f"[{CERT.get(a.get('certainty'), '')}] {a.get('name', a['type'])} · {_num(a.get('t0'), 2)}–{_num(a.get('t1'), 2)} с · серйозність {a.get('severity')} · {_fix_text(a)}", f3, 4)
    pages.append(pg)
    pages[0].save(str(path), "PDF", resolution=150, save_all=True, append_images=pages[1:])
    return path


def build(sid, fmt="html", tids=None, folder=None, lang=None) -> dict:
    s, tracks, rows = collect(sid, tids)
    en = lang == "en"
    keep = [s.get("title") or ""] + [t["name"] for t, _ in tracks]
    d = Path(folder) if folder else S.sdir(sid) / "reports"
    d.mkdir(parents=True, exist_ok=True)
    from .export import safe_name

    base = d / f"{safe_name(s.get('title') or 'report')}_{time.strftime('%Y%m%d-%H%M%S')}"
    if fmt == "json":
        f = base.with_suffix(".json")
        f.write_text(json.dumps(to_json(s, tracks), ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    elif fmt == "csv":
        f = base.with_suffix(".csv")
        txt = to_csv(rows)
        if en:
            from ..i18n import tr_text

            txt = tr_text(txt, keep)
        f.write_text(txt, encoding="utf-8")
    elif fmt == "pdf":
        f = base.with_suffix(".pdf")
        if en:
            from .. import i18n as I18

            _TR["f"] = lambda x: I18.tr_text(x, keep)
        try:
            to_pdf(s, tracks, rows, f)
        finally:
            _TR["f"] = None
    else:
        f = base.with_suffix(".html")
        h = to_html(s, tracks, rows)
        if en:
            from ..i18n import tr_html

            h = tr_html(h, keep).replace('lang="uk"', 'lang="en"')
        f.write_text(h, encoding="utf-8")
    return {"file": str(f), "folder": str(d), "name": f.name, "rows": len(rows)}
