"""Sound for the check area: playback and Maya-style scrubbing.

Works like bgcache's player (same approach, same author): ONE sound output for the
window, opened once in a format the device accepts; playing and scrubbing restart that
same output with new data. A scrub plays one frame of sound with 3 ms fades, only when
the frame changes. Devices that only take their own rate or stereo are handled when the
output is opened. Without Qt Multimedia the player still runs, silently, and says so.
"""
import shutil
import subprocess
import sys
import threading
import time
import wave

import numpy as np

from .qt import QtCore, QT6

try:
    if QT6:
        from PySide6 import QtMultimedia
    else:
        from PySide2 import QtMultimedia
except Exception:  # pragma: no cover
    QtMultimedia = None

RATE = 48000


def read_stereo(path):
    w = wave.open(path, "rb")
    n, ch, sw, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
    raw = w.readframes(n)
    w.close()
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    a = a.reshape(-1, ch)
    if ch == 1:
        a = np.repeat(a, 2, axis=1)
    elif ch > 2:
        a = a[:, :2]
    if sr != RATE and len(a):
        x = np.arange(0, len(a), sr / float(RATE))
        a = np.stack([np.interp(x, np.arange(len(a)), a[:, c]) for c in range(2)], axis=1).astype(np.float32)
    return a


def fade(a, ms=3.0):
    n = min(len(a) // 2, int(RATE * ms / 1000.0))
    if n > 0:
        a = a.copy()
        ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
        a[:n] *= ramp
        a[-n:] *= ramp[::-1]
    return a


class _Pipe(object):
    """Fallback when Qt can't play (some Linux Mayas): paplay / aplay fed raw 16-bit stereo."""

    def __init__(self):
        if shutil.which("paplay"):
            self.cmd = ["paplay", "--raw", "--format=s16le", "--rate=%d" % RATE, "--channels=2",
                        "--latency-msec=40"]
        elif shutil.which("aplay"):
            self.cmd = ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(RATE), "-c", "2"]
        else:
            raise RuntimeError("no paplay or aplay")
        self.name = self.cmd[0]
        self.proc = None

    def play(self, stereo):
        self.stop()
        data = (np.clip(stereo, -1, 1) * 32767).astype("<i2").tobytes()
        self.proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        proc = self.proc

        def feed():
            try:
                proc.stdin.write(data)
                proc.stdin.close()
            except Exception:
                pass
        threading.Thread(target=feed, daemon=True).start()

    def stop(self):
        if self.proc is not None:
            try:
                self.proc.kill()
            except Exception:
                pass
            self.proc = None


