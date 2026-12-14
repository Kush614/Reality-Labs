"""Synthesized cinematic trailer score, timed to timeline.json. A minor, 100 BPM."""
import json, numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 44100
T = json.load(open(__file__.replace('score.py', 'timeline.json')))
start = {}; t = 0.0
for s in T['segments']:
    start[s['id']] = t; t += s['dur']
TOTAL = T['total']
N = int(TOTAL * SR) + SR * 4
L = np.zeros(N); R = np.zeros(N)
rng = np.random.default_rng(7)
BEAT = 0.6  # 100 BPM

def tt(d): return np.arange(int(d * SR)) / SR
def hz(midi): return 440.0 * 2 ** ((midi - 69) / 12)
def env(d, a=0.01, dec=None, rel=0.05):
    x = tt(d); e = np.minimum(1, x / max(a, 1e-4))
    if dec: e = e * np.exp(-x / dec)
    r = int(rel * SR)
    if r and r < len(e): e[-r:] *= np.linspace(1, 0, r)
    return e
def add(t0, sig, gain=1.0, pan=0.0):
    i = int(t0 * SR)
    if i >= N or i + len(sig) <= 0: return
    if i < 0: sig = sig[-i:]; i = 0
    sig = sig[:N - i]
    L[i:i + len(sig)] += sig * gain * np.sqrt((1 - pan) / 2) * 1.414
    R[i:i + len(sig)] += sig * gain * np.sqrt((1 + pan) / 2) * 1.414
def lp(x, f, o=2): return signal.sosfilt(signal.butter(o, min(f, SR / 2 - 100), 'low', fs=SR, output='sos'), x)
def hp(x, f, o=2): return signal.sosfilt(signal.butter(o, f, 'high', fs=SR, output='sos'), x)
def bp(x, a, b, o=2): return signal.sosfilt(signal.butter(o, [a, b], 'band', fs=SR, output='sos'), x)
def saw(f, d, det=0.0):
    x = tt(d); ph = rng.random()
    return signal.sawtooth(2 * np.pi * (f * 2 ** (det / 1200)) * x + ph * 6.28)
def sweep_filter(x, f0, f1, kind='low', chunk=1024):
    out = np.zeros_like(x); n = len(x); zi = None; prev = None
    for k in range(0, n, chunk):
        fr = k / max(1, n - 1); f = f0 * (f1 / f0) ** fr
        if kind == 'low': sos = signal.butter(2, min(f, SR / 2 - 200), 'low', fs=SR, output='sos')
        else: sos = signal.butter(2, [max(30, f * 0.7), min(SR / 2 - 200, f * 1.4)], 'band', fs=SR, output='sos')
        if zi is None: zi = signal.sosfilt_zi(sos) * 0
        out[k:k + chunk], zi = signal.sosfilt(sos, x[k:k + chunk], zi=zi)
    return out

# ---------------- instruments ----------------
def braam(t0, notes=(33, 45, 40, 52), d=4.5, g=1.0):
    x = tt(d); sig = np.zeros(len(x))
    for m in notes:
        for det in (-9, -3, 4, 10): sig += saw(hz(m), d, det)
    bright = lp(sig, 2600); dark = lp(sig, 260)
    open_ = np.clip(1 - x / 1.6, 0, 1) ** 1.5
    s = (bright * open_ + dark * (1 - open_)) * env(d, 0.04, 2.2, 0.4)
    s = np.tanh(s * 0.35)
    add(t0, s, 0.42 * g, -0.25); add(t0 + 0.012, s, 0.42 * g, 0.25)
    boom(t0, g); impact(t0, g)
def boom(t0, g=1.0, d=3.0):
    x = tt(d); f = 38 + 60 * np.exp(-x * 9)
    add(t0, np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x / 1.1) * 0.9 * g)
def impact(t0, g=1.0):
    x = tt(1.4); n = lp(rng.standard_normal(len(x)), 1800) * np.exp(-x / 0.25)
    add(t0, n, 0.35 * g, -0.3); add(t0, lp(rng.standard_normal(len(x)), 1800) * np.exp(-x / 0.25), 0.35 * g, 0.3)
