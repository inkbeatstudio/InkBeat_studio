from __future__ import annotations

import numpy as np
import scipy.linalg as sl
import scipy.ndimage as nd
import scipy.signal as ss

from . import dsp
from .detect import _lpc_residual, runs, group

VERSION = "1.0"


def P(k, label, kind="range", hint="", **kw):
    d = {"k": k, "label": label, "type": kind, "hint": hint}
    d.update(kw)
    return d


ALGOS = {
    "declip": dict(name="Відновлення кліпінгу", group="Імпульсні й цифрові дефекти", desc="Відновлює зрізані верхівки хвилі: дуга будується поліномом за схилами хвилі до й після зрізу, з умовою, що вона не нижча за рівень зрізу.",
                   params=[P("thr", "Поріг зрізу", hint="Частка від піку, вище якої відлік вважається зрізаним. 99,8% — для явного кліпінгу", min=0.9, max=1.0, step=0.001, default=0.998, pct=True),
                           P("ceiling", "Залишити запас", hint="Після відновлення верхівки стають вищими — програма зменшить гучність доріжки до цього справжнього піку. «0» — не змінювати гучність", min=-6, max=0, step=0.1, default=-1.0, unit="дБTP")]),
    "declick": dict(name="Прибирання клацань", group="Імпульсні й цифрові дефекти", desc="Знаходить короткі сплески (до 3 мс) і замінює їх інтерполяцією за сусіднім звуком.",
                    params=[P("sens", "Чутливість", hint="Більше — знаходить слабші клацання, але може зачепити гострі атаки", min=0.3, max=3, step=0.05, default=1.0),
                            P("maxlen", "Найдовше клацання", min=0.5, max=5, step=0.1, default=3, unit="мс", hint="Сплески, довші за це, не чіпаються")]),
    "decrackle": dict(name="Прибирання тріску", group="Імпульсні й цифрові дефекти", desc="Прибирає густі дрібні клацання (тріск) з нижчим порогом, ніж звичайне прибирання клацань.",
                      params=[P("sens", "Чутливість", min=0.3, max=3, step=0.05, default=1.6, hint="Більше — прибирає дрібніший тріск")]),
    "depop": dict(name="Прибирання хлопків", group="Імпульсні й цифрові дефекти", desc="Інтерполює довші поштовхи (до 20 мс), зокрема низькочастотні.",
                  params=[P("sens", "Чутливість", min=0.3, max=3, step=0.05, default=1.0), P("maxlen", "Найдовший хлопок", min=3, max=30, step=1, default=20, unit="мс")]),
    "dropfill": dict(name="Заповнення випадінь", group="Імпульсні й цифрові дефекти", desc="Заповнює «дірки» у звуці. До 6 мс — інтерполяцією. Довші — шукає в пісні таке саме місце (повтор приспіву, такту, лупу) і вставляє його з підгонкою гучності й плавними стиками: у музиці з повторами результат майже не відрізняється від оригіналу. Якщо повтору немає — спектральне продовження сусіднього звуку, це наближення.",
                     params=[P("thr", "Поріг тиші", min=-90, max=-50, step=1, default=-70, unit="дБFS"),
                             P("method", "Спосіб", "select", options=[["auto", "Повтор з пісні, інакше продовження"], ["interp", "Лише продовження сусіднього звуку"]], default="auto",
                               hint="«Повтор з пісні» дає найточніший результат у музиці, де фрагменти повторюються")]),
    "dc": dict(name="Прибрати зміщення нуля (DC)", group="Сигнал і стерео", desc="Фільтр верхніх частот 5 Гц без зсуву фази: прибирає постійну складову.", params=[]),
    "phasefix": dict(name="Виправлення фази й полярності", group="Сигнал і стерео", desc="Інвертує полярність каналу, вирівнює затримку між каналами або звужує протифазну складову.",
                     params=[P("mode", "Дія", "select", options=[["auto", "Автоматично"], ["flipR", "Інвертувати правий канал"], ["flipL", "Інвертувати лівий канал"], ["align", "Вирівняти затримку між каналами"], ["narrow", "Звузити протифазну складову"]], default="auto"),
                             P("amount", "Сила звуження", min=0, max=1, step=0.01, default=0.6, pct=True, hint="Лише для «Звузити»: на скільки зменшити бічну (S) складову")]),
    "monobass": dict(name="Моно-бас", group="Сигнал і стерео", desc="Робить усе нижче частоти розділу моно — прибирає розфазований бас.",
                     params=[P("freq", "Частота розділу", min=60, max=300, step=5, default=150, unit="Гц")]),
    "balance": dict(name="Баланс каналів", group="Сигнал і стерео", desc="Вирівнює гучність лівого й правого каналів.",
                    params=[P("db", "Зсув", min=-12, max=12, step=0.1, default=0, unit="дБ", hint="0 — вирівняти автоматично за середньою потужністю; + підсилює лівий, − правий")]),
    "denoise": dict(name="Шумоподавлення", group="Шум і фон", desc="Адаптивне спектральне шумоподавлення (MMSE-LSA з відстеженням шуму в часі). Виділіть ділянку, де лише шум, щоб програма взяла з неї відбиток.",
                    params=[P("method", "Метод", "select", options=[["smart", "Спектральний (адаптивний)"], ["neural", "Нейромережа: найчистіше, без «булькання»"]], default="smart",
                              hint="Нейромережа прибирає шум і фон із музики та співу, зберігаючи тембр. Потрібен модуль «Музичне шумоочищення» (Налаштування → Додаткові модулі); працює повільніше"),
                            P("amount", "Сила", min=3, max=36, step=0.5, default=14, unit="дБ", hint="Для спектрального методу — глибина приглушення. Для нейромережі: 36 — повністю очищений звук, менше — домішується трохи оригіналу"),
                            P("sens", "Поріг", min=0.5, max=3, step=0.05, default=1.5, hint="Більше — обережніше (лише спектральний метод)"),
                            P("profile", "Відбиток шуму з виділення", "toggle", default=False, hint="Увімкніть і виділіть ділянку, де звучить лише шум")]),
    "dehiss": dict(name="Прибирання шипіння", group="Шум і фон", desc="Шумоподавлення, зосереджене на високих частотах (вище 4–5 кГц).",
                   params=[P("amount", "Сила", min=3, max=30, step=0.5, default=12, unit="дБ"), P("hiss", "Акцент на шипінні", min=0, max=1, step=0.01, default=1.0, pct=True)]),
    "dehum": dict(name="Прибирання гулу", group="Шум і фон", desc="Оцінює тон гулу та його гармоніки (частота уточнюється до 0,01 Гц) і стежить, як їхні рівень і фаза змінюються в часі. Оцінка береться з проміжків між ударами, тому бочка й бас не збивають її. Віднімається саме гул — музика на сусідніх частотах не зачіпається. Альтернатива — вузькі вирізи.",
                  params=[P("base", "Частота мережі", "select", options=[["auto", "Автоматично"], ["50", "50 Гц"], ["60", "60 Гц"]], default="auto"),
                          P("mode", "Метод", "select", options=[["subtract", "Віднімання оціненого гулу"], ["notch", "Вузькі вирізи"]], default="subtract"),
                          P("harm", "Гармонік (до)", min=1, max=16, step=1, default=8, hint="Вирізаються лише ті гармоніки, які реально чути в доріжці"),
                          P("bw", "Ширина вирізу", min=0.3, max=6, step=0.1, default=1.2, unit="Гц", hint="Лише для методу «Вузькі вирізи»"),
                          P("all", "Вирізати всі гармоніки", "toggle", default=False, hint="Ігнорувати перевірку присутності й вирізати всі")]),
    "dither": dict(name="Зменшення шуму квантування", group="Шум і фон", desc="Зменшує шум і «зернистість» низької розрядності. Втрачену точність відновити неможливо.",
                   params=[P("amount", "Сила", min=3, max=24, step=0.5, default=10, unit="дБ")]),
    "deess": dict(name="Деесер", group="Тон і простір", desc="Динамічно приглушує шиплячі «с», «ш», «ц» лише тоді, коли вони надто гучні.",
                  params=[P("lo", "Від", min=3000, max=8000, step=50, default=5000, unit="Гц"), P("hi", "До", min=6000, max=14000, step=50, default=10000, unit="Гц"),
                          P("thr", "Поріг", min=-30, max=0, step=0.5, default=-12, unit="дБ", hint="Рівень смуги відносно всього звуку, вище якого починається приглушення"),
                          P("max", "Найбільше приглушення", min=1, max=24, step=0.5, default=10, unit="дБ")]),
    "dereverb": dict(name="Придушення відлуння", group="Тон і простір", desc="Лінійне передбачення пізнього відлуння в частотних смугах (метод WPE): відлуння віднімається як передбачуване продовження попереднього звуку, тому не з'являються «булькання» й тремтіння висоти. Для стерео обидва канали обробляються разом, і стереокартина зберігається. Альтернатива — швидке спектральне віднімання.",
                     params=[P("method", "Метод", "select", options=[["wpe", "Лінійне передбачення (чисто, повільніше)"], ["spectral", "Спектральне віднімання (швидко)"], ["neural", "Нейромережа (найсухіший звук)"]], default="wpe",
                               hint="Нейромережа робить запис майже повністю сухим. Потрібен модуль «Прибирання реверберації» (Налаштування → Додаткові модулі)"),
                             P("t60", "Час затухання", min=0.2, max=6, step=0.05, default=1.2, unit="с", hint="Підставляється з аналізу, якщо він виявив відлуння"),
                             P("amount", "Сила", min=0, max=1, step=0.01, default=0.6, pct=True), P("floor", "Найбільше приглушення", min=3, max=30, step=0.5, default=14, unit="дБ", hint="Лише для спектрального віднімання")]),
    "resonance": dict(name="Придушення резонансу", group="Тон і простір", desc="Динамічний вузький виріз: приглушує частоту лише тоді, коли вона виступає над сусідніми.",
                      params=[P("freq", "Частота", min=100, max=18000, step=1, default=3000, unit="Гц"), P("width", "Ширина", min=0.02, max=1, step=0.01, default=0.12, unit="окт"),
                              P("thr", "Поріг виступу", min=3, max=24, step=0.5, default=8, unit="дБ"), P("max", "Найбільше приглушення", min=1, max=24, step=0.5, default=9, unit="дБ")]),
    "dyneq": dict(name="Динамічний еквалайзер", group="Тон і простір", desc="Смуга, що приглушується (або підсилюється), лише коли її рівень перетинає поріг.",
                  params=[P("freq", "Частота", min=40, max=18000, step=1, default=2500, unit="Гц"), P("width", "Ширина", min=0.1, max=3, step=0.05, default=0.8, unit="окт"),
                          P("thr", "Поріг", min=-60, max=0, step=0.5, default=-30, unit="дБFS"), P("ratio", "Відношення", min=1, max=10, step=0.1, default=3),
                          P("max", "Межа зміни", min=1, max=24, step=0.5, default=8, unit="дБ")]),
    "transient": dict(name="Відновлення атак", group="Тон і простір", desc="Підсилює початок ударів і нот, повертаючи чіткість, розмиту стисканням чи кодеком.",
                      params=[P("attack", "Атака", min=0, max=12, step=0.25, default=4, unit="дБ"), P("sustain", "Хвіст", min=-9, max=6, step=0.25, default=0, unit="дБ"),
                              P("hf", "Лише високі частоти", "toggle", default=False, hint="Підсилювати атаки тільки вище 1,5 кГц — м'якше для баса")]),
    "specatten": dict(name="Спектральне приглушення", group="Спектральні інструменти", desc="Приглушує звук лише у виділеній частотно-часовій області (прямокутник, пензель або довільне виділення).",
                      params=[P("gain", "Приглушення", min=-60, max=0, step=0.5, default=-18, unit="дБ"), P("soft", "М'які краї", min=0, max=1, step=0.01, default=0.5, pct=True)]),
    "specinterp": dict(name="Спектральне відновлення", group="Спектральні інструменти", desc="Замінює вміст виділеної області інтерполяцією з сусіднього в часі звуку: прибирає дзвінки, кашель, свист, шви.",
                       params=[P("blend", "Сила", min=0, max=1, step=0.01, default=1.0, pct=True)]),
    "bwext": dict(name="Розширення смуги (реконструкція верхів)", group="Спектральні інструменти", desc="Домальовує високі частоти вище зрізу кодека. Для кожного моменту програма вимірює, як спадає спектр під зрізом, і продовжує цей нахил угору, а дрібну структуру бере з сусідньої смуги — тому яскравість змінюється разом із музикою, удари лишаються чіткими. Втраченої інформації у файлі вже немає, тож це правдоподібна реконструкція, а не відновлення оригіналу.",
                  params=[P("cutoff", "Частота зрізу", min=3000, max=21000, step=10, default=16000, unit="Гц", hint="Підставляється з аналізу"),
                          P("method", "Метод", "select", options=[["adaptive", "Адаптивний (за нахилом спектра)"], ["simple", "Простий (фіксований рівень)"]], default="adaptive"),
                          P("amount", "Рівень", min=-24, max=6, step=0.5, default=0, unit="дБ", hint="0 — точно за продовженим нахилом спектра; мінус — обережніше"),
                          P("slope", "Додатковий спад", min=0, max=24, step=0.5, default=0, unit="дБ/окт", hint="Робить домальовані верхи м'якшими")]),
    "lowpass": dict(name="Фільтр високих частот (зріз)", group="Спектральні інструменти", desc="Прибирає складові вище частоти, без зсуву фази.",
                    params=[P("freq", "Частота", min=1000, max=22000, step=10, default=19000, unit="Гц")]),
    "tplimit": dict(name="Лімітер справжнього піку", group="Динаміка", desc="М'яко приглушує короткі піки, щоб справжній пік не перевищував межу.",
                    params=[P("ceiling", "Межа", min=-6, max=0, step=0.1, default=-1.0, unit="дБTP"), P("release", "Відновлення", min=10, max=500, step=5, default=80, unit="мс")]),
    "debleed": dict(name="Придушення протікання", group="Розділення стемів", desc="Приглушує звук іншої доріжки, що протікає в цю. Режим «За доріжкою-джерелом» використовує спектр доріжки, з якої протікає звук; «Нейромережа» — модуль розбору пісні.",
                    params=[P("mode", "Метод", "select", options=[["ref", "За доріжкою-джерелом"], ["neural", "Нейромережа (експериментально)"]], default="ref"),
                            P("source", "Доріжка-джерело", "track", default=""), P("amount", "Сила", min=0, max=1, step=0.01, default=0.7, pct=True)]),
    "neuralvocal": dict(name="Нейро-очищення вокалу", group="Розділення стемів", desc="Нейромережа залишає з доріжки лише голос (модуль «Розбір пісні»). Експериментально: може додати штучність.", experimental=True,
                        params=[P("keep", "Домішати оригінал", min=0, max=0.5, step=0.01, default=0.05, pct=True)]),
}
for k, v in ALGOS.items():
    v["id"] = k


