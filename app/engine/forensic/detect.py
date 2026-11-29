from __future__ import annotations

import time

import numpy as np
import scipy.ndimage as nd
import scipy.signal as ss

from . import dsp

VERSION = "1.0"


class Cancelled(Exception):
    pass


CERT = {"confirmed": "Підтверджений технічний дефект", "probable": "Ймовірна акустична аномалія", "hypothesis": "Непідтверджене припущення"}
SEV = {1: "низька", 2: "середня", 3: "висока", 4: "критична"}
VOCAL = {"vocals", "backing"}
PERC = {"drums", "percussion"}
TONAL_LEAD = {"vocals", "backing", "brass", "woodwinds"}

T = {
    "clipping": ("Цифрове перевантаження (кліпінг)", "Цифрові перевантаження", "Сигнал перевищив максимальний рівень і був «зрізаний» — верхівки хвилі стали пласкими.",
                 "Занадто гучне зведення або мастеринг, перевантаження під час генерації чи конвертації.", "Хрипіння й жорсткість на гучних місцях, нові гармоніки по всьому спектру.",
                 "declip", "Відновлення верхівок може трохи змінити гучність; після нього треба лишити запас за рівнем."),
    "true_peak": ("Перевищення справжнього піку", "Цифрові перевантаження", "Між відліками хвиля піднімається вище 0 dBFS: окремі семпли ще «в межах», але аналогова форма вже перевищує максимум.",
                  "Лімітер без контролю справжнього піку, гучний мастеринг.", "Спотворення при відтворенні та після стиснення в MP3/AAC на стрімінгу.",
                  "tplimit", "Лімітер знижує гучність коротких піків на частки децибела."),
    "click": ("Імпульсне клацання", "Імпульсні дефекти", "Дуже короткий (до 2–3 мс) різкий сплеск, якого немає в сусідньому звуці.",
              "Помилки склеювання, цифрові збої, артефакти обробки або генерації.", "Помітні «цокання», особливо в тихих місцях.",
              "declick", "Інтерполяція кількох мілісекунд; на дуже гострих ударах може трохи пом'якшити атаку."),
    "pop": ("Хлопок", "Імпульсні дефекти", "Короткий (до 20 мс) поштовх, частіше з низькочастотною складовою.",
            "Різкий початок/кінець фрагмента без фейду, вибухові приголосні, збої.", "Глухий «бум» чи «тук», що не належить музиці.",
            "depop", "Відновлення довшого фрагмента може трохи змінити тембр у цьому місці."),
    "crackle": ("Тріск", "Імпульсні дефекти", "Густа низка дрібних клацань, що звучить як тріск.",
                "Цифрові помилки, пошкоджений файл, вініл, збої обробки.", "Постійне «потріскування» поверх звуку.",
                "decrackle", "На інструментах з багатим шумовим вмістом (тарілки) може приглушити частину деталей."),
    "dropout": ("Випадіння звуку", "Імпульсні дефекти", "Звук раптово зникає на частку секунди посеред музики.",
                "Втрата даних, збій запису, помилка декодування чи монтажу.", "Помітна «дірка» у звуці.",
                "dropfill", "Заповнення довгого випадіння є наближенням, а не відновленням оригіналу."),
    "discontinuity": ("Різкий розрив сигналу", "Імпульсні дефекти", "Хвиля стрибком змінює рівень між сусідніми семплами, ніби два шматки склеєні без переходу.",
                      "Монтаж без фейду, склейка фрагментів, збій буфера.", "Клацання або короткий удар у місці склейки.",
                      "declick", "Згладжування кількох мілісекунд у місці розриву."),
    "dc_offset": ("Зміщення нуля (DC)", "Сигнал", "Уся хвиля зсунута вгору або вниз від нуля.",
                  "Несправний перетворювач, помилка обробки.", "Зменшує запас за рівнем і може давати клацання на початку й кінці.",
                  "dc", "Практично без побічних ефектів."),
    "hum": ("Електричний гул", "Шум і фон", "Постійний тон 50 або 60 Гц та його гармоніки протягом усього фрагмента.",
            "Наводки від мережі, заземлення, кабелів або підсилювача.", "Низьке гудіння, особливо чутне в паузах.",
            "dehum", "Вузькі вирізи на частотах гулу можуть зачепити ноти, що збігаються з ними."),
    "hiss": ("Шипіння", "Шум і фон", "Рівномірний високочастотний шум («ш-ш-ш»), чутний у тихих місцях.",
             "Шум запису, підсилення тихого сигналу, стиснення, генерація.", "Знижує чистоту та «повітря» звуку.",
             "dehiss", "Сильне очищення може приглушити високі частоти й «повітря»."),
    "noise": ("Фоновий шум", "Шум і фон", "Широкосмуговий шум у паузах, де музики немає.",
              "Фон кімнати, техніка, шум попередньої обробки або розділення на стеми.", "Звук «брудніший», паузи не тихі.",
              "denoise", "При надмірній силі можливі «булькання» й втрата тихих деталей."),
    "bandwidth": ("Обмежена смуга частот", "Кодек і формат", "Вище певної частоти звуку практично немає, причому спад різкий, як у кодеків із втратами.",
                  "Стиснення в MP3/AAC/OGG, генерація з обмеженою смугою, повторне перекодування.", "Звук менш прозорий, бракує «повітря».",
                  "bwext", "Розширення смуги створює нові, приблизні високі частоти — це не відновлення втраченого оригіналу."),
    "spectral_holes": ("Спектральні дірки", "Кодек і формат", "У спектрі на високих частотах з'являються короткі «провали» між сусідніми ділянками енергії.",
                       "Стиснення з низьким бітрейтом, агресивне шумоподавлення, генерація.", "«Металеве», «бульбашкове» звучання верхів.",
                       "specinterp", "Інтерполяція заповнює провали наближеними значеннями."),
    "pre_echo": ("Переддзвін (pre-echo)", "Кодек і формат", "Перед різким ударом з'являється тихий шум, який наростає до самого удару.",
                 "Кодеки з перетворенням (MP3/AAC) на гострих атаках.", "Атаки ударних менш чіткі, «смазані» спереду.",
                 "transient", "Підсилення атак може підкреслити інші дефекти."),
    "phase": ("Протифаза каналів", "Стерео й фаза", "Лівий і правий канали тут працюють у протифазі: при зведенні в моно звук слабшає або зникає.",
              "Надмірне розширення стерео, помилка полярності, обробка фазовими ефектами.", "У моно (телефон, колонка) частина звуку пропадає.",
              "phasefix", "Звуження стерео робить звук вужчим."),
    "polarity": ("Інвертована полярність каналу", "Стерео й фаза", "Один канал майже точно повторює інший з протилежним знаком.",
                 "Помилка кабелю, обробки або експорту.", "У моно звук майже повністю зникає.",
                 "phasefix", "Виправлення полярності без побічних ефектів, якщо діагноз правильний."),
    "lf_phase": ("Розфазований бас", "Стерео й фаза", "На низьких частотах лівий і правий канали погано збігаються.",
                 "Стерео-ефекти на басі, широкі пади, помилки запису.", "Бас слабшає в моно й на клубній системі.",
                 "monobass", "Бас стає моно — для більшості музики це норма."),
    "imbalance": ("Дисбаланс каналів", "Стерео й фаза", "Один канал помітно гучніший за інший.",
                  "Помилка панорами, несправний канал, нерівний запис.", "Звук зміщено вбік.",
                  "balance", "Вирівнювання змінює задуману панораму, якщо зміщення навмисне."),
    "sibilance": ("Надмірна шиплячість", "Тон і висота", "Звуки «с», «ш», «ц» різкі й надто гучні.",
                  "Яскравий мікрофон, надмірне підсилення верхів, обробка голосу.", "Неприємна різкість, швидка втома слуху.",
                  "deess", "Сильний деесер робить дикцію шепелявою."),
    "resonance": ("Металевий резонанс", "Тон і висота", "Вузька частота постійно виділяється, хоча ноти й акорди змінюються.",
                  "Резонанс приміщення чи інструмента, різкий еквалайзер, артефакти генерації або кодека.", "Дзвінкий, «металевий» призвук.",
                  "resonance", "Вузьке придушення може трохи змінити тембр інструмента на цій частоті."),
    "compression": ("Надмірна компресія", "Динаміка", "Різниця між гучними й тихими місцями майже відсутня, піки притиснуті до гучності.",
                    "Агресивний мастеринг, багатоетапна компресія.", "Втомлює слух, бракує «дихання» й удару. Для деяких жанрів це норма.",
                    "transient", "Відновлення атак лише частково повертає динаміку; втрачене стисканням не відновлюється повністю."),
    "limiting": ("Жорстке лімітування", "Динаміка", "Багато піків лежать на одному рівні — ознака роботи лімітера на межі.",
                 "Гучний мастеринг.", "Пласка, «здавлена» звучність, можливі спотворення.",
                 "transient", "Те саме, що для компресії."),
    "pumping": ("Помпування гучності", "Динаміка", "Після кожного удару бочки гучність решти звуку помітно провалюється й наростає.",
                "Компресор на мікс-шині або навмисний сайдчейн.", "Може бути художнім ефектом, але інколи заважає.",
                None, "Автоматичного виправлення немає; найкраще — переробити зведення."),
    "reverb": ("Надмірна реверберація", "Простір", "Звук довго затухає після кожної ноти, деталі тонуть у відлунні.",
               "Сильний ревербератор, гулке приміщення, генерація.", "Каламутність, нечіткі атаки й слова.",
               "dereverb", "Придушення відлуння може дати «сухий», трохи штучний призвук."),
    "warble": ("Тремтіння висоти (warble)", "Тон і висота", "Висота ноти швидко й нерівномірно «тремтить» — не як природне вібрато.",
               "Артефакти автотюну, розтягування, генерації чи кодека.", "Неприродний, «плаваючий» звук.",
               None, "Автоматичного виправлення немає: допоможе редактор висоти голосу в основному вікні."),
    "pitch_instability": ("Нестабільна висота", "Тон і висота", "Висота витриманої ноти «пливе» без регулярного вібрато.",
                          "Неточне виконання, артефакти обробки чи генерації.", "Фальш, нечистий тон.",
                          None, "Виправлення — редактором висоти голосу в основному вікні."),
    "robotic": ("Механічно рівна висота", "Тон і висота", "Висота всередині нот абсолютно рівна, а переходи між нотами миттєві — як у жорсткого автотюну.",
                "Жорстке налаштування висоти (часто навмисне), синтез голосу.", "Звук «роботизований». Це може бути задуманий ефект.",
                None, "Автоматичного виправлення немає."),
    "spectral_jump": ("Різка зміна тембру без атаки", "Спектральні дефекти", "Спектр раптово змінюється між сусідніми кадрами, хоча нового удару чи ноти немає.",
                      "Склейки, перемикання обробки, артефакти генерації.", "Помітний «шов» у звуці.",
                      "specinterp", "Згладжування в часі може трохи розмити це місце."),
    "transient_smear": ("Розмиті атаки", "Динаміка", "Удари наростають повільніше, ніж зазвичай для цього інструмента.",
                        "Кодеки, розділення на стеми, надмірне згладжування.", "Барабани звучать м'яко, без чіткого удару.",
                        "transient", "Підсилення атак може підкреслити шум."),
    "aliasing": ("Тональні складові біля межі частот", "Кодек і формат", "Біля максимальної частоти запису є вузькі тони, яких зазвичай там немає.",
                 "Можливе накладання спектра (алайсинг) після грубої зміни частоти дискретизації чи обробки.", "Ледь чутні «свисти» або інтермодуляція.",
                 "lowpass", "Фільтр знімає й корисні найвищі частоти."),
    "quantization": ("Низька фактична розрядність", "Кодек і формат", "Звук насправді записаний з меншою кількістю рівнів, ніж дозволяє файл.",
                     "Конвертація через 8–12 біт, грубе округлення.", "Шум квантування, «зернистість» у тихих місцях.",
                     "dither", "Згладжування додає ледь чутний рівний шум."),
    "bleed": ("Протікання іншого інструмента", "Розділення стемів", "У цій доріжці чути удари або звук з іншої доріжки.",
              "Неідеальне розділення на стеми, мікрофони поруч.", "Брудніший стем; при зведенні з'являються подвоєння.",
              "debleed", "Придушення протікання може зачепити власний звук доріжки."),
    "musical_noise": ("Артефакти розділення («бульки»)", "Розділення стемів", "У тихих місцях стему з'являються короткі ізольовані призвуки.",
                      "Робота алгоритмів розділення чи шумоподавлення.", "Булькотіння, «підводний» призвук у паузах.",
                      "denoise", "Додаткове очищення пауз може обрізати хвости нот."),
}