def riser(t0, d, g=1.0):
    x = tt(d); n = rng.standard_normal(len(x))
    s = sweep_filter(n, 200, 7000, 'band') * (x / d) ** 2.2
    tone = np.sin(2 * np.pi * np.cumsum(110 * 2 ** (3 * x / d)) / SR) * (x / d) ** 3 * 0.25
    add(t0, s * 0.55 * g, 0.0, -0.4); add(t0, sweep_filter(rng.standard_normal(len(x)), 200, 7000, 'band') * (x / d) ** 2.2 * 0.55 * g, 0.0, 0.4)
    add(t0, tone * g)
def rev_cymbal(t_hit, d=2.0, g=1.0):
    x = tt(d); s = hp(rng.standard_normal(len(x)), 4000) * (x / d) ** 4
    add(t_hit - d, s, 0.35 * g, -0.2); add(t_hit - d, hp(rng.standard_normal(len(x)), 4000) * (x / d) ** 4, 0.35 * g, 0.2)
def taiko(t0, g=1.0, pan=0.0):
    x = tt(0.9); f = 52 + 45 * np.exp(-x * 25)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x / 0.28)
    skin = bp(rng.standard_normal(len(x)), 90, 600) * np.exp(-x / 0.07)
    add(t0, np.tanh((body + skin * 0.6) * 1.5) * 0.55 * g, pan=pan)
def kick(t0, g=1.0):
    x = tt(0.45); f = 45 + 110 * np.exp(-x * 40)
    add(t0, np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x / 0.16) * 0.6 * g)
def snare(t0, g=1.0):
    x = tt(0.35); n = bp(rng.standard_normal(len(x)), 1200, 6000) * np.exp(-x / 0.09)
    tone = np.sin(2 * np.pi * 190 * x) * np.exp(-x / 0.05)
    add(t0, (n * 0.8 + tone * 0.4) * 0.32 * g)
def hat(t0, g=1.0, pan=0.3):
    x = tt(0.08); add(t0, hp(rng.standard_normal(len(x)), 7500) * np.exp(-x / 0.018) * 0.12 * g, pan=pan)
def pluck(t0, m, d=2.2, g=1.0, pan=0.0):
    x = tt(d); f = hz(m)
    s = (np.sin(2 * np.pi * f * x) + 0.35 * np.sin(4 * np.pi * f * x) + 0.12 * np.sin(6 * np.pi * f * x)) * np.exp(-x / 0.7)
    add(t0, s * env(d, 0.004, None, 0.2) * 0.22 * g, pan=pan)
def ping(t0, g=1.0):
    x = tt(3.5); f = 1320
    s = sum(a * np.sin(2 * np.pi * f * r * x) for r, a in ((1, 1), (2.76, .5), (5.4, .25))) * np.exp(-x / 0.9)
    add(t0, s * 0.05 * g, pan=rng.uniform(-.6, .6))
def pad(t0, d, notes, g=1.0, cut=1100):
    sig = sum(saw(hz(m), d, det) for m in notes for det in (-6, 0, 7))
    s = lp(sig, cut) * env(d, min(1.2, d / 3), None, min(1.2, d / 3))
    add(t0, s * 0.045 * g, pan=-0.35); add(t0 + 0.017, s * 0.045 * g, pan=0.35)
def drone(t0, d, g=1.0):
    x = tt(d)
    s = (np.sin(2 * np.pi * 55 * x) + 0.6 * np.sin(2 * np.pi * 82.41 * x + 1) + 0.35 * lp(saw(55, d), 300)) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.11 * x))
    add(t0, s * env(d, 3.0, None, 2.0) * 0.16 * g)
def arp_note(t0, m, g=1.0, pan=0.0):
    d = 0.22; s = lp(signal.square(2 * np.pi * hz(m) * tt(d)) * 0.5 + saw(hz(m), d) * 0.5, 2400) * env(d, 0.003, 0.07, 0.03)
    add(t0, s * 0.07 * g, pan=pan); add(t0 + 0.225, s * 0.03 * g, pan=-pan)  # dotted echo
