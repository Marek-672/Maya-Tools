"""Makes a reference movie (three takes of a made-up line, room noise between) and the shot's sound."""
import os
import subprocess
import wave

import numpy as np

SR = 16000


def _wav(path, a):
    w = wave.open(path, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((np.clip(a, -1, 1) * 32000).astype("<i2").tobytes())
    w.close()


def line(seed, seconds=3.0):
    """Speech-like: noise in the voice band, in syllable-long bursts."""
    r = np.random.RandomState(seed)
    n = int(SR * seconds)
    x = np.fft.rfft(r.randn(n))
    f = np.fft.rfftfreq(n, 1.0 / SR)
    x[(f < 300) | (f > 3500)] = 0
    a = np.fft.irfft(x, n)
    env = np.repeat(r.rand(int(seconds * 8)) * (r.rand(int(seconds * 8)) > 0.35), SR // 8)
    a = a[:len(env)] * env
    return (a / max(1e-6, abs(a).max()) * 0.7).astype(np.float32)


def make(folder, ffmpeg, name="clip", starts=(2.0, 8.0, 14.0), total=19.0, seed=1, size="640x360", sound=True):
    os.makedirs(folder, exist_ok=True)
    shot = os.path.join(folder, "shot_line.wav")
    ln = line(1)
    _wav(shot, ln)
    r = np.random.RandomState(seed + 50)
    a = r.randn(int(SR * total)).astype(np.float32) * 0.004
    for s in starts:
        i = int(s * SR)
        a[i:i + len(ln)] += ln * 0.5
    wav = os.path.join(folder, name + ".wav")
    _wav(wav, a)
    mov = os.path.join(folder, name + ".mp4")
    args = [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=%s:rate=30:duration=%s" % (size, total)]
    args += ["-i", wav, "-c:a", "aac"] if sound else []
    subprocess.check_call(args + ["-c:v", "mpeg4", "-q:v", "6", "-shortest", mov])
    return mov, shot