class Player(QtCore.QObject):
    """One sound output for the window. Reopens itself when the output device changes
    (sleep, a headset reconnecting) and falls back to paplay / aplay on Linux."""

    def __init__(self, parent=None):
        super(Player, self).__init__(parent)
        self.available = QtMultimedia is not None
        self.reason = "" if self.available else "Qt Multimedia isn't available in this Maya, so playback is silent."
        self._pipe = None
        self._dev_id = None
        self._devs = None
        self.backend = ""
        self._sink = None
        self._fmt = None
        self._rate = RATE
        self._ch = 2
        self._float = False
        self._main = QtCore.QBuffer()
        self._scrub = QtCore.QBuffer()
        self._t0 = None
        if self.available:
            self._open()
            if QT6 and self._sink is not None:
                try:
                    self._devs = QtMultimedia.QMediaDevices(self)
                    self._devs.audioOutputsChanged.connect(self._reopen)
                except Exception:
                    self._devs = None
        if self._sink is None:
            self._try_pipe()

    def _try_pipe(self):
        if sys.platform.startswith("win"):
            return
        try:
            self._pipe = _Pipe()
            self.available = True
            self.reason = ""
            self.backend = self._pipe.name
        except Exception:
            self._pipe = None

    def _current_id(self):
        try:
            if QT6:
                return bytes(QtMultimedia.QMediaDevices.defaultAudioOutput().id())
            return QtMultimedia.QAudioDeviceInfo.defaultOutputDevice().deviceName()
        except Exception:
            return None

    def _reopen(self):
        """The default output changed or broke: close the old one and open the new default."""
        if QtMultimedia is None:
            return
        if self._sink is not None:
            try:
                self._sink.stop()
            except Exception:
                pass
        self._sink = None
        self.available = True
        self.reason = ""
        self._open()
        if self._sink is None:
            self._try_pipe()

    def _check_device(self):
        """Before each play: a different default device (headset reconnected after sleep)
        or a sink in error means the old output is dead."""
        if QtMultimedia is None or self._pipe is not None and self._sink is None:
            return
        bad = self._sink is None
        if not bad:
            try:
                bad = self._sink.error() != QtMultimedia.QAudio.Error.NoError if QT6 else \
                    self._sink.error() != QtMultimedia.QAudio.NoError
            except Exception:
                bad = False
        now = time.time()
        if not bad and self._dev_id is not None and now - getattr(self, "_last_check", 0) > 1.0:
            self._last_check = now
            bad = self._current_id() != self._dev_id
        if bad:
            self._reopen()

    def _open(self):
        try:
            if QT6:
                dev = QtMultimedia.QMediaDevices.defaultAudioOutput()
                if dev.isNull():
                    raise RuntimeError("no sound output device")
                pref = dev.preferredFormat()
                chosen = None
                for rate in (RATE, pref.sampleRate()):
                    for ch in (2, 1, pref.channelCount()):
                        for sf in (QtMultimedia.QAudioFormat.SampleFormat.Int16, QtMultimedia.QAudioFormat.SampleFormat.Float):
                            f = QtMultimedia.QAudioFormat()
                            f.setSampleRate(rate)
                            f.setChannelCount(ch)
                            f.setSampleFormat(sf)
                            if dev.isFormatSupported(f):
                                chosen = f
                                break
                        if chosen:
                            break
                    if chosen:
                        break
                if chosen is None:
                    raise RuntimeError("the sound device refused every format tried")
                self._sink = QtMultimedia.QAudioSink(dev, chosen)
                self._float = chosen.sampleFormat() == QtMultimedia.QAudioFormat.SampleFormat.Float
            else:
                info = QtMultimedia.QAudioDeviceInfo.defaultOutputDevice()
                chosen = None
                for rate in (RATE, info.preferredFormat().sampleRate()):
                    for ch in (2, 1):
                        f = QtMultimedia.QAudioFormat()
                        f.setSampleRate(rate)
                        f.setChannelCount(ch)
                        f.setSampleSize(16)
                        f.setCodec("audio/pcm")
                        f.setByteOrder(QtMultimedia.QAudioFormat.LittleEndian)
                        f.setSampleType(QtMultimedia.QAudioFormat.SignedInt)
                        if info.isFormatSupported(f):
                            chosen = f
                            break
                    if chosen:
                        break
                if chosen is None:
                    raise RuntimeError("the sound device refused every format tried")
                self._sink = QtMultimedia.QAudioOutput(info, chosen)
            self._fmt = chosen
            self._rate = chosen.sampleRate()
            self._ch = chosen.channelCount()
            self._dev_id = self._current_id()
            self._pipe = None
            self.backend = "Qt"
        except Exception as e:
            self.available = False
            self._sink = None
            self.reason = "Sound didn't start (%s); playback is silent." % e

    def _encode(self, stereo):
        a = stereo
        if self._rate != RATE and len(a):
            x = np.arange(0, len(a), RATE / float(self._rate))
            a = np.stack([np.interp(x, np.arange(len(a)), a[:, c]) for c in range(2)], axis=1).astype(np.float32)
        if self._ch == 1:
            a = a.mean(axis=1, keepdims=True)
        elif self._ch > 2:
            a = np.concatenate([a, np.zeros((len(a), self._ch - 2), np.float32)], axis=1)
        a = np.clip(a, -1, 1)
        if self._float:
            return a.astype("<f4").tobytes()
        return (a * 32767).astype("<i2").tobytes()

    def _start(self, buf, stereo):
        self._sink.stop()
        if buf.isOpen():
            buf.close()
        buf.setData(QtCore.QByteArray(self._encode(stereo)))
        buf.open(QtCore.QIODevice.ReadOnly)
        self._sink.start(buf)

    def play(self, stereo):
        """Play a float32 (n, 2) 48 kHz buffer from the start. True if sound is playing."""
        self._t0 = time.time()
        if stereo is None or not len(stereo):
            return False
        self._check_device()
        if self._sink is None and self._pipe is not None:
            try:
                self._pipe.play(stereo)
                self._t0 = time.time()
                return True
            except Exception as e:
                self.reason = "Sound didn't play (%s)." % e
                return False
        if not self.available or self._sink is None:
            return False
        for attempt in (0, 1):
            try:
                self._start(self._main, stereo)
                self._t0 = time.time()
                return True
            except Exception as e:
                self.reason = "Sound didn't play (%s)." % e
                if attempt == 0:
                    self._reopen()
                    if self._sink is None:
                        break
        return False

    def scrub(self, stereo):
        """One frame of sound, faded at both ends, on the same output (Maya-style scrub)."""
        if stereo is None or not len(stereo):
            return
        self._check_device()
        if self._sink is None and self._pipe is not None:
            try:
                self._pipe.play(fade(stereo))
            except Exception:
                pass
            return
        if not self.available or self._sink is None:
            return
        try:
            self._start(self._scrub, fade(stereo))
        except Exception:
            pass

    def elapsed(self):
        return (time.time() - self._t0) if self._t0 else 0.0

    def stop(self):
        if self._pipe is not None:
            self._pipe.stop()
        if self._sink is not None:
            try:
                self._sink.stop()
            except Exception:
                pass
        self._t0 = None