def stacc(t0, m, g=1.0):
    d = 0.2; s = lp(sum(saw(hz(m), d, det) for det in (-8, 0, 8)), 3000) * env(d, 0.005, 0.06, 0.03)
    add(t0, s * 0.07 * g, pan=rng.uniform(-.3, .3))
def bass(t0, m, d, g=1.0):
    s = lp(saw(hz(m), d) + 0.5 * np.sin(2 * np.pi * hz(m) * tt(d)), 500) * env(d, 0.005, 0.18, 0.04)
    add(t0, s * 0.22 * g)
def brass(t0, notes, d=2.4, g=1.0):
    x = tt(d); sig = sum(saw(hz(m), d, det) for m in notes for det in (-5, 5))
    s = lp(sig, 1500) * env(d, 0.5, None, 0.8); s = np.tanh(s * 0.4)
    add(t0, s * 0.11 * g, -0.2); add(t0 + 0.01, s * 0.11 * g, 0.2)
def choir(t0, d, notes, g=1.0):
    sig = sum(saw(hz(m), d, det) for m in notes for det in (-10, 0, 10))
    s = (bp(sig, 600, 900) + 0.7 * bp(sig, 1000, 1400) + 0.3 * bp(sig, 2400, 2800)) * env(d, 1.0, None, 1.0)
    add(t0, s * 0.06 * g, -0.4); add(t0 + 0.02, s * 0.06 * g, 0.4)

# chords (midi): Am F C G — root octave 2 voicing
CH = [(45, 48, 52), (41, 45, 48), (48, 52, 55), (43, 47, 50)]
BAR = BEAT * 4
def chord_at(t): return CH[int(t / (BAR * 2)) % 4]

S = start
# ---------- 0–16: cold open ----------
drone(0, S['title'] + 0.5)
for k, m in enumerate([69, 72, 76, 74, 72, 69, 67, 64]):
    pluck(1.0 + k * 1.8, m, g=0.9, pan=(-0.3 if k % 2 else 0.3))
for k in range(6): ping(0.5 + k * 2.4)
for k, tb in enumerate(np.cumsum([1.2, 1.1, 1.0, 0.9, 0.8, 0.7, 0.6, 0.55, 0.5])):  # accelerating heartbeat
    if 8 + tb < S['title'] - 0.3: kick(8 + tb, 0.6 + k * 0.05)
riser(S['title'] - 3.0, 3.0, 0.9); rev_cymbal(S['title'], 2.0)
# ---------- title ----------
braam(S['title'], g=1.1)
# ---------- 21–123.4: build under the story ----------
t0, t1 = S['hero'], S['ch2']
t = t0
while t < t1 - 0.01:
    ch = chord_at(t - t0); pad(t, BAR * 2, [m + 12 for m in ch], g=1.0 if t > S['p_street'] else 0.8)
    pat = [ch[0] + 24, ch[1] + 24, ch[2] + 24, ch[1] + 24 + 12]
    for i in range(32):  # 16ths over 2 bars
        tn = t + i * BEAT / 4
        if tn >= t1: break
        arp_note(tn, pat[i % 4], g=0.8 if t < S['ch1'] else 0.65, pan=0.25 if i % 2 else -0.25)
    if t >= S['ch1']:
        for b in range(8):
            tb = t + b * BEAT
            if tb >= t1: break
            if b % 2 == 0: taiko(tb, 0.55 if t < S['p_street'] else 0.75)
            if t >= S['p_street']: bass(tb, ch[0] - 12, BEAT * 0.9, 0.8)
    t += BAR * 2