def info(kind):
    return T[kind]


class Ctx:
    def __init__(self, y, sr, track_kind, name, tid, cancel=None, progress=None, others=None, intensity=1.0, low_memory=False):
        self.y = np.atleast_2d(y).astype(np.float32)
        self.sr = sr
        self.kind = track_kind or "other"
        self.name = name
        self.tid = tid
        self.cancel = cancel
        self.progress = progress
        self.others = others or {}
        self.sens = float(intensity)
        self.low = low_memory
        self.m = dsp.mono(self.y)
        self.dur = self.y.shape[1] / sr
        self.cache = {}
        self.arts = []
        self.n = 0

    def check(self):
        if self.cancel and self.cancel():
            raise Cancelled()

    def stft(self, n_fft, hop):
        k = (n_fft, hop)
        if k not in self.cache:
            S, _ = dsp.stft_mag(self.m, self.sr, n_fft, hop)
            self.cache[k] = S
        return self.cache[k]

    def add(self, typ, t0, t1, certainty, severity, confidence, method, channel="L+R", f_lo=None, f_hi=None, f_c=None, level_db=None, extra=None):
        name, cat, explain, cause, impact, fix, side = T[typ]
        fix_algo = fix
        if fix:
            from .restore import ALGOS

            al = ALGOS.get(fix, {})
            fix = f"{al.get('name', fix)}. {al.get('desc', '')}".strip()
        else:
            fix, side = side, "Немає: автоматична обробка не застосовується."
        self.n += 1
        a = {"id": f"{self.tid}-{self.n:04d}", "track": self.tid, "track_name": self.name, "track_kind": self.kind, "type": typ, "name": name,
             "category": cat, "certainty": certainty, "t0": round(float(t0), 4), "t1": round(float(t1), 4), "dur": round(float(t1 - t0), 4),
             "f_lo": None if f_lo is None else round(float(f_lo), 1), "f_hi": None if f_hi is None else round(float(f_hi), 1),
             "f_c": None if f_c is None else round(float(f_c), 1), "level_db": None if level_db is None else round(float(level_db), 1),
             "channel": channel, "severity": int(max(1, min(4, severity))), "confidence": round(float(np.clip(confidence, 0.05, 0.99)), 2),
             "method": method, "cause": cause, "explain": explain, "impact": impact, "fix": fix, "fix_algo": fix_algo, "side_effects": side, "status": "found", "recheck": None}
        if extra:
            a["extra"] = extra
        self.arts.append(a)
        return a


def margin_conf(stat, thr, k=1.2):
    if stat is None or thr <= 0:
        return 0.3
    return float(1 - np.exp(-max(0.0, stat / thr - 1) * k - 0.35))


def runs(mask):
    m = np.asarray(mask, dtype=np.int8)
    if not m.any():
        return np.zeros((0, 2), dtype=int)
    d = np.diff(np.r_[0, m, 0])
    return np.stack([np.flatnonzero(d == 1), np.flatnonzero(d == -1)], axis=1)


def group(starts, ends, gap):
    out = []
    for s, e in sorted(zip(starts, ends)):
        if out and s - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], e)
            out[-1][2] += 1
        else:
            out.append([s, e, 1])
    return out


def ch_name(y, ch):
    return ("L", "R")[ch] if np.atleast_2d(y).shape[0] == 2 else "моно"


def det_clipping(c: Ctx):
    sr = c.sr
    found = []
    for ch in range(c.y.shape[0]):
        x = c.y[ch]
        pk = float(np.abs(x).max())
        if pk < 0.5:
            continue
        thr = pk * 0.9995
        flat_ok = np.r_[np.abs(np.diff(x)) <= 2e-6 * pk, False]
        r = runs((np.abs(x) >= thr) & (flat_ok | np.r_[False, flat_ok[:-1]]))
        if pk >= 0.89 and r.size:
            r = r[(r[:, 1] - r[:, 0]) >= 3]
            if r.size:
                g = group(r[:, 0], r[:, 1], int(0.01 * sr))
                if len(g) > 400:
                    g = group([a for a, _, _ in g], [b for _, b, _ in g], int(0.25 * sr))
                for a, b, k in g:
                    seg = r[(r[:, 0] >= a) & (r[:, 1] <= b)]
                    mx = int((seg[:, 1] - seg[:, 0]).max()) if seg.size else 3
                    nclip = int((seg[:, 1] - seg[:, 0]).sum()) if seg.size else 3
                    sev = 1 + (mx >= 6) + (mx >= 20) + (nclip >= 200)
                    found.append((a, b, ch, sev, mx, pk, "confirmed"))
                continue
        d = np.abs(np.diff(x))
        flat = runs((d <= 2e-6 * pk) & (np.abs(x[1:]) >= 0.98 * pk))
        if flat.size:
            flat = flat[(flat[:, 1] - flat[:, 0]) >= 4]
            if flat.size >= 3:
                for a, b, k in group(flat[:, 0], flat[:, 1], int(0.02 * sr))[:300]:
                    found.append((a, b, ch, 2, b - a, pk, "probable"))
    for a, b, ch, sev, mx, pk, cert in found:
        c.add("clipping", a / sr, max(b, a + 1) / sr, cert, sev, margin_conf(mx, 2.5) if cert == "confirmed" else 0.5,
              "Пошук серій однакових відліків на максимальному рівні (≥3 відліки поспіль)" if cert == "confirmed" else "Пошук пласких верхівок після зменшення гучності",
              ch_name(c.y, ch), level_db=dsp.db(pk), extra={"max_run_samples": int(mx)})


