"""A Windows device that only takes its own mix format (WASAPI shared mode):
32-bit float, its own rate and channel count (8 on an HDMI / 7.1 output).
A user report (b28, Windows 11, Maya 2027): "no audio output: default output
device doesn't accept 44100 Hz/1 ch". The player now converts the sound to
the device's own format instead of going silent."""
import os, sys, types, array, math, struct
TESTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TESTS))

started = {}
class Fmt:
    Int16, Int32, Float, UInt8 = "Int16", "Int32", "Float", "UInt8"
    def __init__(s): s.r, s.c, s.f = 0, 0, "Int16"
    def setSampleRate(s, r): s.r = r
    def setChannelCount(s, c): s.c = c
    def setSampleFormat(s, f): s.f = f
    def sampleRate(s): return s.r
    def channelCount(s): return s.c
    def sampleFormat(s): return s.f
MIX = (48000, 8, "Float")
class Device:
    honest = True
    def isNull(s): return False
    def description(s): return "Speakers (HDMI, 7.1)"
    def isFormatSupported(s, f): return Device.honest and (f.r, f.c, f.f) == MIX
    def preferredFormat(s):
        f = Fmt(); f.setSampleRate(MIX[0]); f.setChannelCount(MIX[1]); f.setSampleFormat(MIX[2]); return f
class Sink:
    def __init__(s, dev, fmt): started["fmt"] = (fmt.r, fmt.c, fmt.f)
    def stop(s): pass
    def start(s, buf): started["buf"] = buf
class Buffer:
    def __init__(s): s.d, s.at, s.open_ = b"", 0, False
    def setData(s, d): s.d = bytes(d)
    def open(s, mode): s.open_ = True
    def isOpen(s): return s.open_
    def close(s): s.open_ = False
    def seek(s, o): s.at = o
qm = types.SimpleNamespace(QAudioFormat=Fmt, QAudioSink=Sink,
                           QMediaDevices=types.SimpleNamespace(defaultAudioOutput=lambda: Device()))
qc = types.SimpleNamespace(QBuffer=Buffer, QByteArray=bytes, QIODevice=types.SimpleNamespace(ReadOnly=1))
pyside = types.ModuleType("PySide6"); pyside.QtCore = qc; pyside.QtMultimedia = qm
sys.modules.update({"PySide6": pyside, "PySide6.QtCore": qc, "PySide6.QtMultimedia": qm})
from bgcache import audio
assert audio.QT6

# the reported case: a 44100 Hz mono dialogue track
rate = 44100
mono = array.array("h", [int(16000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(rate)]).tobytes()
snd = audio.Sound()
snd.set_pcm(mono, 1, rate, 24.0)
assert snd.backend is not None and snd.status == "sound on", snd.status
assert started["fmt"] == MIX, started
name = snd.backend.name
assert "44100 -> 48000" in name and "mono -> 8 ch" in name and "32-bit float" in name, name
assert len(snd.backend.buffer.d) == 48000 * 8 * 4, len(snd.backend.buffer.d)
print("ok: 44100 Hz mono plays on a device that only takes 48000 Hz / 8 ch / float (was 'no audio output')")

# the sound lands in front left and right, silence in the other six; values right
f = array.array("f"); f.frombytes(snd.backend.buffer.d[:48000 * 8 * 4])
frame = 1200                                   # 25 ms in
fl, fr = f[frame * 8], f[frame * 8 + 1]
assert abs(fl - fr) < 1e-6 and max(abs(v) for v in f[:48000 * 8:8]) > 0.45
assert all(f[frame * 8 + c] == 0.0 for c in range(2, 8))
print("ok: mono goes to front left + right, the other six channels stay silent, float values in -1..1")

snd.play(12.0)                                 # 0.5 s
assert snd.backend.buffer.at == 24000 * 8 * 4, snd.backend.buffer.at
print("ok: playing from frame 12 lands at 0.5 s in the converted sound")
snd.scrub(6.0)
assert abs(len(started["buf"].d) // 32 - 2000) <= 1, len(started["buf"].d)
print("ok: scrubbing converts that frame's sound too")

# Qt says no to EVERY format (even the device's own): use the device's own
# format anyway, rather than going silent
Device.honest = False
MIX = (48000, 2, "Float")
snd = audio.Sound()
snd.set_pcm(mono, 1, rate, 24.0)
assert snd.backend is not None and snd.status == "sound on", snd.status
assert started["fmt"] == MIX and len(snd.backend.buffer.d) == 48000 * 2 * 4
print("ok: when the device refuses everything, its own (preferred) format is used")

# stereo 16-bit stays untouched where the device takes it (no needless conversion)
Device.honest = True
MIX = (44100, 2, "Int16")
st = array.array("h", [0, 0] * 100).tobytes()
snd = audio.Sound()
snd.set_pcm(st, 2, 44100, 24.0)
assert started["fmt"] == MIX and "converted" not in snd.backend.name and "as " not in snd.backend.name
print("ok: a device that takes the sound as it is gets it unconverted")

# sample formats and channel layouts, also without numpy
for kind, n in (("Int32", 4), ("Float", 4), ("UInt8", 1)):
    out = audio.to_sample_format(struct.pack("<hh", -32768, 16384), kind)
    assert len(out) == 2 * n, kind
assert struct.unpack("<ii", audio.to_sample_format(struct.pack("<hh", -32768, 16384), "Int32")) == (-2147483648, 1073741824)
assert audio.to_sample_format(struct.pack("<hh", -32768, 32767), "UInt8") == bytes([0, 255])
s51 = audio.convert_channels(struct.pack("<hh", 100, -200), 2, 6)
assert struct.unpack("<6h", s51) == (100, -200, 0, 0, 0, 0)
real_numpy = sys.modules.get("numpy")
sys.modules["numpy"] = None                    # import numpy -> ImportError
try:
    assert struct.unpack("<ff", audio.to_sample_format(struct.pack("<hh", -32768, 16384), "Float")) == (-1.0, 0.5)
    assert struct.unpack("<ii", audio.to_sample_format(struct.pack("<hh", -32768, 16384), "Int32")) == (-2147483648, 1073741824)
finally:
    if real_numpy is not None:
        sys.modules["numpy"] = real_numpy
    else:
        del sys.modules["numpy"]
print("ok: Int32 / float / 8-bit conversion and 5.1 channel layout (with and without numpy)")

# the failure message says what the device wants, for the next report
MIX = (48000, 2, "Weird")
Device.honest = True
try:
    audio._QtBackend(mono, 1, rate)
    raise AssertionError("should have failed")
except RuntimeError as error:
    assert "it prefers 48000 Hz/2 ch" in str(error), error
print("ok: if nothing works, the log says the device's own format")