braam(S['ch1'], (33, 45), 3.0, 0.55)
for k in range(4): ping(S['ch1'] + k * 0.75, 1.4)
for tb in (S['phones'], S['p_mont']): impact(tb, 0.6)
riser(S['ch2'] - 3.4, 3.4, 1.0); rev_cymbal(S['ch2'], 2.4, 1.2)
# ---------- 123.4–194.4: the drop ----------
braam(S['ch2'], g=1.2)
t0, t1 = S['verdict'], S['montage']
t = S['ch2'] + BAR  # let the braam ring one bar
while t < t1 - 0.01:
    ch = chord_at(t - S['ch2'])
    pad(t, BAR * 2, [m + 12 for m in ch], g=1.1, cut=1600)
    if int((t - S['ch2']) / (BAR * 2)) % 2 == 0: brass(t, [ch[0], ch[1] + 12, ch[2]], BAR * 1.4, 0.9)
    for b in range(8):
        tb = t + b * BEAT
        if tb >= t1: break
        kick(tb, 0.75)
        if b % 2: snare(tb, 0.8)
        if b in (0, 3, 5): taiko(tb + BEAT / 2, 0.6, pan=-0.3); taiko(tb, 0.7, pan=0.3)
        for e in range(2): stacc(tb + e * BEAT / 2, ch[0] + 24 if e == 0 else ch[2] + 12, 0.9); bass(tb + e * BEAT / 2, ch[0] - 12, BEAT / 2 * 0.9, 0.85)
        for q in range(4): hat(tb + q * BEAT / 4, 0.8 if q % 2 else 0.4, pan=0.3 if q % 2 else -0.3)
        for i in range(4): arp_note(tb + i * BEAT / 4, [ch[0] + 36, ch[2] + 24, ch[1] + 24, ch[2] + 24][i], 0.45)
    t += BAR * 2
braam(S['verdict'] + 4.0, (33, 45, 52), 3.0, 0.8)   # score slam
braam(S['ch3'], (33, 45), 3.0, 0.7)
for tb in (S['hub'], S['teams'], S['chat'], S['biz'], S['uses']): impact(tb, 0.5)
choir(S['biz'], S['montage'] - S['biz'], [57, 60, 64], 1.0)
riser(S['montage'] - 3.0, 3.0, 1.1); rev_cymbal(S['montage'], 2.0)
# ---------- 194.4–200.4: climax montage ----------
t = S['montage']
for k in range(5):
    tb = S['montage'] + k * 1.2
    braam(tb, (33, 45) if k % 2 == 0 else (36, 48), 1.4, 0.55)
    for b in range(2):
        taiko(tb + b * BEAT, 1.0, -0.2); taiko(tb + b * BEAT + BEAT / 2, 0.7, 0.2); snare(tb + b * BEAT + BEAT / 2, 0.9)
        for q in range(4): hat(tb + b * BEAT + q * BEAT / 4, 0.8)
choir(S['montage'], 6.5, [57, 60, 64, 69], 1.6); brass(S['montage'], [45, 52, 57, 60], 6.0, 1.4)
# ---------- end card ----------
braam(S['end'], (21, 33, 45, 52, 57), 7.0, 1.4)
choir(S['end'], 9.0, [57, 64, 69, 72], 1.2); pad(S['end'], 10.0, [57, 60, 64, 69], 1.4, 2000)
for k, m in enumerate([81, 76, 72, 69]): pluck(S['end'] + 2.0 + k * 1.2, m, 3.0, 0.8)
boom(S['end'] + 6.0, 0.8)

# ---------- reverb + master ----------
d = 2.8; x = tt(d)
irL = rng.standard_normal(len(x)) * np.exp(-x / 0.55); irR = rng.standard_normal(len(x)) * np.exp(-x / 0.55)
irL = lp(irL, 6000); irR = lp(irR, 6000); irL /= np.sqrt((irL ** 2).sum()); irR /= np.sqrt((irR ** 2).sum())
wetL = signal.fftconvolve(L, irL)[:N]; wetR = signal.fftconvolve(R, irR)[:N]
L2 = L + 0.32 * wetL; R2 = R + 0.32 * wetR
L2 = hp(L2, 28); R2 = hp(R2, 28)
end = int(TOTAL * SR); fade = int(3.0 * SR)
for ch in (L2, R2):
    ch[end - fade:end] *= np.linspace(1, 0, fade); ch[end:] = 0
mix = np.stack([L2, R2], 1)[:end]
mix = np.tanh(mix / np.percentile(np.abs(mix), 99.9) * 0.9)
mix = mix / np.abs(mix).max() * 0.89
wavfile.write(__file__.replace('score.py', 'score.wav'), SR, (mix * 32767).astype(np.int16))
print('ok', mix.shape[0] / SR, 's')