def det_true_peak(c: Ctx, tp):
    if tp["max_dbtp"] <= 0.0:
        return
    sr = c.sr
    clips = [(a["t0"], a["t1"]) for a in c.arts if a["type"] == "clipping"]
    for ch in range(c.y.shape[0]):
        ts = np.concatenate([t for cc, t in tp["overs"] if cc == ch]) if any(cc == ch for cc, _ in tp["overs"]) else np.array([])
        if not ts.size:
            continue
        g = group(list(ts), list(ts + 1 / sr), 0.05)
        if len(g) > 300:
            g = group([a for a, _, _ in g], [b for _, b, _ in g], 0.5)
        for a, b, k in g:
            if any(a <= e and b >= s for s, e in clips):
                continue
            seg = c.y[ch, max(0, int(a * sr) - 32): int(b * sr) + 32]
            u = ss.resample_poly(seg, 4, 1) if seg.size > 8 else seg
            pk = float(np.abs(u).max()) if u.size else 1.0
            over = dsp.db(pk)
            c.add("true_peak", a, b, "confirmed", 1 + (over > 0.5) + (over > 1.5), margin_conf(over + 1, 1.0),
                  f"Справжній пік за ITU-R BS.1770 (передискретизація ×{tp['oversample']})", ch_name(c.y, ch), level_db=over, extra={"dbtp": round(over, 2)})


def _lpc_residual(x, order=24, block=44100):
    import librosa

    e = np.zeros_like(x, dtype=np.float64)
    for a in range(0, x.size, block):
        seg = x[max(0, a - order): a + block].astype(np.float64)
        if seg.size <= order * 3 or np.sqrt(np.mean(seg ** 2)) < 1e-6:
            continue
        try:
            coef = librosa.lpc(seg + 1e-9 * np.random.default_rng(0).standard_normal(seg.size), order=order)
        except Exception:
            continue
        r = ss.lfilter(coef, [1.0], seg)
        off = a - max(0, a - order)
        e[a: a + r.size - off] = r[off:]
    return e


def det_impulses(c: Ctx):
    sr = c.sr
    thr = (10.0 if c.kind not in PERC else 18.0) / c.sens
    allev = []
    iso_min = 15.0 if (c.kind in PERC or c.kind == "mix") else 10.0
    bh, ah = ss.butter(4, min(6000, sr / 2 - 1000) / (sr / 2), "high")
    for ch in range(c.y.shape[0]):
        c.check()
        x = c.y[ch]
        if np.abs(x).max() < 1e-4:
            continue
        hf = np.abs(ss.filtfilt(bh, ah, x))
        e = _lpc_residual(x, 24 if sr <= 48000 else 32, sr)
        ae = np.abs(e)
        B = 2048
        nb = ae.size // B
        if nb < 2:
            continue
        med = np.median(ae[: nb * B].reshape(nb, B), axis=1)
        med = np.maximum(np.interp(np.arange(ae.size), np.arange(nb) * B + B / 2, med), 1e-7)
        score = ae / (1.4826 * med)
        cand = np.flatnonzero(score > thr)
        if not cand.size:
            continue
        g = group(list(cand), list(cand + 1), int(0.001 * sr))
        w5, w15 = int(0.004 * sr), int(0.015 * sr)
        for a, b, k in g:
            if len(allev) > 4000:
                break
            pre = ae[max(0, a - w15): max(0, a - w5)]
            post = ae[b + w5: b + w15]
            if pre.size < 10 or post.size < 10:
                continue
            spike = ae[a:b + 1].max()
            ctx = max(np.sqrt(np.mean(pre ** 2)), np.sqrt(np.mean(post ** 2))) + 1e-9
            iso = spike / ctx
            post_ratio = np.sqrt(np.mean(post ** 2)) / (np.sqrt(np.mean(pre ** 2)) + 1e-9)
            if iso < iso_min or post_ratio > 3.0:
                continue
            hpk = hf[a:b + 3].max()
            hctx = np.sqrt(np.mean(np.r_[hf[max(0, a - w15): max(0, a - w5)], hf[b + w5: b + w15]] ** 2)) + 1e-9
            hiso = float(hpk / hctx)
            if hiso < iso_min * 0.8:
                continue
            allev.append((a, b, ch, float(score[a:b + 1].max()), float(min(iso, hiso)), float(np.abs(x[a:b + 1]).max())))
    if not allev:
        return
    allev.sort()
    times = np.array([a for a, *_ in allev]) / sr
    dense = np.zeros(len(allev), bool)
    for i, t in enumerate(times):
        j0, j1 = np.searchsorted(times, [t - 0.25, t + 0.25])
        if j1 - j0 >= 10:
            dense[i] = True
    for blk in runs(dense):
        i0, i1 = blk
        t0, t1 = times[i0], times[i1 - 1] + 0.003
        n = i1 - i0
        c.add("crackle", t0, t1, "probable", 1 + (n / max(0.1, t1 - t0) > 40) + (n > 200), margin_conf(n / max(0.1, t1 - t0), 20),
              "Залишок лінійного передбачення (LPC-24) + густина імпульсів у вікні 0,5 с", "L+R", level_db=None, extra={"impulses": int(n)})
    cert = "hypothesis" if c.kind in PERC else "probable"
    for i, (a, b, ch, sc, iso, amp) in enumerate(allev):
        if dense[i]:
            continue
        d = (b - a + 1) / sr
        typ = "click" if d <= 0.0025 else "pop"
        seg = c.y[ch, max(0, a - int(0.002 * sr)): b + int(0.002 * sr)]
        flo = fhi = fc = None
        if seg.size >= 32:
            F = np.abs(np.fft.rfft(seg * np.hanning(seg.size), 1024)) ** 2
            fr = np.fft.rfftfreq(1024, 1 / sr)
            ok = np.flatnonzero(F > F.max() * 0.1)
            flo, fhi, fc = float(fr[ok[0]]), float(fr[ok[-1]]), float(fr[int(np.argmax(F))])
        c.add(typ, a / sr, (b + 1) / sr, cert, 1 + (iso > 12) + (iso > 25) + (amp > 0.3), margin_conf(iso, 6.0),
              "Залишок лінійного передбачення (LPC) + перевірка ізольованості сплеску (вікна 4–15 мс)", ch_name(c.y, ch),
              f_lo=flo, f_hi=fhi, f_c=fc, level_db=dsp.db(amp), extra={"isolation": round(iso, 1)})


def _edge_similarity(x, sr, a, b, n=2048):
    if a - n < 0 or b + n > x.size:
        return 0.0
    w = np.hanning(n)
    A = np.log10(np.abs(np.fft.rfft(x[a - n:a] * w)) + 1e-9)
    B = np.log10(np.abs(np.fft.rfft(x[b:b + n] * w)) + 1e-9)
    A, B = A - A.mean(), B - B.mean()
    return float(np.dot(A, B) / (np.linalg.norm(A) * np.linalg.norm(B) + 1e-12))


