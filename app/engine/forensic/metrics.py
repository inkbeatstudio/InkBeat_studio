from __future__ import annotations

import numpy as np

from . import dsp

BANDS = [(20, 60), (60, 150), (150, 400), (400, 1000), (1000, 2500), (2500, 6000), (6000, 12000), (12000, 20000)]


def align(a, b, sr, max_ms=50.0):
    a, b = np.atleast_2d(a), np.atleast_2d(b)
    n = min(a.shape[1], b.shape[1])
    ma, mb = dsp.mono(a[:, :n]), dsp.mono(b[:, :n])
    m = int(max_ms / 1000 * sr)
    L = min(n, sr * 30)
    x, y = ma[:L] - ma[:L].mean(), mb[:L] - mb[:L].mean()
    if np.linalg.norm(x) < 1e-9 or np.linalg.norm(y) < 1e-9:
        return 0, 1
    M = 1 << int(np.ceil(np.log2(2 * L)))
    c = np.fft.irfft(np.fft.rfft(y, M) * np.conj(np.fft.rfft(x, M)), M)
    cand = np.r_[c[:m + 1], c[-m:]]
    i = int(np.argmax(np.abs(cand)))
    lag = i if i <= m else i - cand.size
    pol = 1 if cand[i] >= 0 else -1
    if abs(cand[i]) < 1.05 * abs(c[0]):
        lag = 0
        pol = 1 if c[0] >= 0 else -1
    return int(lag), int(pol)


def difference(a, b, sr):
    a, b = np.atleast_2d(a).astype(np.float64), np.atleast_2d(b).astype(np.float64)
    info = {"same_channels": a.shape[0] == b.shape[0], "length_a": a.shape[1], "length_b": b.shape[1]}
    if a.shape[0] != b.shape[0]:
        if a.shape[0] == 1:
            a = np.vstack([a, a])
        if b.shape[0] == 1:
            b = np.vstack([b, b])
    lag, pol = align(a, b, sr)
    info.update(lag_samples=lag, polarity=pol)
    if lag > 0:
        b = np.pad(b[:, lag:], ((0, 0), (0, lag)))
    elif lag < 0:
        b = np.pad(b, ((0, 0), (-lag, 0)))[:, : b.shape[1]]
    n = min(a.shape[1], b.shape[1])
    d = pol * b[:, :n] - a[:, :n]
    info["residual_db"] = float(dsp.pdb((d ** 2).mean()) - dsp.pdb((a[:, :n] ** 2).mean() + 1e-20))
    return d.astype(np.float32), info


def band_levels(x, sr):
    f, P = dsp.avg_spectrum(x, sr, 8192, 300)
    out = []
    for lo, hi in BANDS:
        m = (f >= lo) & (f < min(hi, sr / 2))
        out.append(float(dsp.pdb(P[m].sum())) if m.any() else None)
    return out


def measure(y, sr):
    y = np.atleast_2d(y)
    L = dsp.loudness(y, sr)
    tp = dsp.true_peak(y, sr)
    lev = dsp.basic_levels(y, sr)
    st = dsp.stereo_stats(y, sr)
    m = dsp.mono(y)
    return {
        "lufs": L["integrated"], "lufs_short_max": L["short_term_max"], "short_term": L["short_term"], "lra": L["lra"],
        "true_peak": tp["max_dbtp"], "rms": float(dsp.db(np.sqrt((y.astype(np.float64) ** 2).mean()))),
        "crest": float(np.mean(lev["crest_db"])), "dynamic_range": lev["dynamic_range_db"], "noise_floor": lev["noise_floor_dbfs"],
        "plr": None if L["integrated"] is None else tp["max_dbtp"] - L["integrated"],
        "stereo_corr": st.get("correlation"), "bands": band_levels(m, sr),
    }