def _ar_coef(segs, order):
    r = np.zeros(order + 1)
    for s in segs:
        s = np.asarray(s, dtype=np.float64)
        if s.size <= order:
            continue
        s = s - s.mean()
        full = np.correlate(s, s, "full")[s.size - 1: s.size + order]
        r[: full.size] += full
    if r[0] <= 0:
        return None
    r[0] *= 1.0001
    try:
        a = sl.solve_toeplitz(r[:order], -r[1:order + 1])
    except Exception:
        return None
    return np.r_[1.0, a]


def ar_interp(x, a, b, order=32, clip_level=None):
    L = b - a
    ctx = max(3 * order, 2 * L, 64)
    s0, s1 = max(0, a - ctx), min(x.size, b + ctx)
    seg = x[s0:s1].astype(np.float64)
    ua, ub = a - s0, b - s0
    left, right = seg[:ua], seg[ub:]
    p = min(order, max(4, min(left.size, right.size) // 3))
    coef = _ar_coef([left, right], p)
    if coef is None:
        return
    N = seg.size
    rows = N - p
    if rows <= 0:
        return
    A = np.zeros((rows, N))
    rev = coef[::-1]
    for i in range(rows):
        A[i, i:i + p + 1] = rev
    unk = np.zeros(N, bool)
    unk[ua:ub] = True
    Au, Ak = A[:, unk], A[:, ~unk]
    rhs = -Ak @ seg[~unk]
    try:
        sol = sl.lstsq(Au, rhs, lapack_driver="gelsy")[0]
    except Exception:
        return
    if clip_level is not None:
        sign = np.sign(seg[ua:ub])
        sign[sign == 0] = 1
        sol = sign * np.maximum(np.abs(sol), clip_level)
        sol = np.where(np.sign(sol) == sign, sol, sign * clip_level)
    x[a:b] = sol.astype(x.dtype)


def spectral_fill(x, a, b, sr):
    import librosa

    nf, hop = 2048, 256
    pad = nf * 2
    s0, s1 = max(0, a - pad), min(x.size, b + pad)
    seg = x[s0:s1].astype(np.float32)
    X = librosa.stft(seg, n_fft=nf, hop_length=hop)
    fa = max(0, (a - s0) // hop - 2)
    fb = min(X.shape[1] - 1, (b - s0) // hop + 6)
    if fb - fa < 2:
        return
    m0, m1 = np.abs(X[:, fa]), np.abs(X[:, fb])
    ph = np.angle(X[:, fa])
    adv = 2 * np.pi * np.arange(X.shape[0]) * hop / nf
    for j in range(fa + 1, fb):
        w = (j - fa) / (fb - fa)
        ph = ph + adv
        X[:, j] = ((1 - w) * m0 + w * m1) * np.exp(1j * ph)
    y = librosa.istft(X, hop_length=hop, length=seg.size)
    ua, ub = a - s0, b - s0
    fl = min(64, (ub - ua) // 4 + 1)
    out = seg.copy()
    out[ua:ub] = y[ua:ub]
    r = np.linspace(0, 1, fl)
    out[ua:ua + fl] = seg[ua:ua + fl] * (1 - r) + y[ua:ua + fl] * r
    out[ub - fl:ub] = y[ub - fl:ub] * (1 - r) + seg[ub - fl:ub] * r
    x[s0:s1] = out


def impulse_ranges(x, sr, sens, maxlen_s, minlen_s=0.0, perc=False):
    e = _lpc_residual(x, 24 if sr <= 48000 else 32, sr)
    ae = np.abs(e)
    B = 2048
    nb = ae.size // B
    if nb < 2:
        return []
    med = np.median(ae[: nb * B].reshape(nb, B), axis=1)
    med = np.maximum(np.interp(np.arange(ae.size), np.arange(nb) * B + B / 2, med), 1e-7)
    thr = (10.0 if not perc else 16.0) / sens
    cand = np.flatnonzero(ae / (1.4826 * med) > thr)
    if not cand.size:
        return []
    out = []
    pad = max(2, int(0.0003 * sr))
    w5, w15 = int(0.004 * sr), int(0.015 * sr)
    for a, b, k in group(list(cand), list(cand + 1), int(0.001 * sr)):
        d = (b - a) / sr
        if d > maxlen_s or d < minlen_s:
            continue
        pre = ae[max(0, a - w15): max(0, a - w5)]
        post = ae[b + w5: b + w15]
        if pre.size < 8 or post.size < 8:
            continue
        ctxl = max(np.sqrt(np.mean(pre ** 2)), np.sqrt(np.mean(post ** 2))) + 1e-9
        if ae[a:b + 1].max() / ctxl < 4 / max(sens, 0.3) * 1.5 or np.sqrt(np.mean(post ** 2)) / (np.sqrt(np.mean(pre ** 2)) + 1e-9) > 3:
            continue
        out.append((max(0, a - pad), min(x.size, b + pad + 1)))
    return out


def _stft(x, nf=2048, hop=512):
    import librosa

    return librosa.stft(np.asarray(x, dtype=np.float32), n_fft=nf, hop_length=hop)


def _istft(X, n, hop=512):
    import librosa

    return librosa.istft(X, hop_length=hop, length=n).astype(np.float32)


def _hz_bins(sr, nf):
    return np.fft.rfftfreq(nf, 1 / sr)


def poly_declip(x, a, b, lvl, deg=4):
    L = b - a
    k = max(8, min(L, 64))
    lo, hi = max(0, a - k), min(x.size, b + k)
    idx = np.r_[np.arange(lo, a), np.arange(b, hi)]
    if idx.size < deg + 2:
        return
    tt = (idx - a) / max(1, L)
    co = np.polyfit(tt, x[idx].astype(np.float64), min(deg, idx.size - 1))
    val = np.polyval(co, (np.arange(a, b) - a) / max(1, L))
    sign = np.sign(x[a:b])
    sign[sign == 0] = 1
    val = np.where(np.sign(val) == sign, val, sign * lvl)
    val = sign * np.minimum(np.maximum(np.abs(val), lvl), lvl * 4)
    x[a:b] = val.astype(x.dtype)


def a_declip(y, sr, p, ctx):
    y = y.copy()
    thr_rel = float(p.get("thr", 0.998))
    n = 0
    for ch in range(y.shape[0]):
        x = y[ch]
        pk = float(np.abs(x).max())
        if pk < 0.1:
            continue
        lvl = pk * thr_rel
        r = runs(np.abs(x) >= lvl)
        r = r[(r[:, 1] - r[:, 0]) >= 2] if r.size else r
        for a, b in r:
            if b - a > 2000:
                continue
            poly_declip(x, int(a), int(b), lvl)
            n += 1
    if ctx is not None:
        ctx["fixed"] = n
    ceil = float(p.get("ceiling", -1.0))
    if ceil < 0:
        tp = dsp.true_peak(y, sr)["max_dbtp"]
        if tp > ceil:
            y *= 10 ** ((ceil - tp) / 20)
    return y


def _impulse_fix(y, sr, p, ctx, maxlen, minlen=0.0):
    y = y.copy()
    perc = (ctx or {}).get("kind") in ("drums", "percussion")
    sens = float(p.get("sens", 1.0))
    n = 0
    for ch in range(y.shape[0]):
        x = y[ch]
        for a, b in impulse_ranges(x, sr, sens, maxlen, minlen, perc):
            if b - a <= 300:
                ar_interp(x, a, b, 32)
            else:
                spectral_fill(x, a, b, sr)
            n += 1
    if ctx is not None:
        ctx["fixed"] = n
    return y


def a_declick(y, sr, p, ctx):
    return _impulse_fix(y, sr, p, ctx, float(p.get("maxlen", 3)) / 1000)


def a_decrackle(y, sr, p, ctx):
    return _impulse_fix(y, sr, dict(p, sens=float(p.get("sens", 1.6))), ctx, 0.003)


def a_depop(y, sr, p, ctx):
    return _impulse_fix(y, sr, p, ctx, float(p.get("maxlen", 20)) / 1000, 0.0015)


def repeat_fill(y, s0, s1, sr, min_score=0.6):
    from scipy.signal import fftconvolve, resample_poly

    n = y.shape[1]
    q = max(1, int(sr // 11025))
    fs = sr / q
    m = dsp.mono(y).astype(np.float64)
    md = resample_poly(m, 1, q) if q > 1 else m
    a0, a1 = s0 // q, -(-s1 // q)
    G = a1 - a0
    P = min(int(1.0 * fs), a0)
    Q = min(int(0.5 * fs), md.size - a1)
    if P < int(0.2 * fs) or Q < int(0.1 * fs):
        return 0.0
    T, U = md[a0 - P:a0], md[a1:a1 + Q]
    eT, eU = np.sqrt((T * T).sum()) + 1e-12, np.sqrt((U * U).sum()) + 1e-12
    cs = np.r_[0.0, np.cumsum(md * md)]
    cp = fftconvolve(md, T[::-1], mode="valid")
    ep = np.sqrt(np.maximum(cs[P:P + cp.size] - cs[:cp.size], 0)) + 1e-12
    ncp = cp / (ep * eT)
    cq = fftconvolve(md, U[::-1], mode="valid")
    eq = np.sqrt(np.maximum(cs[Q:Q + cq.size] - cs[:cq.size], 0)) + 1e-12
    ncq = cq / (eq * eU)
    g = np.arange(P, md.size - G - Q + 1)
    if g.size == 0:
        return 0.0
    sc = (P * ncp[g - P] + Q * ncq[g + G]) / (P + Q)
    gap_e = cs[np.minimum(g + G, md.size)] - cs[g]
    ctx_e = (eT ** 2 / P + eU ** 2 / Q) / 2 * G
    sc[gap_e < 0.2 * ctx_e] = -1
    sc[np.abs(g - a0) < P + G + Q] = -1
    k = int(np.argmax(sc))
    if sc[k] < min_score:
        return 0.0
    c0 = g[k] * q
    L = s1 - s0
    best, bo = -2.0, 0
    W = min(int(0.2 * sr), s0)
    ref = m[s0 - W:s0]
    for o in range(-2 * q, 2 * q + 1):
        cc = c0 + o
        if cc - W < 0 or cc + L > n:
            continue
        seg = m[cc - W:cc]
        v = float(np.dot(ref, seg) / (np.linalg.norm(ref) * np.linalg.norm(seg) + 1e-12))
        if v > best:
            best, bo = v, o
    c0 += bo
    if c0 - W < 0 or c0 + L + int(0.2 * sr) > n:
        return 0.0
    F = max(16, int(0.004 * sr))
    for ch in range(y.shape[0]):
        x = y[ch]
        pre_o = x[max(0, s0 - W):s0]
        pre_c = x[max(0, c0 - W):c0]
        post_o = x[s1:s1 + W]
        post_c = x[c0 + L:c0 + L + W]
        num = np.sqrt((pre_o ** 2).mean() + (post_o ** 2).mean() + 1e-20)
        den = np.sqrt((pre_c ** 2).mean() + (post_c ** 2).mean() + 1e-20)
        gain = float(np.clip(num / den, 0.5, 2.0))
        lo, hi = max(0, s0 - F), min(n, s1 + F)
        src = x[c0 - (s0 - lo):c0 + (hi - s0)].astype(np.float64) * gain
        w = np.ones(hi - lo)
        r = np.sin(np.linspace(0, np.pi / 2, s0 - lo)) ** 2 if s0 > lo else np.zeros(0)
        w[:s0 - lo] = r
        e = hi - s1
        if e > 0:
            w[hi - lo - e:] = np.cos(np.linspace(0, np.pi / 2, e)) ** 2
        x[lo:hi] = (x[lo:hi] * (1 - w) + src[:hi - lo] * w).astype(x.dtype)
    return float(sc[k])


def a_dropfill(y, sr, p, ctx):
    y = y.copy()
    k = max(1, sr // 1000)
    thr = 10 ** (float(p.get("thr", -70)) / 20)
    use_rep = p.get("method", "auto") != "interp"
    m = dsp.mono(y)
    n = m.size // k
    env = np.abs(m[: n * k]).reshape(n, k).max(axis=1)
    edb = dsp.db(env)
    cnt, rep = 0, 0
    for a, b in runs(env < thr):
        L = b - a
        if L < 2 or L > 2000:
            continue
        pre, post = edb[max(0, a - 50): a], edb[b: b + 50]
        if pre.size < 20 or post.size < 20 or np.median(pre) < -45 or np.median(post) < -45:
            continue
        s0, s1 = a * k, b * k
        while s0 > 0 and abs(float(m[s0 - 1])) < thr:
            s0 -= 1
        while s1 < m.size and abs(float(m[s1])) < thr:
            s1 += 1
        if s1 - s0 > 260 and use_rep and repeat_fill(y, s0, s1, sr) > 0:
            rep += 1
        elif s1 - s0 <= 260:
            for ch in range(y.shape[0]):
                ar_interp(y[ch], s0, s1, 32)
        else:
            for ch in range(y.shape[0]):
                spectral_fill(y[ch], s0, s1, sr)
        cnt += 1
    if ctx is not None:
        ctx["fixed"] = cnt
        ctx["repeat"] = rep
    return y


def a_dc(y, sr, p, ctx):
    sos = ss.butter(2, 5.0, "highpass", fs=sr, output="sos")
    out = ss.sosfiltfilt(sos, y - y.mean(axis=1, keepdims=True), axis=1)
    return out.astype(np.float32)


def a_phasefix(y, sr, p, ctx):
    if y.shape[0] < 2:
        return y
    mode = p.get("mode", "auto")
    y = y.copy()
    L, R = y[0], y[1]
    if mode == "auto":
        c = float(np.dot(L, R) / (np.linalg.norm(L) * np.linalg.norm(R) + 1e-12))
        mode = "flipR" if c < -0.8 else "align"
        if mode == "align":
            lag = _lag(L, R, sr)
            if lag == 0:
                mode = "narrow"
    if mode == "flipR":
        y[1] = -R
    elif mode == "flipL":
        y[0] = -L
    elif mode == "align":
        lag = _lag(L, R, sr)
        if lag:
            y[1] = np.roll(R, -lag)
            if lag > 0:
                y[1, -lag:] = 0
            else:
                y[1, :-lag] = 0
    else:
        a = float(p.get("amount", 0.6))
        M, S = (L + R) / 2, (L - R) / 2
        S = S * (1 - a)
        y[0], y[1] = M + S, M - S
    return y


def _lag(L, R, sr, max_ms=3.0):
    m = int(max_ms / 1000 * sr)
    n = min(L.size, sr * 30)
    a, b = L[:n] - L[:n].mean(), R[:n] - R[:n].mean()
    M = 1 << int(np.ceil(np.log2(2 * n)))
    x = np.fft.irfft(np.fft.rfft(b, M) * np.conj(np.fft.rfft(a, M)), M)
    cand = np.r_[x[:m + 1], x[-m:]]
    i = int(np.argmax(cand))
    lag = i if i <= m else i - cand.size
    return lag if abs(cand[i]) > 1.1 * abs(x[0]) else 0


def a_monobass(y, sr, p, ctx):
    if y.shape[0] < 2:
        return y
    f = float(p.get("freq", 150))
    sos = ss.butter(4, f, "lowpass", fs=sr, output="sos")
    L, R = y[0].astype(np.float64), y[1].astype(np.float64)
    S = (L - R) / 2
    Sl = ss.sosfiltfilt(sos, S)
    S2 = S - Sl
    M = (L + R) / 2
    return np.stack([M + S2, M - S2]).astype(np.float32)


def a_balance(y, sr, p, ctx):
    if y.shape[0] < 2:
        return y
    d = float(p.get("db", 0))
    if d == 0:
        eL, eR = (y[0].astype(np.float64) ** 2).mean(), (y[1].astype(np.float64) ** 2).mean()
        d = -10 * np.log10((eL + 1e-12) / (eR + 1e-12))
    g = 10 ** (d / 40)
    out = y.copy()
    out[0] *= g
    out[1] /= g
    return out


def _neural(key, y, sr, wet):
    from .. import extra_models

    clean = extra_models.apply(key, y, sr)[: y.shape[0], : y.shape[1]]
    if clean.shape[0] < y.shape[0]:
        clean = np.repeat(clean, y.shape[0], 0)
    if clean.shape[1] < y.shape[1]:
        clean = np.pad(clean, ((0, 0), (0, y.shape[1] - clean.shape[1])))
    w = float(np.clip(wet, 0.0, 1.0))
    return (clean * w + y * (1 - w)).astype(np.float32)


def a_denoise(y, sr, p, ctx):
    from ..processing import denoise_smart

    if p.get("method") == "neural":
        amt = float(p.get("amount", 14))
        return _neural("denoise", y, sr, 1.0 if amt >= 36 else 1 - 10 ** (-amt / 20))

    prof = (ctx or {}).get("profile_y")
    if not p.get("profile"):
        prof = None
    out, st = denoise_smart(y, sr, float(p.get("amount", 14)), float(p.get("sens", 1.5)), None, None, profile_y=prof, hiss=float(p.get("hiss", 0.4)))
    return out


def a_dehiss(y, sr, p, ctx):
    from ..processing import denoise_smart

    out, st = denoise_smart(y, sr, float(p.get("amount", 12)), 1.7, None, None, hiss=float(p.get("hiss", 1.0)))
    sos = ss.butter(4, 3500, "highpass", fs=sr, output="sos")
    hi_o = ss.sosfiltfilt(sos, out, axis=1)
    hi_i = ss.sosfiltfilt(sos, y, axis=1)
    return (y - hi_i + hi_o).astype(np.float32)


def a_dither(y, sr, p, ctx):
    from ..processing import denoise_smart

    out, st = denoise_smart(y, sr, float(p.get("amount", 10)), 1.2, None, None, hiss=0.6)
    return out


def _refine_base(x, sr, base, harm):
    k = max(1, sr // 2000)
    xd = ss.decimate(x, k, ftype="fir") if k > 1 else x
    srd = sr / k
    n = min(xd.size, int(srd * 120))
    xd = xd[:n].astype(np.float64)
    B = int(0.2 * srd)
    if n < B * 4:
        return base
    hop = B // 2
    win = np.hanning(B)
    starts = np.arange(0, n - B + 1, hop)
    frames = np.lib.stride_tricks.sliding_window_view(xd, B)[starts] * win
    tt = (starts[:, None] + np.arange(B)[None, :]) / srd
    hs = [h for h in range(1, min(harm, 4) + 1) if base * h < srd / 2 - 20]
    wts = {}
    for h in hs:
        C = (frames * np.exp(-2j * np.pi * base * h * tt)).sum(axis=1)
        a = np.abs(C)
        w = 1.0 / (a ** 2 + 1e-14)
        w *= a <= max(np.percentile(a, 30) * 3, 1e-12)
        wts[h] = w
    best, bf = -1.0, base
    for f in np.arange(base - 0.25, base + 0.2501, 0.005):
        e = 0.0
        for h in hs:
            C = (frames * np.exp(-2j * np.pi * f * h * tt)).sum(axis=1)
            e += abs((wts[h] * C).sum()) / (wts[h].sum() + 1e-20)
        if e > best:
            best, bf = e, f
    return float(bf)


def hum_subtract(y, sr, base, harms, block=0.2, sigma=2.5, iters=2, min_stab=0.0, info=False):
    from scipy.signal import fftconvolve, resample_poly

    n = y.shape[1]
    top = base * max(harms) + 60
    fs = int(min(sr, max(1000, 2 ** int(np.ceil(np.log2(2.4 * top))))))
    g = np.gcd(int(sr), fs)
    up, dn = fs // g, int(sr) // g
    B = max(32, int(block * fs))
    win = np.hanning(B)
    hop = max(1, B // 4)
    grid_dt = 0.05
    t_all = np.arange(n) / sr
    out = y.astype(np.float64).copy()
    used = set()
    for ch in range(y.shape[0]):
        x = y[ch].astype(np.float64)
        xd = resample_poly(x, up, dn) if up != dn else x
        nd_ = xd.size
        td = np.arange(nd_) / fs
        starts = np.arange(0, max(1, nd_ - B + 1), hop)
        tb = (starts + B / 2) / fs
        grid = np.arange(0, nd_ / fs + grid_dt, grid_dt)
        hum = np.zeros(n)
        for h in harms:
            f = base * h
            bb = xd * np.exp(-2j * np.pi * f * td)

            def dem(d):
                z = bb if d == 0 else bb * np.exp(-2j * np.pi * d * td)
                c = fftconvolve(z, win[::-1], mode="valid")
                return 2 * c[starts] / win.sum()

            C = dem(0)
            nb = np.mean([np.abs(dem(d)) ** 2 for d in (-24, -18, -13, 13, 18, 24) if f + d > 5], axis=0)
            w = 1.0 / (nb + np.percentile(nb, 5) + 1e-16)
            est_g = np.zeros(grid.size, complex)
            for _ in range(iters):
                est_g = _ksmooth(grid, tb, C, w, sigma)
                est_b = np.interp(tb, grid, est_g.real) + 1j * np.interp(tb, grid, est_g.imag)
                r = np.abs(C - est_b) ** 2
                w = w / (1 + r / (4 * (np.median(r) + 1e-20)))
            if min_stab > 0 and _stability(est_g, grid_dt) < min_stab:
                continue
            used.add(h)
            ci = np.interp(t_all, grid, est_g.real) + 1j * np.interp(t_all, grid, est_g.imag)
            hum += np.real(ci * np.exp(2j * np.pi * f * t_all))
        out[ch] = x - hum
    out = out.astype(np.float32)
    return (out, sorted(used)) if info else out


def _stability(est, dt, win=20.0):
    m = max(2, int(win / dt))
    if est.size <= m:
        m = est.size
    vals = []
    for i in range(0, est.size - m + 1, max(1, m // 2)):
        seg = est[i:i + m]
        ph = np.angle((seg[1:] * np.conj(seg[:-1])).sum())
        seg = seg * np.exp(-1j * ph * np.arange(seg.size))
        vals.append(np.abs(seg.sum()) / (np.abs(seg).sum() + 1e-20))
    return float(np.median(vals)) if vals else 0.0


def _ksmooth(grid, tb, C, w, sigma):
    out = np.zeros(grid.size, complex)
    step = 2000
    for i in range(0, grid.size, step):
        g = grid[i:i + step]
        lo, hi = np.searchsorted(tb, g[0] - 4 * sigma), np.searchsorted(tb, g[-1] + 4 * sigma)
        K = np.exp(-0.5 * ((g[:, None] - tb[None, lo:hi]) / sigma) ** 2) * w[None, lo:hi]
        out[i:i + step] = (K * C[None, lo:hi]).sum(1) / (K.sum(1) + 1e-30)
    return out


def _decim(x, sr, top):
    from scipy.signal import resample_poly

    fs = int(min(sr, max(1000, 2 ** int(np.ceil(np.log2(2.4 * top))))))
    g = np.gcd(int(sr), fs)
    up, dn = fs // g, int(sr) // g
    return (resample_poly(x.astype(np.float64), up, dn) if up != dn else x.astype(np.float64)), fs


def refine_hum(x, sr, base, harms, max_s=240.0):
    xd, fs = _decim(x, sr, base * max(harms) + 60)
    xd = xd[: int(fs * max_s)]
    n = xd.size
    if n < fs * 2:
        return base
    nfft = 1 << int(np.ceil(np.log2(max(n, fs / 0.004))))
    P = np.abs(np.fft.rfft(xd * np.hanning(n), nfft)) ** 2
    df = fs / nfft
    best, bf = -1.0, base
    norm = {}
    for h in harms:
        i0, i1 = int((h * (base - 6)) / df), int((h * (base + 6)) / df)
        norm[h] = np.median(P[max(0, i0):i1]) + 1e-30
    for f in np.arange(base - 0.3, base + 0.3001, 0.002):
        sc = 0.0
        for h in harms:
            k = h * f / df
            j = int(k)
            if j + 1 >= P.size:
                continue
            sc += np.log((P[j] * (1 - (k - j)) + P[j + 1] * (k - j)) / norm[h])
        if sc > best:
            best, bf = sc, f
    return float(bf)


def a_dehum(y, sr, p, ctx):
    base = p.get("base", "auto")
    if base == "auto":
        base = (ctx or {}).get("hum_base") or _guess_hum(y, sr)
    base = float(base)
    harm = int(p.get("harm", 8))
    present = sorted(_hum_present(y, sr, base, harm)) if not p.get("all") else list(range(1, harm + 1))
    present = [h for h in present if base * h < sr / 2 - 200]
    if not present:
        if ctx is not None:
            ctx["fixed"] = 0
        return y
    mono = dsp.mono(y)
    fb = refine_hum(mono, sr, base, present[:4] if len(present) > 1 else present)
    if ctx is not None:
        ctx["fixed"] = len(present)
    if p.get("mode", "subtract") == "notch":
        bw = float(p.get("bw", 1.2))
        out = y.astype(np.float64)
        for h in present:
            b, a = ss.iirnotch(fb * h, fb * h / bw, sr)
            out = ss.filtfilt(b, a, out, axis=1, padtype="even", padlen=min(out.shape[1] - 1, int(sr * 0.5)))
        return out.astype(np.float32)
    if ctx is not None:
        ctx["hum_hz"] = round(fb, 3)
    out, used = hum_subtract(y, sr, fb, present, min_stab=0.0 if p.get("all") else 0.6, info=True)
    if ctx is not None:
        ctx["fixed"] = len(used)
    return out


def _hum_present(y, sr, base, harm):
    nf = 8192 if sr <= 48000 else 16384
    import librosa

    S = np.abs(librosa.stft(dsp.mono(y), n_fft=nf, hop_length=nf // 4, center=False)) ** 2
    if S.shape[1] < 3:
        return set(range(1, harm + 1))
    Pd = dsp.pdb(np.percentile(S, 10, axis=1))
    df = sr / nf
    out = set()
    for h in range(1, harm + 1):
        i = int(round(base * h / df))
        if i + int(25 / df) >= Pd.size:
            break
        pk = Pd[i - 1:i + 2].max()
        nb = np.r_[Pd[i - int(22 / df) - 1:i - 2], Pd[i + 3:i + int(22 / df) + 2]]
        if pk - np.median(nb) > 6:
            out.add(h)
    return out


def _guess_hum(y, sr):
    a, b = _hum_present(y, sr, 50.0, 8), _hum_present(y, sr, 60.0, 8)
    return 60.0 if len(b) > len(a) else 50.0


def a_deess(y, sr, p, ctx):
    nf, hop = 1024, 256
    lo, hi = float(p.get("lo", 5000)), float(p.get("hi", 10000))
    thr, mx = float(p.get("thr", -12)), float(p.get("max", 10))
    f = _hz_bins(sr, nf)
    band = (f >= lo) & (f <= min(hi, sr / 2))
    out = []
    Xs = [_stft(y[ch], nf, hop) for ch in range(y.shape[0])]
    Pw = sum(np.abs(X) ** 2 for X in Xs)
    r = dsp.pdb(Pw[band].sum(axis=0)) - dsp.pdb(Pw.sum(axis=0))
    gr = -np.clip((r - thr) * 1.5, 0, mx)
    gr = nd.uniform_filter1d(nd.minimum_filter1d(gr, 3), 3)
    g = 10 ** (gr / 20)
    for X in Xs:
        X = X.copy()
        X[band] *= g[None, :]
        out.append(_istft(X, y.shape[1], hop))
    return np.stack(out)


def wpe_dereverb(y, sr, taps=16, delay=2, iters=3, nf=2048, hop=512, amount=1.0, f_lo=60.0, joint=True, cancel=None):
    import librosa

    C, n = y.shape
    X = np.stack([librosa.stft(y[c].astype(np.float64), n_fft=nf, hop_length=hop) for c in range(C)])
    F, T = X.shape[1], X.shape[2]
    f = np.fft.rfftfreq(nf, 1 / sr)
    D = X.copy()
    groups = [list(range(C))] if joint else [[c] for c in range(C)]
    for k in range(F):
        if f[k] < f_lo:
            continue
        if cancel and k % 64 == 0 and cancel():
            raise RuntimeError("Скасовано.")
        for grp in groups:
            x = X[grp, k, :]
            M = len(grp)
            Kd = taps * M
            Xt = np.zeros((Kd, T), complex)
            for d in range(taps):
                s_ = delay + d
                if s_ < T:
                    Xt[d * M:(d + 1) * M, s_:] = x[:, :T - s_]
            d_ = x.copy()
            for _ in range(iters):
                lam = np.mean(np.abs(d_) ** 2, axis=0)
                lam = np.maximum(lam, 1e-3 * lam.max() + 1e-14)
                W = Xt / lam
                Rm = W @ Xt.conj().T
                Pm = W @ x.conj().T
                reg = 1e-6 * np.trace(Rm).real / Kd + 1e-14
                G = np.linalg.solve(Rm + reg * np.eye(Kd), Pm)
                d_ = x - G.conj().T @ Xt
            D[grp, k, :] = x - amount * (x - d_)
    return np.stack([librosa.istft(D[c], hop_length=hop, length=n) for c in range(C)]).astype(np.float32)


def a_dereverb(y, sr, p, ctx):
    t60 = float(p.get("t60", 1.2))
    amt = float(p.get("amount", 0.6))
    if p.get("method") == "neural":
        return _neural("dereverb", y, sr, min(1.0, amt / 0.6))
    if p.get("method", "wpe") == "wpe":
        taps = int(np.clip(round(10 + 6 * t60), 12, 32))
        return wpe_dereverb(y, sr, taps=taps, amount=min(1.0, amt / 0.6), joint=y.shape[0] <= 2)
    nf, hop = 1024, 256
    floor = 10 ** (-float(p.get("floor", 14)) / 20)
    Td = int(0.05 * sr / hop) + 1
    delta = 3 * np.log(10) / t60
    k = np.exp(-2 * delta * Td * hop / sr)
    out = []
    for ch in range(y.shape[0]):
        X = _stft(y[ch], nf, hop)
        Pw = np.abs(X) ** 2
        Ps = nd.uniform_filter1d(Pw, 3, axis=1)
        late = np.zeros_like(Pw)
        late[:, Td:] = k * Ps[:, :-Td]
        g = np.maximum(1 - amt * late / (Pw + 1e-12), floor ** 2)
        g = np.sqrt(g)
        g = nd.uniform_filter1d(g, 3, axis=1)
        out.append(_istft(X * g, y.shape[1], hop))
    return np.stack(out)


def a_resonance(y, sr, p, ctx):
    nf, hop = 4096, 1024
    fc, w = float(p.get("freq", 3000)), float(p.get("width", 0.12))
    thr, mx = float(p.get("thr", 8)), float(p.get("max", 9))
    f = _hz_bins(sr, nf)
    band = (f >= fc * 2 ** (-w / 2)) & (f <= fc * 2 ** (w / 2))
    if not band.any():
        return y
    out = []
    for ch in range(y.shape[0]):
        X = _stft(y[ch], nf, hop)
        Sd = dsp.db(np.abs(X))
        sm = nd.median_filter(Sd, size=(61, 1))
        excess = Sd - sm - thr
        gr = -np.clip(excess, 0, mx)
        gr[~band] = 0
        gr = nd.uniform_filter1d(gr, 5, axis=1)
        out.append(_istft(X * 10 ** (gr / 20), y.shape[1], hop))
    return np.stack(out)


def a_dyneq(y, sr, p, ctx):
    nf, hop = 2048, 512
    fc, w = float(p.get("freq", 2500)), float(p.get("width", 0.8))
    thr, ratio, mx = float(p.get("thr", -30)), max(1.0, float(p.get("ratio", 3))), float(p.get("max", 8))
    f = _hz_bins(sr, nf)
    oc = np.log2(np.maximum(f, 1) / fc)
    wgt = np.exp(-0.5 * (oc / (w / 2.355)) ** 2)
    Xs = [_stft(y[ch], nf, hop) for ch in range(y.shape[0])]
    Pw = sum(np.abs(X) ** 2 for X in Xs) / len(Xs)
    lvl = dsp.pdb((Pw * wgt[:, None]).sum(axis=0) * 2 / (nf * (np.hanning(nf) ** 2).sum() / nf) / nf)
    over = lvl - thr
    gr = -np.clip(over * (1 - 1 / ratio), 0, mx)
    gr = nd.uniform_filter1d(gr, 5)
    G = 10 ** (gr[None, :] * wgt[:, None] / 20)
    return np.stack([_istft(X * G, y.shape[1], hop) for X in Xs])


def _env(x, att, rel, sr):
    a = np.exp(-1 / (att * sr))
    r = np.exp(-1 / (rel * sr))
    out = np.empty_like(x)
    v = 0.0
    for i, s in enumerate(x):
        c = a if s > v else r
        v = c * v + (1 - c) * s
        out[i] = v
    return out


def a_transient(y, sr, p, ctx):
    att, sus = float(p.get("attack", 4)), float(p.get("sustain", 0))
    k = max(1, sr // 2000)
    m = np.abs(dsp.mono(y))
    n = m.size // k
    d = m[: n * k].reshape(n, k).max(axis=1)
    srd = sr / k
    fast = ss.lfilter([1 - np.exp(-1 / (0.001 * srd))], [1, -np.exp(-1 / (0.001 * srd))], d)
    slow = ss.lfilter([1 - np.exp(-1 / (0.03 * srd))], [1, -np.exp(-1 / (0.03 * srd))], d)
    tr = np.clip((fast - slow) / (slow + 1e-6), 0, 1)
    sust = np.clip((slow - fast) / (slow + 1e-6), 0, 1)
    gdb = att * tr + sus * sust
    gdb = np.interp(np.arange(y.shape[1]), np.arange(n) * k + k / 2, gdb)
    g = 10 ** (gdb / 20)
    if p.get("hf"):
        sos = ss.butter(2, 1500, "highpass", fs=sr, output="sos")
        hi = ss.sosfiltfilt(sos, y, axis=1)
        return (y + hi * (g - 1)).astype(np.float32)
    return (y * g).astype(np.float32)


def _inside(X, Y, poly):
    res = np.zeros(X.shape, bool)
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if y1 == y2:
            continue
        cond = (Y >= min(y1, y2)) & (Y < max(y1, y2))
        xi = x1 + (Y - y1) * (x2 - x1) / (y2 - y1)
        res ^= cond & (X < xi)
    return res


def _mask_from_sel(sel, sr, nf, hop, nframes, t_off=0.0, soft=0.5):
    f = _hz_bins(sr, nf)
    t = np.arange(nframes) * hop / sr + t_off
    M = np.zeros((f.size, nframes), np.float32)
    if not sel:
        return M + 1
    poly = sel.get("poly")
    if poly and len(poly) >= 3:
        tt, ff = np.meshgrid(t, np.log2(np.maximum(f, 10)))
        M = _inside(tt, ff, [(pt[0], np.log2(max(pt[1], 10))) for pt in poly]).astype(np.float32)
    elif sel.get("brush"):
        tt, ff = np.meshgrid(t, f)
        lf = np.log2(np.maximum(ff, 10))
        for bt, bf, br in sel["brush"]:
            rt, rf = br[0], br[1]
            M = np.maximum(M, (((tt - bt) / max(rt, 1e-3)) ** 2 + ((lf - np.log2(max(bf, 10))) / max(rf, 1e-3)) ** 2 <= 1).astype(np.float32))
    else:
        t0, t1 = sel.get("t0", t[0]), sel.get("t1", t[-1] + 1)
        flo, fhi = sel.get("f_lo") or 0, sel.get("f_hi") or sr / 2
        M = ((t[None, :] >= t0) & (t[None, :] <= t1) & (f[:, None] >= flo) & (f[:, None] <= fhi)).astype(np.float32)
    if soft > 0:
        M = nd.gaussian_filter(M, sigma=(1 + 4 * soft, 1 + 3 * soft))
    return np.clip(M, 0, 1)


def a_specatten(y, sr, p, ctx):
    nf, hop = 2048, 256
    sel = (ctx or {}).get("sel")
    g = 10 ** (float(p.get("gain", -18)) / 20)
    t_off = (ctx or {}).get("t_off", 0.0)
    out = []
    for ch in range(y.shape[0]):
        X = _stft(y[ch], nf, hop)
        M = _mask_from_sel(sel, sr, nf, hop, X.shape[1], t_off, float(p.get("soft", 0.5)))
        out.append(_istft(X * (1 - M * (1 - g)), y.shape[1], hop))
    return np.stack(out)


def a_specinterp(y, sr, p, ctx):
    nf, hop = 2048, 256
    sel = (ctx or {}).get("sel") or {}
    t_off = (ctx or {}).get("t_off", 0.0)
    blend = float(p.get("blend", 1.0))
    out = []
    for ch in range(y.shape[0]):
        X = _stft(y[ch], nf, hop)
        M = _mask_from_sel(sel, sr, nf, hop, X.shape[1], t_off, 0.0)
        Ms = nd.gaussian_filter(M, sigma=(1.5, 1.5))
        mag, ph = np.abs(X), np.angle(X)
        new = mag.copy()
        for k in np.flatnonzero(M.any(axis=1)):
            row = M[k] > 0.5
            if not row.any():
                continue
            good = ~row
            if good.sum() < 2:
                continue
            idx = np.arange(row.size)
            new[k, row] = np.interp(idx[row], idx[good], mag[k, good])
        new = np.minimum(new, mag) if p.get("only_reduce", True) else new
        mixm = Ms * blend
        out.append(_istft((mag * (1 - mixm) + new * mixm) * np.exp(1j * ph), y.shape[1], hop))
    return np.stack(out)


def a_bwext(y, sr, p, ctx):
    nf, hop = 2048, 512
    cut = float(p.get("cutoff", (ctx or {}).get("cutoff") or 16000))
    if cut >= sr / 2 - 300:
        return y
    if p.get("method", "adaptive") == "simple":
        return _bwext_simple(y, sr, cut, p)
    lvl_db = float(p.get("amount", 0))
    extra = float(p.get("slope", 0))
    f = _hz_bins(sr, nf)
    ci = int(np.searchsorted(f, cut))
    lo_fit = int(np.searchsorted(f, cut * 0.5))
    hi_fit = max(lo_fit + 4, int(np.searchsorted(f, cut * 0.97)))
    span = ci - lo_fit
    lf = np.log2(np.maximum(f, 1.0) / cut)
    out = []
    for ch in range(y.shape[0]):
        X = _stft(y[ch], nf, hop)
        mag = np.abs(X)
        sm = nd.uniform_filter1d(mag, 9, axis=0) + 1e-12
        ldb = 20 * np.log10(sm[lo_fit:hi_fit])
        xs = lf[lo_fit:hi_fit]
        xm = xs.mean()
        slope = ((xs - xm)[:, None] * (ldb - ldb.mean(axis=0))).sum(0) / (((xs - xm) ** 2).sum() + 1e-12)
        slope = nd.median_filter(np.clip(slope, -30.0, -3.0), 15)
        top0 = int(np.searchsorted(f, cut * 0.88))
        lvl = 20 * np.log10(sm[top0:hi_fit].mean(axis=0) + 1e-12) + slope * (lf[top0:hi_fit].mean())* -1
        band = ldb.mean(axis=0)
        active = (band > band.max() - 60).astype(float)
        active = nd.uniform_filter1d(active, 3)
        new = np.zeros_like(X)
        env_src = sm[lo_fit:ci]
        white = mag[lo_fit:ci] / env_src
        ph = np.angle(X[lo_fit:ci])
        for k in range(ci, f.size):
            j = (k - ci) % max(1, span)
            e_db = lvl + (slope - extra) * lf[k] + lvl_db
            g = 10 ** (e_db / 20) * active
            new[k] = white[j] * g * np.exp(1j * ph[j])
        ramp = np.clip((np.arange(f.size) - ci + 1) / 4.0, 0, 1)[:, None]
        Y = X.copy()
        Y[ci:] = X[ci:] * (1 - ramp[ci:]) + new[ci:] * ramp[ci:]
        out.append(_istft(Y, y.shape[1], hop))
    return np.stack(out)


def _bwext_simple(y, sr, cut, p):
    nf, hop = 2048, 512
    lvl = 10 ** (float(p.get("amount", -6)) / 20)
    slope = float(p.get("slope", 6))
    f = _hz_bins(sr, nf)
    ci = int(np.searchsorted(f, cut))
    src_lo = int(np.searchsorted(f, cut / 2))
    out = []
    for ch in range(y.shape[0]):
        X = _stft(y[ch], nf, hop)
        mag, ph = np.abs(X), np.angle(X)
        ref = mag[max(src_lo, ci - 40):ci].mean(axis=0) + 1e-12
        new = np.zeros_like(X)
        span = ci - src_lo
        for k in range(ci, f.size):
            s_ = src_lo + (k - ci) % max(1, span)
            octs = np.log2(f[k] / cut)
            g = lvl * 10 ** (-slope * octs / 20)
            sc = mag[s_] / (mag[src_lo:ci].mean(axis=0) + 1e-12)
            new[k] = ref * sc * g * np.exp(1j * ph[s_])
        out.append(_istft(X + new, y.shape[1], hop))
    return np.stack(out)


def a_lowpass(y, sr, p, ctx):
    f = min(float(p.get("freq", 19000)), sr / 2 - 100)
    sos = ss.butter(8, f, "lowpass", fs=sr, output="sos")
    return ss.sosfiltfilt(sos, y, axis=1).astype(np.float32)


def a_tplimit(y, sr, p, ctx):
    ceil = 10 ** (float(p.get("ceiling", -1.0)) / 20)
    rel = float(p.get("release", 80)) / 1000
    up = 4
    pk = np.zeros(y.shape[1])
    for ch in range(y.shape[0]):
        u = np.abs(ss.resample_poly(y[ch], up, 1))
        n = y.shape[1]
        u = u[: n * up].reshape(n, up).max(axis=1) if u.size >= n * up else np.pad(u, (0, n * up - u.size)).reshape(n, up).max(axis=1)
        pk = np.maximum(pk, u)
    need = np.minimum(1.0, ceil / np.maximum(pk, 1e-9))
    la = max(1, int(0.0015 * sr))
    g = nd.minimum_filter1d(need, 2 * la + 1)
    g = nd.uniform_filter1d(g, la)
    g = np.minimum(g, need)
    r = np.exp(-1 / (rel * sr))
    out = np.empty_like(g)
    v = 1.0
    for i in range(g.size):
        v = g[i] if g[i] < v else r * v + (1 - r) * g[i]
        out[i] = v
    y2 = (y * out[None, :]).astype(np.float32)
    tp = dsp.true_peak(y2, sr)["max_dbtp"]
    if tp > float(p.get("ceiling", -1.0)) + 0.05:
        y2 *= 10 ** ((float(p.get("ceiling", -1.0)) - tp) / 20)
    return y2


def a_debleed(y, sr, p, ctx):
    mode = p.get("mode", "ref")
    amt = float(p.get("amount", 0.7))
    if mode == "neural":
        from ..separation import separate

        kind = (ctx or {}).get("kind", "other")
        parts, msr = separate(y, sr, "4fast")
        key = {"vocals": "vocals", "backing": "vocals", "drums": "drums", "percussion": "drums", "bass": "bass"}.get(kind, "other")
        v = parts[key]
        if msr != sr:
            import librosa

            v = librosa.resample(v, orig_sr=msr, target_sr=sr, axis=-1)
        v = v[: y.shape[0], : y.shape[1]]
        if v.shape[1] < y.shape[1]:
            v = np.pad(v, ((0, 0), (0, y.shape[1] - v.shape[1])))
        return (v * amt + y * (1 - amt)).astype(np.float32)
    ref = (ctx or {}).get("ref_y")
    if ref is None:
        raise ValueError("Виберіть доріжку-джерело, з якої протікає звук.")
    nf, hop = 2048, 512
    r = np.atleast_2d(ref)
    rm = dsp.mono(r)[: y.shape[1]]
    if rm.size < y.shape[1]:
        rm = np.pad(rm, (0, y.shape[1] - rm.size))
    R = np.abs(_stft(rm, nf, hop)) ** 2
    out = []
    for ch in range(y.shape[0]):
        X = _stft(y[ch], nf, hop)
        Pw = np.abs(X) ** 2
        alpha = np.median(Pw / (R + 1e-12), axis=1, keepdims=True)
        alpha = np.minimum(alpha, 1.0)
        Bl = alpha * R
        g = np.maximum(Pw - 2.5 * amt * Bl, 0) / (Pw + 1e-12)
        g = np.sqrt(np.maximum(g, 10 ** (-24 / 10)))
        g = nd.uniform_filter(g, size=(3, 3))
        out.append(_istft(X * g, y.shape[1], hop))
    return np.stack(out)


def a_neuralvocal(y, sr, p, ctx):
    from ..processing import denoise_neural

    out, st = denoise_neural(y, sr, float(p.get("keep", 0.05)))
    return out


FUNCS = {k: globals()["a_" + k] for k in ALGOS}


def blend_region(orig, proc, sr, sel, t_off=0.0, fade=0.01):
    if not sel:
        return proc
    flo, fhi = sel.get("f_lo"), sel.get("f_hi")
    freq_limited = sel.get("poly") or sel.get("brush") or ((flo or 0) > 1 or (fhi or sr / 2) < sr / 2 - 1)
    n = orig.shape[1]
    if freq_limited:
        nf, hop = 2048, 256
        out = []
        for ch in range(orig.shape[0]):
            Xo, Xp = _stft(orig[ch], nf, hop), _stft(proc[ch], nf, hop)
            M = _mask_from_sel(sel, sr, nf, hop, Xo.shape[1], t_off, 0.35)
            out.append(_istft(Xo + M * (Xp - Xo), n, hop))
        return np.stack(out)
    a = int(max(0.0, sel.get("t0", 0) - t_off) * sr)
    b = int(min(n / sr, sel.get("t1", n / sr) - t_off) * sr)
    w = np.zeros(n, np.float32)
    w[a:b] = 1
    fl = max(1, int(fade * sr))
    if a > 0:
        a0 = max(0, a - fl)
        w[a0:a] = np.linspace(0, 1, a - a0 + 2, dtype=np.float32)[1:-1]
    if b < n:
        b1 = min(n, b + fl)
        w[b:b1] = np.linspace(1, 0, b1 - b + 2, dtype=np.float32)[1:-1]
    return (orig * (1 - w) + proc * w).astype(np.float32)


def run(algo, y, sr, params, sel=None, ctx=None, cancel=None):
    if algo not in FUNCS:
        raise ValueError("Невідомий алгоритм.")
    ctx = dict(ctx or {})
    y = np.atleast_2d(y).astype(np.float32)
    n = y.shape[1]
    if sel and (sel.get("t0") is not None or sel.get("poly") or sel.get("brush")):
        t0 = sel.get("t0")
        t1 = sel.get("t1")
        if sel.get("poly"):
            t0, t1 = min(p_[0] for p_ in sel["poly"]), max(p_[0] for p_ in sel["poly"])
        if sel.get("brush"):
            t0 = min(b[0] - b[2][0] for b in sel["brush"])
            t1 = max(b[0] + b[2][0] for b in sel["brush"])
        margin = 1.0 if algo in ("denoise", "dehiss", "dither", "dereverb", "bwext", "debleed", "neuralvocal") else 0.25
        a = max(0, int((t0 - margin) * sr))
        b = min(n, int((t1 + margin) * sr))
        seg = y[:, a:b]
        ctx["sel"] = sel
        ctx["t_off"] = a / sr
        if "ref_y" in ctx and ctx["ref_y"] is not None:
            ctx["ref_y"] = np.atleast_2d(ctx["ref_y"])[:, a:b]
        proc = FUNCS[algo](seg, sr, params, ctx)
        proc = np.atleast_2d(proc)[:, : seg.shape[1]]
        if algo not in ("specatten", "specinterp"):
            proc = blend_region(seg, proc, sr, sel, a / sr)
        out = y.copy()
        out[:, a:b] = proc
        return out, ctx
    proc = FUNCS[algo](y, sr, params, ctx)
    return np.atleast_2d(proc)[:, :n].astype(np.float32), ctx


def public_list():
    return [{k: v[k] for k in ("id", "name", "group", "desc", "params") if k in v} | {"experimental": bool(v.get("experimental"))} for v in ALGOS.values()]