def det_dropouts(c: Ctx):
    sr = c.sr
    k = max(1, sr // 1000)
    n = c.m.size // k
    if n < 100:
        return
    env = np.abs(c.m[: n * k]).reshape(n, k).max(axis=1)
    edb = dsp.db(env)
    for a, b in runs(edb < -70):
        L = b - a
        if L < 3 or L > 500:
            continue
        pre, post = edb[max(0, a - 50): a], edb[b: b + 50]
        if pre.size < 20 or post.size < 20:
            continue
        if np.median(pre) > -40 and np.median(post) > -40 and edb[a - 1] - edb[a] > 25 and edb[min(n - 1, b)] - edb[b - 1] > 25:
            depth = float(np.median(np.r_[pre, post]) - np.median(edb[a:b]))
            A, B = a * k, b * k
            r = lambda u, v: float(np.sqrt(np.mean(c.m[max(0, u):max(0, v)].astype(np.float64) ** 2)) + 1e-9)
            ms = sr / 1000
            cut_in = dsp.db(r(A - int(2 * ms), A) / r(A - int(50 * ms), A - int(5 * ms)))
            cut_out = dsp.db(r(B, B + int(2 * ms)) / r(B + int(5 * ms), B + int(50 * ms)))
            sim = _edge_similarity(c.m, sr, A, B)
            if cut_in < -10 or cut_out < -12 or sim < 0.5:
                continue
            cert = "confirmed" if cut_in > -6 and cut_out > -6 and sim > 0.7 else "probable"
            c.add("dropout", a * k / sr, b * k / sr, cert, 2 + (L > 30) + (L > 150), margin_conf(depth, 30) * (0.6 + 0.4 * sim),
                  "Огинна з кроком 1 мс: різкий спад >25 дБ до рівня нижче −70 dBFS посеред гучного сигналу; звук обривається й відновлюється на повному рівні без згасання чи атаки, зі схожим спектром до й після (тобто це не пауза між нотами)", "L+R", level_db=float(np.median(edb[a:b])))


def det_discontinuity(c: Ctx):
    sr = c.sr
    known = [(a["t0"] - 0.003, a["t1"] + 0.003) for a in c.arts if a["type"] in ("click", "pop", "crackle", "clipping", "dropout")]
    out = 0
    for ch in range(c.y.shape[0]):
        x = c.y[ch].astype(np.float64)
        d = np.diff(x)
        B = 4096
        nb = d.size // B
        if nb < 2:
            continue
        med = np.median(np.abs(d[: nb * B]).reshape(nb, B), axis=1)
        med = np.maximum(np.interp(np.arange(d.size), np.arange(nb) * B + B / 2, med), 1e-6)
        z = np.abs(d) / (1.4826 * med)
        cand = np.flatnonzero(z > 40 / c.sens)
        for i in cand[:2000]:
            if out > 200:
                return
            w = 24
            if i < 4 * w or i + w >= x.size:
                continue
            tt = np.arange(w)
            seg_a, seg_b = x[i - w + 1:i + 1], x[i + 1:i + 1 + w][::-1]
            ca, cb = np.polyfit(tt, seg_a, 3), np.polyfit(tt, seg_b, 3)
            ra = np.sqrt(np.mean((np.polyval(ca, tt) - seg_a) ** 2))
            rb = np.sqrt(np.mean((np.polyval(cb, tt) - seg_b) ** 2))
            pf, pb = np.polyval(ca, w), np.polyval(cb, w)
            loc = np.std(np.diff(x[i - 4 * w:i - 1])) + 1e-6
            err = min(abs(pf - x[i + 1]), abs(pb - x[i]))
            if err / loc < 15 or err < 10 * max(ra, rb, 1e-6):
                continue
            step = err
            t = i / sr
            if any(s <= t <= e for s, e in known):
                continue
            c.add("discontinuity", t, t + 1 / sr, "probable", 2 if step > 0.05 else 1, margin_conf(z[i], 40),
                  "Стрибок між сусідніми відліками, що перевищує локальний розкид у 40+ разів, зі зміною середнього рівня", ch_name(c.y, ch),
                  level_db=dsp.db(step))
            known.append((t - 0.01, t + 0.01))
            out += 1


def det_dc(c: Ctx, lev):
    for ch, v in enumerate(lev["dc"]):
        if abs(v) > 0.004:
            c.add("dc_offset", 0, c.dur, "confirmed", 1 + (abs(v) > 0.01) + (abs(v) > 0.05), margin_conf(abs(v), 0.004),
                  "Середнє значення сигналу за всю тривалість", ch_name(c.y, ch), f_lo=0, f_hi=0, f_c=0, level_db=dsp.db(v), extra={"dc": round(v, 5)})


def _stationary_spectrum(x, nf, hop, q=20):
    import librosa

    S = np.abs(librosa.stft(np.asarray(x, dtype=np.float32), n_fft=nf, hop_length=hop, center=False)) ** 2
    return S


def _hum_exact(Pd, df, base, prom):
    ok = 0
    for h in range(1, 9):
        if prom[h - 1] <= 6:
            continue
        fq = base * h
        i = int(round(fq / df))
        if i + 2 >= Pd.size:
            break
        k = i - 1 + int(np.argmax(Pd[i - 1:i + 2]))
        a, b, c3 = Pd[k - 1], Pd[k], Pd[k + 1]
        den = a - 2 * b + c3
        off = 0.5 * (a - c3) / den if den < 0 else 0.0
        est = (k + off) * df
        if abs(est - fq) <= max(0.8, 0.006 * fq):
            ok += 1
    return ok


def det_hum(c: Ctx):
    sr = c.sr
    x = c.m
    nf = 8192 if sr <= 48000 else 16384
    if x.size < nf * 8:
        return
    hop = nf // 4 if not c.low else nf // 2
    S = _stationary_spectrum(x, nf, hop)
    act = S.sum(axis=0) > 1e-9
    if act.sum() < 3:
        return
    S = S[:, act]
    df = sr / nf
    base_spec = dsp.pdb(np.percentile(S, 10, axis=1))

    def prom(fq, Pd):
        i = int(round(fq / df))
        if i + int(20 / df) >= len(Pd):
            return -99.0
        pk = Pd[max(0, i - 1): i + 2].max()
        lo, hi = max(0, i - int(22 / df) - 1), i + int(22 / df) + 2
        nb = np.r_[Pd[lo: max(lo, i - 2)], Pd[i + 3: hi]]
        return float(pk - np.median(nb)) if nb.size else -99.0

    for base in (50.0, 60.0):
        pr = [prom(base * h, base_spec) for h in range(1, 9)]
        strong = sum(p > 8 for p in pr)
        if max(pr[0], pr[1]) < 10 or strong < 2:
            continue
        blk = max(2, int(6 * sr / hop))
        hits, tot = 0, 0
        for a in range(0, S.shape[1], blk):
            Pb = dsp.pdb(np.percentile(S[:, a:a + blk], 10, axis=1))
            tot += 1
            hits += max(prom(base, Pb), prom(base * 2, Pb)) > 6
        stat = hits / max(1, tot)
        if stat < 0.6:
            continue
        exact = _hum_exact(base_spec, df, base, pr)
        if exact < 2:
            continue
        top = max(h for h in range(1, 9) if pr[h - 1] > 6) if any(p > 6 for p in pr) else 1
        lvl = float(base_spec[int(round(base / df))] - dsp.pdb(nf * (np.hanning(nf) ** 2).sum() / nf) + 3)
        cert = "confirmed" if stat >= 0.85 and strong >= 3 else "probable"
        c.add("hum", 0, c.dur, cert, 1 + (max(pr) > 18) + (max(pr) > 28), margin_conf(stat, 0.6),
              f"Стаціонарний спектр (10-й процентиль кадрів FFT {nf}) + інтерполяція вершин піків: гармоніки точно на {int(base)} Гц і кратних частотах (±0,8 Гц), присутність у блоках по 6 с",
              "L+R", f_lo=base - 2, f_hi=base * top + 2, f_c=base, level_db=lvl,
              extra={"harmonics_db": [round(p, 1) for p in pr], "present_fraction": round(stat, 2)})
        break


def det_noise(c: Ctx):
    sr = c.sr
    fr, hop = dsp.frame_rms(c.m, sr, 0.05, 0.025)
    fdb = dsp.db(fr)
    valid = fdb > -100
    if valid.sum() < 40:
        return
    loud = np.percentile(fdb[valid], 90)
    gap_thr = loud - 35
    quiet = valid & (fdb < gap_thr)
    is_gap = quiet.sum() >= 20
    if not is_gap:
        quiet = valid & (fdb <= np.percentile(fdb[valid], 10))
    idx = np.flatnonzero(quiet)
    if idx.size < 10:
        return
    nf = 2048
    sel = idx[:: max(1, idx.size // 300)]
    acc = np.zeros(nf // 2 + 1)
    for i in sel:
        a = i * hop
        seg = c.m[a:a + nf]
        if seg.size < nf:
            continue
        acc += np.abs(np.fft.rfft(seg * np.hanning(nf))) ** 2
    acc /= max(1, len(sel))
    f = np.fft.rfftfreq(nf, 1 / sr)
    win_e = (np.hanning(nf) ** 2).sum()

    def band_db(lo, hi):
        m = (f >= lo) & (f < hi)
        return float(dsp.pdb(acc[m].sum() * 2 / (win_e * nf))) if m.any() else -200.0

    def flat(lo, hi):
        m = (f >= lo) & (f < hi)
        v = acc[m] + 1e-20
        return float(np.exp(np.mean(np.log(v))) / np.mean(v)) if m.any() else 0.0

    spans = [(a * hop / sr, b * hop / sr + 0.05) for a, b in runs(quiet) if (b - a) * hop / sr >= 0.3][:60]
    if not spans:
        spans = [(0, c.dur)]
    hb, hf_ = band_db(5000, min(16000, sr / 2 - 100)), flat(5000, min(16000, sr / 2 - 100))
    bb, bf = band_db(200, 5000), flat(200, 5000)
    cert = "confirmed" if is_gap else ("hypothesis" if c.kind == "mix" else "probable")
    need = 0.2 if is_gap else 0.45
    if hb > -66 and hf_ > need:
        for t0, t1 in spans:
            c.add("hiss", t0, t1, cert, 1 + (hb > -56) + (hb > -46), margin_conf(hb + 90, 24),
                  "Спектр найтихіших кадрів (50 мс): рівень і пласкість у смузі 5–16 кГц", "L+R", f_lo=5000, f_hi=min(16000, sr / 2), level_db=hb,
                  extra={"flatness": round(hf_, 2), "in_gaps": is_gap})
    if bb > -60 and bf > (0.15 if is_gap else 0.45):
        for t0, t1 in spans:
            c.add("noise", t0, t1, cert, 1 + (bb > -50) + (bb > -40), margin_conf(bb + 90, 30),
                  "Спектр найтихіших кадрів (50 мс): рівень і пласкість у смузі 200 Гц – 5 кГц", "L+R", f_lo=200, f_hi=5000, level_db=bb,
                  extra={"flatness": round(bf, 2), "in_gaps": is_gap})
    return {"noise_hiss_db": hb, "noise_broad_db": bb, "measured_in_gaps": is_gap}


def det_bandwidth(c: Ctx):
    f, P = dsp.avg_spectrum(c.m, c.sr, 8192, 400)
    bw = dsp.bandwidth(f, P, c.sr)
    if bw["brickwall"] and bw["cutoff_hz"] > 3000:
        cut = bw["cutoff_hz"]
        cert = "confirmed" if c.kind in ("mix", "other") or bw["steepness_db"] > 45 else "probable"
        c.add("bandwidth", 0, c.dur, cert, 1 + (cut < 15500) + (cut < 11500), margin_conf(bw["steepness_db"], 30),
              "Довгочасний спектр (FFT 8192): частота, вище якої енергія падає більш ніж на 30 дБ у межах ±600 Гц", "L+R",
              f_lo=cut, f_hi=c.sr / 2, f_c=cut, extra=bw)
    return bw


def det_holes(c: Ctx, cutoff):
    sr = c.sr
    S = c.stft(2048, 1024)
    f = np.fft.rfftfreq(2048, 1 / sr)
    hi = min(cutoff - 300, 16000, sr / 2 - 500)
    if hi < 6000:
        return
    m = (f >= 4000) & (f < hi)
    Sd = dsp.db(S[m])
    fe = Sd.max(axis=0)
    act = fe > (np.percentile(fe, 95) - 45)
    med = np.median(Sd, axis=0)
    hole = (Sd < med - 30)
    nbh = nd.maximum_filter(Sd, size=(5, 3)) > (med - 12)
    ratio = (hole & nbh).mean(axis=0) * act
    hop_s = 1024 / sr
    bad = nd.uniform_filter1d(ratio, 9) > 0.06
    for a, b in runs(bad):
        if (b - a) * hop_s < 0.5:
            continue
        r = float(ratio[a:b].mean())
        c.add("spectral_holes", a * hop_s, b * hop_s, "probable", 1 + (r > 0.12) + (r > 0.2), margin_conf(r, 0.06),
              "STFT 2048/1024: частка «провалів» ≥30 дБ нижче медіани кадру серед активних сусідів у смузі 4–16 кГц", "L+R",
              f_lo=4000, f_hi=hi, extra={"hole_ratio": round(r, 3)})


def det_pre_echo(c: Ctx):
    import librosa

    sr = c.sr
    if c.kind in ("pad", "strings", "fx"):
        return
    oenv = librosa.onset.onset_strength(y=c.m, sr=sr, hop_length=512)
    ons = librosa.onset.onset_detect(onset_envelope=oenv, sr=sr, hop_length=512, units="samples", backtrack=True)
    if len(ons) < 4:
        return
    strong = ons[oenv[np.clip(ons // 512, 0, len(oenv) - 1)] >= np.percentile(oenv[ons // 512], 70)]
    b, a = ss.butter(4, 3000 / (sr / 2), "high")
    hits = []
    for s in strong[:400]:
        lo = s - int(0.15 * sr)
        if lo < 0 or s + int(0.01 * sr) >= c.m.size:
            continue
        seg = ss.lfilter(b, a, c.m[lo: s + int(0.01 * sr)])
        e = seg ** 2
        base = e[: int(0.06 * sr)].mean() + 1e-12
        pre = e[int(0.125 * sr): int(0.147 * sr)].mean() + 1e-12
        peak = e[int(0.15 * sr):].max() + 1e-12
        r_pre = 10 * np.log10(pre / base)
        r_pk = 10 * np.log10(peak / pre)
        if r_pre > 6 and r_pk > 10:
            hits.append((s, r_pre))
    if len(hits) >= max(3, 0.25 * len(strong[:400])):
        for s, r in hits[:80]:
            c.add("pre_echo", (s - int(0.025 * sr)) / sr, s / sr, "probable", 1 + (r > 10), margin_conf(r, 6),
                  "Енергія вище 3 кГц у 3–25 мс перед атакою порівняно з фоном за 90–150 мс до неї", "L+R", f_lo=3000, f_hi=sr / 2,
                  extra={"rise_db": round(float(r), 1)})


def det_stereo(c: Ctx, st):
    if not st.get("stereo") or st.get("identical"):
        return
    sr = c.sr
    if st["correlation"] < -0.95:
        c.add("polarity", 0, c.dur, "confirmed", 4, margin_conf(-st["correlation"], 0.9), "Кореляція лівого й правого каналів за всю тривалість", "L/R",
              extra={"correlation": round(st["correlation"], 3)})
        return
    if st["correlation"] < 0:
        n = min(c.y.shape[1], int(30 * sr))
        L0, R0 = c.y[0, :n].astype(np.float64), c.y[1, :n].astype(np.float64)
        en = np.sqrt((L0 * L0).sum() * (R0 * R0).sum())
        if en > 0:
            m = 1 << int(np.ceil(np.log2(2 * n)))
            xc = np.fft.irfft(np.fft.rfft(L0, m) * np.conj(np.fft.rfft(R0, m)), m)
            lag = int(0.002 * sr)
            seg = np.r_[xc[-lag:], xc[: lag + 1]] / en
            k = int(np.argmin(seg))
            if seg[k] < -0.9 and seg.max() < 0.5:
                c.add("polarity", 0, c.dur, "confirmed", 4, margin_conf(-seg[k], 0.85), "Взаємна кореляція L/R з урахуванням затримки до 2 мс: сильний від'ємний пік", "L/R",
                      extra={"correlation": round(float(seg[k]), 3), "lag_ms": round((k - lag) / sr * 1000, 2)})
                return
    wc = np.array(st["window_corr"])
    ws = st["window_s"]
    for a, b in runs(wc < -0.3):
        if b - a < 2:
            continue
        v = float(wc[a:b].mean())
        c.add("phase", a * ws, b * ws, "confirmed" if v < -0.6 else "probable", 2 + (v < -0.6), margin_conf(-v, 0.3),
              "Кореляція L/R у вікнах по 0,5 с", "L/R", extra={"correlation": round(v, 2)})
    if st["mono_loss_db"] < -3:
        c.add("phase", 0, c.dur, "confirmed", 2 + (st["mono_loss_db"] < -6), margin_conf(-st["mono_loss_db"], 3),
              "Втрата енергії при зведенні в моно: M проти середнього L/R", "L/R", extra={"mono_loss_db": round(st["mono_loss_db"], 2)})
    b, a = ss.butter(4, 150 / (sr / 2))
    L, R = ss.lfilter(b, a, c.y[0]), ss.lfilter(b, a, c.y[1])
    eL, eR = (L * L).mean(), (R * R).mean()
    if eL > 1e-6 and eR > 1e-6:
        lc = float((L * R).mean() / np.sqrt(eL * eR))
        if lc < 0.5:
            c.add("lf_phase", 0, c.dur, "confirmed" if lc < 0 else "probable", 2 + (lc < 0), margin_conf(1 - lc, 0.5),
                  "Кореляція L/R нижче 150 Гц", "L/R", f_lo=20, f_hi=150, extra={"lf_correlation": round(lc, 3)})
    bal = st["balance_db"]
    lim = 3.0 if c.kind == "mix" else 9.0
    if abs(bal) > lim:
        cert = ("confirmed" if abs(bal) > 6 else "probable") if c.kind == "mix" else "hypothesis"
        c.add("imbalance", 0, c.dur, cert, 1 + (abs(bal) > 6) + (abs(bal) > 12), margin_conf(abs(bal), lim),
              "Різниця середньої потужності лівого й правого каналів", "L" if bal > 0 else "R", level_db=bal, extra={"balance_db": round(bal, 2)})


def det_sibilance(c: Ctx):
    if c.kind not in VOCAL:
        return
    sr = c.sr
    if sr < 22050:
        return
    S = c.stft(1024, 256)
    f = np.fft.rfftfreq(1024, 1 / sr)
    m = (f >= 5000) & (f <= min(10000, sr / 2 - 100))
    P = S ** 2
    band = P[m].sum(axis=0)
    tot = P.sum(axis=0) + 1e-12
    r = band / tot
    bdb = dsp.pdb(band)
    act = bdb > (np.percentile(bdb, 99) - 50)
    med = np.median(bdb[act]) if act.any() else -100
    ev = (r > 0.5) & (bdb > med + 10) & act
    hop_s = 256 / sr
    out = 0
    for a, b in runs(nd.binary_closing(ev, np.ones(5))):
        L = (b - a) * hop_s
        if L < 0.03 or L > 0.5:
            continue
        spec = P[m][:, a:b].mean(axis=1)
        fc = float(f[m][int(np.argmax(spec))])
        ok = np.flatnonzero(spec > spec.max() / 4)
        ex = float(bdb[a:b].max() - med)
        c.add("sibilance", a * hop_s, b * hop_s, "probable", 1 + (ex > 16) + (ex > 22), margin_conf(ex, 10),
              "STFT 1024/256: частка енергії 5–10 кГц >50% і рівень на 10+ дБ вище медіани", "L+R",
              f_lo=float(f[m][ok[0]]), f_hi=float(f[m][ok[-1]]), f_c=fc, level_db=float(bdb[a:b].max()))
        out += 1
        if out > 300:
            break


def det_resonance(c: Ctx):
    import librosa

    sr = c.sr
    S = c.stft(4096, 2048)
    Sd = dsp.db(S)
    fe = Sd.max(axis=0)
    act = fe > np.percentile(fe, 95) - 40
    if act.sum() < 20:
        return
    sm = nd.median_filter(Sd, size=(31, 1))
    pk = Sd - sm
    f = np.fft.rfftfreq(4096, 1 / sr)
    chroma = librosa.feature.chroma_stft(S=S[:, act] ** 2, sr=sr)
    dom = np.argmax(chroma, axis=0)
    if len(set(dom.tolist())) < 3:
        return
    ok = (f > 1500) & (f < min(16000, sr / 2 - 500))
    frac = (pk[:, act] > 12).mean(axis=1)
    medp = np.median(pk[:, act], axis=1)
    cmean = chroma.mean(axis=1)
    pc = np.round(12 * np.log2(np.maximum(f, 1) / 440.0) + 9).astype(int) % 12
    musical = cmean[pc] > 0.55 * cmean.max()
    sd = np.std(Sd[:, act], axis=1)
    cand = ok & (frac >= 0.85) & (medp >= 16) & (~musical | (sd < 4))
    out = 0
    for a, b in runs(cand):
        i = a + int(np.argmax(medp[a:b]))
        fc = float(f[i])
        hop_s = 2048 / sr
        pres = (pk[i] > 12) & act
        spans = [(x * hop_s, y * hop_s) for x, y in runs(nd.binary_closing(pres, np.ones(9))) if (y - x) * hop_s > 1.0]
        for t0, t1 in spans[:20]:
            c.add("resonance", t0, t1, "probable", 1 + (medp[i] > 18) + (medp[i] > 24), margin_conf(float(frac[i]), 0.7),
                  "STFT 4096: вузький пік на 16+ дБ вище згладженого спектра в ≥85% активних кадрів при зміні акордів, не збігається з частими нотами", "L+R",
                  f_lo=float(f[a]), f_hi=float(f[min(b, len(f) - 1)]), f_c=fc, level_db=float(medp[i]), extra={"prominence_db": round(float(medp[i]), 1)})
        out += 1
        if out > 12:
            break


def det_dynamics(c: Ctx, lev, L, tp):
    if L.get("integrated") is None:
        return
    plr = tp["max_dbtp"] - L["integrated"]
    lra = L.get("lra")
    if c.kind in ("mix", "other") and plr < 7 and (lra is None or lra < 3.5) and L["integrated"] > -16:
        c.add("compression", 0, c.dur, "probable" if plr < 6 else "hypothesis", 1 + (plr < 6) + (plr < 4.5), margin_conf(7 / max(plr, 0.5), 1.0),
              "Відношення пік/гучність (PLR = справжній пік − інтегральна гучність) і діапазон гучності (LRA)", "L+R",
              extra={"plr_db": round(plr, 2), "lra": None if lra is None else round(lra, 2)})
    x = np.abs(c.y).ravel()
    pk = x.max()
    if pk > 0.3:
        top = (x > pk * 10 ** (-0.3 / 20)).mean()
        loud = (x > pk * 0.5).mean() + 1e-9
        r = top / loud
        if top > 0.003 and r > 0.05:
            c.add("limiting", 0, c.dur, "probable", 1 + (r > 0.12), margin_conf(r, 0.05),
                  "Розподіл амплітуд: частка відліків у межах 0,3 дБ від піку серед гучних відліків", "L+R", extra={"ceiling_density": round(float(r), 3)})


def det_pumping(c: Ctx):
    if c.kind in PERC or c.kind == "bass":
        return
    sr = c.sr
    S = c.stft(2048, 512)
    f = np.fft.rfftfreq(2048, 1 / sr)
    lo = dsp.pdb((S[f < 150] ** 2).sum(axis=0))
    hi = dsp.pdb((S[(f > 1000) & (f < 8000)] ** 2).sum(axis=0))
    hop_s = 512 / sr
    d = np.diff(lo, prepend=lo[0])
    peaks, _ = ss.find_peaks(d, height=6, distance=int(0.25 / hop_s))
    drops = []
    for p in peaks:
        a, b = p - int(0.05 / hop_s), p - int(0.01 / hop_s)
        a2, b2 = p + int(0.03 / hop_s), p + int(0.12 / hop_s)
        if a < 0 or b2 >= hi.size:
            continue
        drops.append(hi[a:b].mean() - hi[a2:b2].mean())
    if len(drops) >= 16:
        dr = np.array(drops)
        if np.median(dr) > 3 and (dr > 2).mean() > 0.7:
            c.add("pumping", 0, c.dur, "hypothesis", 1 + (np.median(dr) > 6), margin_conf(float(np.median(dr)), 3),
                  "Падіння рівня 1–8 кГц у 30–120 мс після ударів нижче 150 Гц (медіана за ≥16 ударами)", "L+R",
                  extra={"median_drop_db": round(float(np.median(dr)), 1), "kicks": len(drops)})


def det_reverb(c: Ctx):
    if c.kind in ("pad", "strings", "fx", "synth", "mix"):
        return
    sr = c.sr
    fr, hop = dsp.frame_rms(c.m, sr, 0.05, 0.01)
    e = nd.uniform_filter1d(dsp.db(fr), 5)
    top = np.percentile(e, 99)
    slopes = []
    i = 0
    n = e.size
    while i < n - 20:
        if e[i] < top - 40:
            i += 1
            continue
        j = i
        while j + 1 < n and e[j + 1] <= e[j] + 0.5:
            j += 1
        if (j - i) * 0.01 >= 0.15 and e[i] - e[j] >= 8:
            tt = np.arange(j - i + 1) * 0.01
            slopes.append(-np.polyfit(tt, e[i:j + 1], 1)[0])
        i = j + 1
    if len(slopes) < 4:
        return
    fast = float(np.percentile(slopes, 90))
    t60 = 60 / max(fast, 1e-3)
    c.reverb_t60 = t60
    if t60 > 2.0:
        c.add("reverb", 0, c.dur, "probable" if c.kind != "other" else "hypothesis", 1 + (t60 > 3) + (t60 > 4.5), margin_conf(t60, 2.0),
              "Розподіл швидкостей вільного спаду рівня (кадри 50 мс, спади ≥150 мс і ≥8 дБ): найшвидші спади обмежені затуханням відлуння, перераховано в T60", "L+R",
              extra={"t60_s": round(t60, 2), "segments": len(slopes)})


def det_pitch(c: Ctx):
    import librosa

    if c.kind not in TONAL_LEAD:
        return
    x = librosa.resample(c.m, orig_sr=c.sr, target_sr=22050) if c.sr != 22050 else c.m
    if c.low:
        x = x[: 22050 * 240]
    hop = 512
    f0p, vf, vp = librosa.pyin(x, fmin=65, fmax=1200, sr=22050, frame_length=2048, hop_length=hop)
    c.check()
    if f0p is None or not np.any(vf):
        return
    f0y = librosa.yin(x, fmin=65, fmax=1200, sr=22050, frame_length=1024, hop_length=hop)
    n = min(f0y.size, f0p.size)
    f0y, f0p, vf = f0y[:n], f0p[:n], vf[:n]
    okf = vf & (np.abs(1200 * np.log2(np.maximum(f0y, 1) / np.maximum(np.nan_to_num(f0p, nan=1.0), 1))) < 150)
    f0 = np.where(okf, f0y, np.nan)
    vf = okf
    hs = hop / 22050
    cents = 1200 * np.log2(np.where(vf, f0, np.nan) / 440.0)
    smooth = nd.median_filter(np.nan_to_num(cents, nan=0.0), 7)
    notes = []
    for a, b in runs(vf):
        if (b - a) * hs < 0.25:
            continue
        seg = smooth[a:b]
        jumps = np.flatnonzero(np.abs(np.diff(seg)) > 60)
        cuts = [a] + [a + j + 1 for j in jumps] + [b]
        for s, e in zip(cuts[:-1], cuts[1:]):
            if (e - s) * hs >= 0.25:
                notes.append((s, e))
    if not notes:
        return
    robo_notes, n_long = 0, 0
    for s, e in notes:
        seg = cents[s:e]
        fr = f0[s:e]
        if np.isnan(seg).any():
            continue
        tr = ss.detrend(seg)
        std = float(np.std(tr))
        dur = (e - s) * hs
        if dur >= 0.4:
            n_long += 1
            if std < 3:
                robo_notes += 1
        if dur < 0.35 or seg.size < 16:
            continue
        sp = np.abs(np.fft.rfft(tr * np.hanning(tr.size))) ** 2
        fq = np.fft.rfftfreq(tr.size, hs)
        tot = sp[1:].sum() + 1e-9
        fast = sp[fq > 8].sum() / tot
        vib = sp[(fq >= 4) & (fq <= 7.5)].sum() / tot
        ext = float(np.percentile(np.abs(tr), 90))
        t0, t1 = s * hs, e * hs
        flo, fhi = float(np.nanmin(fr)), float(np.nanmax(fr))
        if fast > 0.45 and ext > 15:
            c.add("warble", t0, t1, "probable", 1 + (ext > 30) + (ext > 60), margin_conf(fast, 0.45),
                  "pYIN (озвученість) + YIN без згладжування: спектр відхилень висоти всередині ноти (частка модуляції >8 Гц)", "L+R",
                  f_lo=flo, f_hi=fhi, f_c=float(np.nanmedian(fr)), extra={"extent_cents": round(ext, 1), "fast_share": round(float(fast), 2)})
        elif std > 35 and vib < 0.35:
            c.add("pitch_instability", t0, t1, "hypothesis" if getattr(c, "reverb_t60", 0) > 2.0 else "probable", 1 + (std > 60), margin_conf(std, 35),
                  "pYIN: розкид висоти всередині ноти без регулярного вібрато 4–7,5 Гц", "L+R",
                  f_lo=flo, f_hi=fhi, f_c=float(np.nanmedian(fr)), extra={"std_cents": round(std, 1)})
    if n_long >= 6 and robo_notes / n_long > 0.6:
        c.add("robotic", 0, c.dur, "hypothesis", 1, margin_conf(robo_notes / n_long, 0.6),
              "pYIN: розкид висоти всередині довгих нот менше 3 центів у більшості нот", "L+R", extra={"flat_notes": robo_notes, "long_notes": n_long})


def det_spectral_jumps(c: Ctx):
    import librosa

    sr = c.sr
    S = c.stft(2048, 1024)
    M = librosa.feature.melspectrogram(S=S ** 2, sr=sr, n_mels=64)
    L = np.log(M + 1e-10)
    Ln = L - L.mean(axis=0, keepdims=True)
    num = (Ln[:, 1:] * Ln[:, :-1]).sum(axis=0)
    den = np.linalg.norm(Ln[:, 1:], axis=0) * np.linalg.norm(Ln[:, :-1], axis=0) + 1e-9
    flux = 1 - num / den
    e = dsp.pdb(M.sum(axis=0))
    de = np.abs(np.diff(e))
    oenv = librosa.onset.onset_strength(S=librosa.power_to_db(M), sr=sr, hop_length=1024)
    act = e[1:] > np.percentile(e, 95) - 30
    if act.sum() < 20:
        return
    med = np.median(flux[act])
    mad = np.median(np.abs(flux[act] - med)) + 1e-9
    z = (flux - med) / (1.4826 * mad)
    on = oenv[1:] if oenv.size > 1 else np.zeros_like(flux)
    onl = on < np.percentile(on, 60)
    onl = on < np.percentile(on, 40)
    ons = librosa.onset.onset_detect(onset_envelope=oenv, sr=sr, hop_length=1024)
    near = np.zeros(z.size, bool)
    for o in ons:
        near[max(0, o - 4): o + 3] = True
    cand = np.flatnonzero((z > 8 / c.sens) & (flux > 0.25) & (de < 1.5) & act & onl[: z.size] & ~near)
    hop_s = 1024 / sr
    order = cand[np.argsort(-z[cand])][:15]
    for i in sorted(order):
        c.add("spectral_jump", i * hop_s, (i + 2) * hop_s, "hypothesis" if c.kind == "mix" else "probable", 1 + (z[i] > 10), margin_conf(float(z[i]), 6),
              "Косинусна відстань лог-мел спектрів сусідніх кадрів (хоп 23 мс) при сталому рівні й відсутності атаки", "L+R", extra={"z": round(float(z[i]), 1)})


def det_transients(c: Ctx):
    if c.kind not in PERC:
        return
    import librosa

    sr = c.sr
    b, a = ss.butter(4, 2000 / (sr / 2), "high")
    h = np.abs(ss.lfilter(b, a, c.m))
    k = max(1, sr // 1000)
    n = h.size // k
    env = h[: n * k].reshape(n, k).max(axis=1)
    env = nd.uniform_filter1d(env, 2)
    ons = librosa.onset.onset_detect(y=c.m, sr=sr, units="time")
    rises = []
    for t in ons[:500]:
        i = int(t * 1000)
        seg = env[max(0, i - 10): i + 50]
        if seg.size < 30 or seg.max() < 1e-3:
            continue
        pk = int(np.argmax(seg))
        pre = seg[:pk + 1]
        lo = np.flatnonzero(pre <= 0.1 * seg[pk])
        hi = np.flatnonzero(pre >= 0.9 * seg[pk])
        if lo.size and hi.size:
            rises.append(hi[0] - lo[-1] if hi[0] > lo[-1] else 0)
    if len(rises) >= 10:
        m = float(np.median(rises))
        if m > 12:
            c.add("transient_smear", 0, c.dur, "probable", 1 + (m > 20), margin_conf(m, 12),
                  "Час наростання огинної вище 2 кГц від 10% до 90% (крок 1 мс), медіана за атаками", "L+R", f_lo=2000, f_hi=sr / 2, extra={"rise_ms": round(m, 1)})


def det_aliasing(c: Ctx, cutoff_info):
    sr = c.sr
    f, P = dsp.avg_spectrum(c.m, sr, 16384, 200)
    Pd = dsp.pdb(P)
    sm = nd.median_filter(Pd, 101)
    m = (f > 0.45 * sr) & (f < 0.495 * sr)
    if not m.any():
        return
    pr = (Pd - sm)[m]
    lvl = Pd[m] - np.percentile(Pd[(f > 200) & (f < 4000)], 90)
    peaks = np.flatnonzero((pr > 15) & (lvl > -80))
    if peaks.size >= 2:
        fs = f[m][peaks]
        c.add("aliasing", 0, c.dur, "hypothesis", 1, margin_conf(float(pr[peaks].max()), 15),
              "Довгочасний спектр (FFT 16384): вузькі тони на 15+ дБ над фоном у смузі 0,45–0,5 від частоти дискретизації", "L+R",
              f_lo=float(fs.min()), f_hi=float(fs.max()), extra={"tones_hz": [round(float(x), 1) for x in fs[:12]]})


def det_quantization(c: Ctx, file_bits):
    eb = getattr(c, "qbits", None) or dsp.effective_bits(c.y)
    if eb and file_bits and eb < min(16, file_bits) and eb <= 14:
        c.add("quantization", 0, c.dur, "confirmed", 1 + (eb <= 12) + (eb <= 10), margin_conf(16 / eb, 1.05),
              "Перевірка, чи всі відліки лежать на сітці з меншою кількістю рівнів", "L+R", extra={"effective_bits": eb, "file_bits": file_bits})
    return eb


def det_bleed(c: Ctx):
    import librosa

    if not c.others or c.kind == "mix":
        return
    sr = c.sr
    own = librosa.onset.onset_strength(y=librosa.resample(c.m, orig_sr=sr, target_sr=22050) if sr != 22050 else c.m, sr=22050, hop_length=512)
    for oid, (oname, okind, oenv) in c.others.items():
        if okind == c.kind or okind == "mix":
            continue
        n = min(own.size, oenv.size)
        if n < 200:
            continue
        a, b = own[:n], oenv[:n]
        w = int(5 * 22050 / 512)
        spans = []
        for s in range(0, n - w, w):
            x, y = a[s:s + w], b[s:s + w]
            if y.std() < 1e-6 or x.std() < 1e-6:
                continue
            r = float(np.corrcoef(x, y)[0, 1])
            if r > 0.6 and np.percentile(y, 95) > np.percentile(b, 75):
                spans.append((s * 512 / 22050, (s + w) * 512 / 22050, r))
        if len(spans) >= 2:
            merged = group([s for s, _, _ in spans], [e for _, e, _ in spans], 0.1)
            rr = float(np.mean([r for *_, r in spans]))
            for t0, t1, k in merged[:20]:
                c.add("bleed", t0, t1, "probable", 1 + (rr > 0.75), margin_conf(rr, 0.6),
                      f"Кореляція огинних атак з доріжкою «{oname}» у вікнах по 5 с", "L+R", extra={"source": oid, "source_name": oname, "correlation": round(rr, 2)})


def det_musical_noise(c: Ctx):
    if c.kind == "mix":
        return
    sr = c.sr
    S = c.stft(1024, 256)
    Sd = dsp.db(S)
    fe = Sd.max(axis=0)
    top = np.percentile(fe, 99)
    low = (fe < top - 40) & (fe > top - 75)
    if low.sum() < 50:
        return
    mx = nd.maximum_filter(Sd, size=(5, 5))
    iso = (Sd >= mx) & (Sd > nd.uniform_filter(Sd, size=(9, 9)) + 12)
    r = iso[:, low].sum(axis=0) / S.shape[0]
    hop_s = 256 / sr
    bad = nd.uniform_filter1d(r * 1.0, 20) > 0.015
    bad &= low
    out = 0
    for a, b in runs(nd.binary_closing(bad, np.ones(20))):
        if (b - a) * hop_s < 0.3:
            continue
        v = float(r[a:b].mean())
        c.add("musical_noise", a * hop_s, b * hop_s, "probable", 1 + (v > 0.03), margin_conf(v, 0.015),
              "STFT 1024/256 у тихих кадрах: частка ізольованих точкових піків на 12+ дБ вище оточення", "L+R", extra={"density": round(v, 4)})
        out += 1
        if out > 40:
            break


def merge_channels(arts):
    out = []
    idx = {}
    for a in arts:
        if a["channel"] in ("L", "R") and a["type"] in ("click", "pop", "discontinuity", "clipping", "true_peak", "dc_offset"):
            k = (a["type"], round(a["t0"] * 1000))
            j = idx.get(k)
            if j is None:
                for dk in (-1, 1):
                    j = idx.get((a["type"], round(a["t0"] * 1000) + dk))
                    if j is not None:
                        break
            if j is not None and out[j]["channel"] != a["channel"]:
                b = out[j]
                b["channel"] = "L+R"
                b["t1"] = max(b["t1"], a["t1"])
                b["dur"] = round(b["t1"] - b["t0"], 4)
                b["severity"] = max(b["severity"], a["severity"])
                b["confidence"] = max(b["confidence"], a["confidence"])
                continue
            idx[k] = len(out)
        out.append(a)
    return out


def origin_measurements(y, sr):
    x = dsp.mono(y)
    if x.size < sr * 10:
        return {"available": False, "reason": "Фрагмент коротший за 10 с — вимірювання ненадійні."}
    nf = 32768 if sr <= 48000 else 65536
    f, P = dsp.avg_spectrum(x, sr, nf, 300)
    Pd = dsp.pdb(P)
    sm = nd.median_filter(Pd, 301)
    pr = Pd - sm
    band = (f > 1000) & (f < min(20000, sr / 2 - 200))
    pk, props = ss.find_peaks(np.where(band, pr, -99), prominence=6, height=6, distance=max(1, int(20 / f[1])))
    seg = int(10 * sr)
    stab = []
    wins = [x[a:a + seg] for a in range(0, x.size - seg, seg)][:30]
    Ws = []
    for w in wins:
        fw, Pw = dsp.avg_spectrum(w, sr, nf, 20)
        Ws.append(dsp.pdb(Pw) - nd.median_filter(dsp.pdb(Pw), 301))
    for i in pk:
        if Ws:
            pres = np.mean([wv[max(0, i - 2): i + 3].max() > 4 for wv in Ws])
        else:
            pres = 0
        stab.append(pres)
    stab = np.array(stab)
    stat = pk[stab >= 0.8] if len(pk) else np.array([], int)
    freqs = f[stat]
    spacing = None
    if freqs.size >= 4:
        d = np.diff(np.sort(freqs))
        hist, edges = np.histogram(d, bins=np.arange(0, 4000, 25))
        k = int(np.argmax(hist))
        if hist[k] >= 3:
            spacing = float((edges[k] + edges[k + 1]) / 2)
    bw = dsp.bandwidth(*dsp.avg_spectrum(x, sr, 8192, 300), sr)
    st = dsp.stereo_stats(y, sr)
    return {
        "available": True,
        "stationary_peaks": [{"hz": round(float(f[i]), 1), "prominence_db": round(float(pr[i]), 1)} for i in stat[:40]],
        "stationary_count": int(stat.size), "candidate_peaks": int(len(pk)), "regular_spacing_hz": spacing,
        "cutoff_hz": round(bw["cutoff_hz"]), "brickwall": bw["brickwall"],
        "stereo_correlation": None if not st.get("stereo") else round(st["correlation"], 3),
        "method": f"Довгочасний спектр (FFT {nf}) мінус медіанно згладжений; піки ≥6 дБ у смузі 1–20 кГц, присутні у ≥80% 10-секундних вікон незалежно від зміни нот",
        "notes": [
            "Опубліковані дослідження показують, що модулі підвищення частоти в генеративних моделях (транспонована згортка) можуть залишати стабільні вузькі спектральні піки, часто з рівним кроком.",
            "Такі самі піки дають гул, тональні синтезатори, свисти обладнання, кодеки та обробка. Наївні ознаки періодичності спектра в дослідженнях давали хибні результати на звичайній музиці.",
            "Ці вимірювання не є висновком про походження. Валідованої навченої моделі для визначення походження в програмі немає, тому відсотків «ймовірності» вона не показує.",
        ],
    }


DETECTORS = ["clipping", "true_peak", "impulses", "dropouts", "discontinuity", "dc", "hum", "noise", "bandwidth", "holes", "pre_echo", "stereo",
             "sibilance", "resonance", "dynamics", "pumping", "reverb", "pitch", "spectral_jumps", "transients", "aliasing", "quantization", "bleed", "musical_noise"]


def analyze(y, sr, kind, name, tid, file_bits=None, others=None, cancel=None, progress=None, intensity=1.0, low_memory=False, origin=True):
    t_start = time.time()
    c = Ctx(y, sr, kind, name, tid, cancel, progress, others, intensity, low_memory)
    steps = DETECTORS + (["origin"] if origin else [])
    res = {"version": VERSION, "sr": sr, "channels": int(c.y.shape[0]), "duration": c.dur, "kind": kind}

    def step(i):
        c.check()
        if progress:
            progress(i / len(steps))

    step(0)
    lev = dsp.basic_levels(c.y, sr)
    L = dsp.loudness(c.y, sr)
    tp = dsp.true_peak(c.y, sr)
    st = dsp.stereo_stats(c.y, sr)
    res["levels"], res["loudness"], res["stereo"] = lev, L, {k: v for k, v in st.items() if k != "window_corr"}
    res["true_peak"] = {"dbtp": tp["dbtp"], "max_dbtp": tp["max_dbtp"], "oversample": tp["oversample"]}
    timings = {}
    extras = {}
    bw = {"cutoff_hz": sr / 2}
    for i, name_ in enumerate(steps):
        step(i)
        t0 = time.time()
        try:
            if name_ == "clipping":
                det_clipping(c)
            elif name_ == "true_peak":
                det_true_peak(c, tp)
            elif name_ == "impulses":
                det_impulses(c)
            elif name_ == "dropouts":
                c.qbits = dsp.effective_bits(c.y)
                if not (c.qbits and c.qbits <= 10):
                    det_dropouts(c)
            elif name_ == "discontinuity":
                if not (getattr(c, "qbits", None) and c.qbits <= 12):
                    det_discontinuity(c)
            elif name_ == "dc":
                det_dc(c, lev)
            elif name_ == "hum":
                det_hum(c)
            elif name_ == "noise":
                extras["noise"] = det_noise(c)
            elif name_ == "bandwidth":
                bw = det_bandwidth(c)
                extras["bandwidth"] = bw
            elif name_ == "holes":
                det_holes(c, bw["cutoff_hz"])
            elif name_ == "pre_echo":
                det_pre_echo(c)
            elif name_ == "stereo":
                det_stereo(c, st)
            elif name_ == "sibilance":
                det_sibilance(c)
            elif name_ == "resonance":
                det_resonance(c)
            elif name_ == "dynamics":
                det_dynamics(c, lev, L, tp)
            elif name_ == "pumping":
                det_pumping(c)
            elif name_ == "reverb":
                det_reverb(c)
            elif name_ == "pitch":
                det_pitch(c)
            elif name_ == "spectral_jumps":
                det_spectral_jumps(c)
            elif name_ == "transients":
                det_transients(c)
            elif name_ == "aliasing":
                det_aliasing(c, bw)
            elif name_ == "quantization":
                extras["effective_bits"] = det_quantization(c, file_bits)
            elif name_ == "bleed":
                det_bleed(c)
            elif name_ == "musical_noise":
                det_musical_noise(c)
            elif name_ == "origin":
                res["origin"] = origin_measurements(c.y, sr)
        except Cancelled:
            raise
        except Exception as e:
            extras.setdefault("errors", []).append(f"{name_}: {e}")
        timings[name_] = round(time.time() - t0, 3)
        if name_ in ("impulses", "resonance", "pitch"):
            c.cache.clear()
    feat = dsp.spectral_features(c.m if not low_memory else c.m[:: 1], sr, 2048, 2048)
    res["spectral"] = dsp.summarize(feat)
    res["hnr_db"] = dsp.hnr(c.m[: sr * 60], sr) if kind in TONAL_LEAD else None
    res["cepstrum"] = dsp.cepstrum_peak(c.m, sr) if kind in TONAL_LEAD | {"bass", "guitar", "piano", "strings"} else None
    res["extras"] = extras
    res["artifacts"] = merge_channels(c.arts)
    res["timings"] = timings
    res["elapsed"] = round(time.time() - t_start, 2)
    res["counts"] = {k: sum(1 for a in res["artifacts"] if a["certainty"] == k) for k in CERT}
    if progress:
        progress(1.0)
    return res


def onset_env(y, sr):
    import librosa

    m = dsp.mono(y)
    if sr != 22050:
        m = librosa.resample(m, orig_sr=sr, target_sr=22050)
    return librosa.onset.onset_strength(y=m, sr=22050, hop_length=512)
