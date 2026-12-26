"""Find takes of the shot line in the reference sound (cross-correlation).

Two passes, proven on a real phone recording:
 1. coarse: log speech-band energy every 10 ms, normalized correlation at every lag;
 2. fine: band-passed waveform correlation around each candidate (+-150 ms); each
    second of the line is then checked on its own (coverage, strength), and the
    two halves give the drift.
"""
import wave

import numpy as np

SR = 16000
HOP = 160           # 10 ms
FPS = 24


def read_wav(path):
    w = wave.open(path, "rb")
    n, ch, sw = w.getnframes(), w.getnchannels(), w.getsampwidth()
    raw = w.readframes(n)
    w.close()
    if sw != 2:
        raise ValueError("expected 16-bit sound")
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a


def band_env(a):
    """Log energy in the speech band, one value per 10 ms."""
    n = max(1, len(a) // HOP)
    nfft = 512
    pad = np.pad(a, (176, 176 + nfft)).astype(np.float32)
    win = np.hanning(nfft).astype(np.float32)
    freqs = np.fft.rfftfreq(nfft, 1.0 / SR)
    band = (freqs > 250) & (freqs < 4000)
    out = np.empty(n, np.float32)
    step = 2048
    cols = np.arange(nfft)[None, :]
    for s in range(0, n, step):
        rows = (np.arange(s, min(n, s + step)) * HOP)[:, None]
        fr = pad[rows + cols] * win
        sp = np.abs(np.fft.rfft(fr, axis=1))[:, band]
        out[s:s + len(rows)] = np.log(1e-6 + (sp * sp).sum(axis=1))
    return out


def bandpass(a, lo=300.0, hi=3400.0):
    F = np.fft.rfft(a)
    f = np.fft.rfftfreq(len(a), 1.0 / SR)
    F[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(F, len(a)).astype(np.float32)


def _ncc_valid(x, t):
    """Normalized correlation of template t at every valid lag of x."""
    x = x.astype(np.float64)
    t = (t - t.mean()) / (t.std() + 1e-9)
    L = len(t)
    nl = len(x) - L + 1
    if nl <= 0:
        return np.zeros(0)
    N = 1 << (len(x) + L - 1).bit_length()
    num = np.fft.irfft(np.fft.rfft(x, N) * np.conj(np.fft.rfft(t, N)), N)[:nl]
    cs = np.concatenate([[0.0], np.cumsum(x)])
    cs2 = np.concatenate([[0.0], np.cumsum(x * x)])
    mu = (cs[L:L + nl] - cs[:nl]) / L
    var = (cs2[L:L + nl] - cs2[:nl]) / L - mu * mu
    return num / (L * np.sqrt(np.maximum(var, 1e-9)))


def _wave_ncc(x, t, start, span):
    """Waveform correlation of t against x for lags start..start+span."""
    s0 = max(0, start)
    seg = x[s0:s0 + span + len(t)]
    if len(seg) < len(t) + 1:
        return np.zeros(1), s0
    n = len(seg) + len(t)
    N = 1 << (n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(seg, N) * np.conj(np.fft.rfft(t, N)), N)[:len(seg) - len(t) + 1]
    cs2 = np.concatenate([[0.0], np.cumsum(seg.astype(np.float64) ** 2)])
    e = np.sqrt(np.maximum(cs2[len(t):len(t) + len(c)] - cs2[:len(c)], 0)) * np.sqrt((t.astype(np.float64) ** 2).sum()) + 1e-9
    return c / e, s0


class Matcher(object):
    def __init__(self, ref_wav, shot_wav):
        self.ref = read_wav(ref_wav)
        self.shot = read_wav(shot_wav)
        self.rb = bandpass(self.ref)
        self.sb = bandpass(self.shot)
        self.er = band_env(self.ref)
        self.es = band_env(self.shot)
        secs = max(1, len(self.shot) // SR)
        rms = np.array([np.sqrt(np.mean(self.shot[i * SR:(i + 1) * SR] ** 2) + 1e-12) for i in range(secs)])
        self.sec_active = rms > 0.25 * np.percentile(rms, 90)

    @property
    def line_seconds(self):
        return len(self.shot) / float(SR)

    def check(self, lag):
        """Refine a candidate lag (samples) and grade it. Returns dict or None."""
        v, b0 = _wave_ncc(self.rb, self.sb, lag - int(0.15 * SR), int(0.3 * SR))
        k = int(np.argmax(v))
        lag = b0 + k
        per = []
        for i in range(len(self.sec_active)):
            if lag + (i + 1) * SR > len(self.rb):
                per.append(0.0)
                continue
            vv, _ = _wave_ncc(self.rb, self.sb[i * SR:(i + 1) * SR], lag + i * SR - 400, 800)
            per.append(float(vv.max()))
        per = np.array(per)
        act = self.sec_active[:len(per)]
        if not act.any():
            return None
        good = (per >= 0.2) & act
        frac = good.sum() / float(act.sum())
        if frac < 0.4:
            return None
        idx = np.where(act)[0]
        last_good = int(idx[good[idx]].max()) if good[idx].any() else int(idx[0])
        cover = min(1.0, (last_good + 1) / float(idx.max() + 1))
        drift_ms = 0.0
        half = len(self.sb) // 2
        try:
            v1, b1 = _wave_ncc(self.rb, self.sb[:half], lag - 800, 1600)
            v2, b2 = _wave_ncc(self.rb, self.sb[half:], lag + half - 800, 1600)
            d1 = (b1 + int(np.argmax(v1))) - lag
            d2 = (b2 + int(np.argmax(v2))) - (lag + half)
            drift_ms = (d2 - d1) / float(SR) * 1000.0
        except Exception:
            pass
        quality = "strong" if frac >= 0.6 else "weak"
        if cover < 0.9:
            quality = "partial"
        return {"t": lag / float(SR), "score": float(v[k]), "match_frac": float(frac), "cover": float(cover),
                "quality": quality, "drift_ms": float(drift_ms), "per_second": [round(float(x), 2) for x in per]}

    def find_takes(self, min_gap_frac=0.8):
        """All takes of the line in the reference, sorted by time."""
        L = len(self.es)
        x = np.concatenate([self.er, np.full(L // 2, float(self.er.min()), np.float32)])
        ncc = _ncc_valid(x, self.es)
        if not len(ncc):
            return []
        order = np.argsort(-ncc)
        picked = []
        for i in order:
            if ncc[i] < 0.12 or len(picked) > 60:
                break
            if all(abs(int(i) - p) > L * min_gap_frac for p in picked):
                picked.append(int(i))
        out = []
        for p in sorted(picked):
            r = self.check(p * HOP)
            if r:
                r["coarse"] = float(ncc[p])
                out.append(r)
        clean = []
        for r in out:
            if clean and r["t"] - clean[-1]["t"] < self.line_seconds * min_gap_frac:
                if r["match_frac"] > clean[-1]["match_frac"]:
                    clean[-1] = r
                continue
            clean.append(r)
        return clean

    def match_range(self, t0, t1):
        """Look for the line around movie seconds t0..t1 (manual takes). dict or None."""
        a = int(max(0, (t0 - self.line_seconds) * 100))
        b = int(min(len(self.er), (t1 + 1) * 100))
        seg = self.er[a:b]
        L = len(self.es)
        if len(seg) < L // 3:
            return None
        x = np.concatenate([np.full(L, float(seg.min()), np.float32), seg, np.full(L, float(seg.min()), np.float32)])
        ncc = _ncc_valid(x, self.es)
        if not len(ncc) or ncc.max() <= 0.12:
            return None
        p = int(np.argmax(ncc)) - L + a
        return self.check(max(0, p) * HOP)

    def frame_peaks_ref(self):
        return frame_peaks(self.ref)

    def frame_peaks_shot(self):
        return frame_peaks(self.shot)


def frame_peaks(a):
    """Loudness per 24 fps frame, 0..1."""
    spf = SR // FPS
    n = int(np.ceil(len(a) / float(spf)))
    a2 = np.pad(np.abs(a), (0, n * spf - len(a)))
    rms = np.sqrt((a2.reshape(n, spf) ** 2).mean(axis=1))
    if not len(rms):
        return rms.astype(np.float32)
    db = 20.0 * np.log10(rms + 1e-7)
    top = np.percentile(db, 99.5)
    floor = max(np.percentile(db, 20), top - 40.0)   # phone recordings are squashed; room tone sits near the floor
    v = np.clip((db - floor) / max(1e-3, top - floor), 0, 1)
    return v.astype(np.float32)