def compare(a, b, sr, arts_a=None, arts_b=None):
    import librosa

    a, b = np.atleast_2d(a), np.atleast_2d(b)
    n = min(a.shape[1], b.shape[1])
    a, b = a[:, :n], b[:, :n]
    ma, mb = measure(a, sr), measure(b, sr)
    xa, xb = dsp.mono(a), dsp.mono(b)
    fa, Pa = dsp.avg_spectrum(xa, sr, 4096, 400)
    fb, Pb = dsp.avg_spectrum(xb, sr, 4096, 400)
    sel = (fa > 20) & (fa < sr / 2 * 0.98)
    lsd = float(np.sqrt(np.mean((dsp.pdb(Pa[sel]) - dsp.pdb(Pb[sel])) ** 2)))
    Sa = librosa.feature.melspectrogram(y=xa.astype(np.float32), sr=sr, n_fft=2048, hop_length=1024, n_mels=64)
    Sb = librosa.feature.melspectrogram(y=xb.astype(np.float32), sr=sr, n_fft=2048, hop_length=1024, n_mels=64)
    La, Lb = np.log(Sa + 1e-10), np.log(Sb + 1e-10)
    k = min(La.shape[1], Lb.shape[1])
    va, vb = La[:, :k].ravel() - La[:, :k].mean(), Lb[:, :k].ravel() - Lb[:, :k].mean()
    sim = float(np.dot(va, vb) / (np.linalg.norm(va) * np.linalg.norm(vb) + 1e-12))
    fr_lsd = float(np.median(np.sqrt(np.mean((10 * np.log10(Sa[:, :k] + 1e-10) - 10 * np.log10(Sb[:, :k] + 1e-10)) ** 2, axis=0))))
    oa = librosa.onset.onset_strength(S=librosa.power_to_db(Sa), sr=sr, hop_length=1024)
    ob = librosa.onset.onset_strength(S=librosa.power_to_db(Sb), sr=sr, hop_length=1024)
    k2 = min(oa.size, ob.size)
    tpres = float(np.corrcoef(oa[:k2], ob[:k2])[0, 1]) if k2 > 4 and oa[:k2].std() > 0 and ob[:k2].std() > 0 else None
    d, dinfo = difference(a, b, sr)
    res = {
        "a": {k_: v for k_, v in ma.items() if k_ != "short_term"}, "b": {k_: v for k_, v in mb.items() if k_ != "short_term"},
        "short_term_a": ma["short_term"], "short_term_b": mb["short_term"],
        "spectral_distance_db": lsd, "frame_spectral_distance_db": fr_lsd, "spectral_similarity": sim, "transient_preservation": tpres,
        "difference": dinfo, "band_change_db": [None if x is None or y is None else round(y - x, 2) for x, y in zip(ma["bands"], mb["bands"])],
        "bands_hz": BANDS,
        "explain": {
            "spectral_distance_db": "Середньоквадратична різниця довгочасних спектрів у децибелах (log-spectral distance). 0 — однакові спектри.",
            "frame_spectral_distance_db": "Медіана різниці мел-спектрів по кадрах, дБ.",
            "spectral_similarity": "Косинусна схожість лог-мел спектрограм: 1 — однакові.",
            "transient_preservation": "Кореляція огинних атак (onset strength) до й після: 1 — атаки збережено повністю.",
            "difference": "Рівень сигналу різниці відносно оригіналу після перевірки затримки та полярності.",
        },
    }
    if arts_a is not None and arts_b is not None:
        res["artifacts_a"] = _count(arts_a)
        res["artifacts_b"] = _count(arts_b)
        ta = {x["type"] for x in arts_a if x["certainty"] != "hypothesis"}
        tb = {x["type"] for x in arts_b if x["certainty"] != "hypothesis"}
        res["new_types"] = sorted(tb - ta)
        res["removed_types"] = sorted(ta - tb)
    return res


def _count(arts):
    out = {"confirmed": 0, "probable": 0, "hypothesis": 0, "by_type": {}}
    for a in arts:
        out[a["certainty"]] = out.get(a["certainty"], 0) + 1
        out["by_type"][a["type"]] = out["by_type"].get(a["type"], 0) + 1
    return out
