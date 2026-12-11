"""
Procedural soundtrack for "روباه حیله گر" (The Cunning Fox), 30 s, synced to the shot list in fox_scene.py.

Usage: python3 soundtrack.py OUT.wav
Everything is synthesized with numpy/scipy: no samples or recordings are used.
"""
import sys

import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve

SR = 44100
DUR = 30.0
N = int(SR * DUR)
rng = np.random.default_rng(11)
t_all = np.arange(N) / SR


def midi(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env_adsr(n, a, d, s, r, sr=SR):
    a, d, r = int(a * sr), int(d * sr), int(r * sr)
    e = np.full(n, s, dtype=np.float64)
    e[:a] = np.linspace(0, 1, a, endpoint=False) if a else e[:a]
    e[a:a + d] = np.linspace(1, s, max(0, min(d, n - a)), endpoint=False)[:max(0, min(d, n - a))]
    if r:
        e[-r:] *= np.linspace(1, 0, r)
    return e


def lp(x, f, order=2):
    return sosfilt(butter(order, f, 'low', fs=SR, output='sos'), x)


def hp(x, f, order=2):
    return sosfilt(butter(order, f, 'high', fs=SR, output='sos'), x)


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], 'band', fs=SR, output='sos'), x)


def place(buf, sig, start, pan=0.0):
    i = int(start * SR)
    if i >= N:
        return
    sig = sig[:N - i]
    gl, gr = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    buf[0, i:i + len(sig)] += sig * gl
    buf[1, i:i + len(sig)] += sig * gr


def supersaw(freq, dur, detune=0.006, voices=5):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    out = np.zeros(n)
    for v in range(voices):
        f = freq * (1 + detune * (v - voices // 2))
        ph = rng.uniform(0, 1)
        out += 2 * ((tt * f + ph) % 1.0) - 1
    return out / voices


def pad_chord(notes, start, dur, gain=0.08, cutoff=1400, pan_spread=0.5):
    out = np.zeros((2, N))
    for k, m in enumerate(notes):
        s = supersaw(midi(m), dur)
        s = lp(s, cutoff, 4)
        s *= env_adsr(len(s), 1.2, 0.5, 0.85, 1.2)
        place(out, s * gain, start, pan=(k / max(1, len(notes) - 1) - 0.5) * 2 * pan_spread)
    return out


def pluck(freq, dur=0.35, bright=3000):
    """Karplus-Strong plucked string (pizzicato feel)."""
    n = int(dur * SR)
    period = int(SR / freq)
    buf = rng.uniform(-1, 1, period)
    out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % period]
        buf[i % period] = 0.5 * (buf[i % period] + buf[(i + 1) % period]) * 0.996
    out = lp(out, bright)
    return out * np.linspace(1, 0, n) ** 1.5


def chirp(f0, f1, dur, vib=0.0):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    f = np.geomspace(f0, f1, n) * (1 + vib * np.sin(2 * np.pi * 35 * tt))
    ph = 2 * np.pi * np.cumsum(f) / SR
    e = np.sin(np.pi * np.linspace(0, 1, n)) ** 2
    return np.sin(ph) * e


def bird_song(start, length, density, pan, base):
    out = np.zeros((2, N))
    tcur = start
    while tcur < start + length:
        kind = rng.integers(0, 3)
        if kind == 0:
            s = chirp(base * rng.uniform(0.9, 1.2), base * rng.uniform(1.4, 1.9), rng.uniform(0.05, 0.09))
        elif kind == 1:
            s = chirp(base * rng.uniform(1.5, 1.9), base * rng.uniform(0.8, 1.0), rng.uniform(0.06, 0.12), vib=0.03)
        else:
            s = np.concatenate([chirp(base * 1.3, base * 1.6, 0.035), np.zeros(int(0.02 * SR)),
                                chirp(base * 1.3, base * 1.7, 0.035)])
        place(out, s * rng.uniform(0.05, 0.09), tcur, pan + rng.uniform(-0.2, 0.2))
        tcur += rng.exponential(1.0 / density) + 0.06
    return out


def noise_burst(dur, lo, hi, attack=0.02, decay=None):
    n = int(dur * SR)
    s = bp(rng.uniform(-1, 1, n), lo, hi)
    e = np.minimum(1, np.arange(n) / max(1, attack * SR))
    e *= np.exp(-np.arange(n) / ((decay or dur / 3) * SR))
    return s * e


def boom(dur=2.5, f0=70, f1=32):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-tt * 6)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 1.6)
    click = noise_burst(0.12, 800, 6000, 0.001, 0.03) * 0.5
    s[:len(click)] += click
    return s


def shimmer(start, dur, notes, gain=0.03):
    out = np.zeros((2, N))
    for k, m in enumerate(notes):
        n = int(dur * SR)
        tt = np.arange(n) / SR
        s = np.sin(2 * np.pi * midi(m) * tt) * (0.5 + 0.5 * np.sin(2 * np.pi * (5 + k) * tt))
        s *= env_adsr(n, 0.4, 0.3, 0.7, 1.0)
        place(out, s * gain, start + k * 0.08, pan=(-1) ** k * 0.6)
    return out


def reverb(x, seconds=2.2, mix=0.28):
    n = int(seconds * SR)
    tt = np.arange(n) / SR
    ir_l = rng.normal(0, 1, n) * np.exp(-tt * 3.0)
    ir_r = rng.normal(0, 1, n) * np.exp(-tt * 3.0)
    ir_l, ir_r = lp(ir_l, 5000), lp(ir_r, 5000)
    ir_l /= np.sqrt(np.sum(ir_l ** 2))
    ir_r /= np.sqrt(np.sum(ir_r ** 2))
    wl = fftconvolve(x[0], ir_l)[:N]
    wr = fftconvolve(x[1], ir_r)[:N]
    return x * (1 - mix) + np.stack([wl, wr]) * mix * 1.6


def build():
    mix = np.zeros((2, N))
    # ---- music bed: D minor, cinematic pads
    D = 50  # D3
    prog = [(0.0, 4.0, [D, D + 3, D + 7, D + 12]),           # Dm  (opening)
            (4.0, 4.5, [D - 2, D + 2, D + 5, D + 10]),       # Bb  (birds)
            (8.5, 4.0, [D - 5, D + 2, D + 7, D + 10]),       # Gm/D (peek)
            (12.5, 5.0, [D - 4, D + 3, D + 8, D + 12]),      # Bb/A-ish tension
            (17.5, 5.0, [D, D + 3, D + 7, D + 10]),          # Dm7 (approach)
            (22.5, 3.0, [D + 1, D + 4, D + 7, D + 10]),      # dim (the eye opens)
            (27.5, 2.5, [D, D + 4, D + 7, D + 12, D + 16])]  # D major (triumph)
    for st, du, notes in prog:
        cutoff = 900 if st < 22 else 1800
        mix += pad_chord(notes, st, du + 1.0, gain=0.05, cutoff=cutoff)
    # sub bass
    for st, du, notes in prog:
        n = int((du + 0.3) * SR)
        tt = np.arange(n) / SR
        s = np.sin(2 * np.pi * midi(notes[0] - 12) * tt) * env_adsr(n, 0.3, 0.2, 0.9, 0.4) * 0.12
        place(mix, s, st)
    # ---- opening title hit + rising shimmer
    place(mix, boom() * 0.55, 0.45)
    place(mix, noise_burst(1.2, 300, 5000, 0.9, 0.4) * 0.08, -0.0 + 0.05, 0.0)
    mix += shimmer(0.5, 3.0, [D + 24, D + 27, D + 31, D + 36], 0.018)
    # ---- birds on the branch
    mix += bird_song(4.1, 4.3, 5.0, -0.4, 3200)
    mix += bird_song(4.4, 4.0, 3.0, 0.3, 4100)
    # ---- sneaky fox: tiptoe pizzicato (minor, staccato)
    sneak = [D, D + 3, D + 5, D + 6, D + 7, D + 6, D + 5, D + 3]
    beat = 0.25
    t0 = 8.6
    for i in range(int((17.4 - t0) / beat)):
        if i % 4 == 3 and t0 + i * beat < 12.5:
            continue
        m = sneak[i % len(sneak)] + (12 if (i // 8) % 2 else 0)
        place(mix, pluck(midi(m)) * 0.22, t0 + i * beat, pan=0.25 * (-1) ** i)
    # low "bum" steps under the walk
    for i in range(int((15.6 - 12.5) / 0.5)):
        place(mix, pluck(midi(D - 12), 0.4, 900) * 0.3, 12.5 + i * 0.5)
    # flop down (playing dead)
    place(mix, noise_burst(0.5, 80, 900, 0.005, 0.12) * 0.35, 16.1)
    place(mix, chirp(600, 180, 0.6) * 0.06, 15.8)  # comedic slide down
    # ---- birds descend and chatter around the fox
    mix += bird_song(17.6, 5.0, 4.0, -0.2, 3600)
    mix += bird_song(18.4, 4.6, 3.0, 0.4, 4400)
    for i in range(5):
        place(mix, noise_burst(0.35, 1500, 7000, 0.02, 0.1) * 0.05, 17.55 + i * 0.5, pan=-0.5 + 0.25 * i)
    # ---- the eye opens: suspense
    n = int(2.9 * SR)
    tt = np.arange(n) / SR
    riser = np.sin(2 * np.pi * np.cumsum(np.geomspace(200, 900, n)) / SR) * (tt / tt[-1]) ** 2 * 0.05
    riser += bp(rng.uniform(-1, 1, n), 2000, 8000) * (tt / tt[-1]) ** 3 * 0.12
    place(mix, riser, 22.55)
    place(mix, chirp(2400, 3600, 0.15) * 0.08, 23.2)   # "ting" as the eye opens
    place(mix, pluck(midi(D + 13), 0.6) * 0.25, 23.25)
    # duck everything for a breath before the pounce
    duck = np.ones(N)
    a, b = int(25.2 * SR), int(25.5 * SR)
    duck[a:b] = np.linspace(1, 0.25, b - a)
    mix *= duck
    # ---- POUNCE: whoosh + impact + panicked wings
    place(mix, noise_burst(1.1, 300, 4000, 0.35, 0.3) * 0.35, 25.1)
    place(mix, boom(1.8, 90, 40) * 0.6, 25.48)
    for i in range(26):
        place(mix, noise_burst(0.07, 800, 5000, 0.002, 0.02) * 0.12, 25.5 + i * 0.075 + rng.uniform(0, 0.03),
              pan=rng.uniform(-0.8, 0.8))
    mix += bird_song(25.5, 2.0, 9.0, 0.0, 4600)
    place(mix, boom(1.2, 60, 30) * 0.35, 26.95)  # landing thud
    # ---- finale: triumphant D major + title hit
    place(mix, boom() * 0.6, 27.75)
    mix += shimmer(27.8, 2.2, [D + 24, D + 28, D + 31, D + 36], 0.02)
    for i, m in enumerate([D + 12, D + 16, D + 19, D + 24]):
        place(mix, pluck(midi(m), 0.9, 5000) * 0.22, 27.8 + i * 0.09, pan=-0.3 + 0.2 * i)
    # ambience: soft wind + crickets bed
    wind = lp(rng.normal(0, 1, N), 400) * 0.05 * (0.7 + 0.3 * np.sin(2 * np.pi * 0.11 * t_all))
    mix += np.stack([wind, np.roll(wind, 2000)])
    mix = reverb(mix)
    # master: fade in/out + soft limiter
    fade = np.ones(N)
    fade[:int(0.25 * SR)] = np.linspace(0, 1, int(0.25 * SR))
    fade[-int(1.2 * SR):] = np.linspace(1, 0, int(1.2 * SR))
    mix *= fade
    mix = hp(mix, 25)
    peak = np.max(np.abs(mix))
    mix = np.tanh(mix / peak * 1.6) / np.tanh(1.6) * 0.9
    return mix


def write_wav(path, x):
    import wave
    data = (np.clip(x.T, -1, 1) * 32767).astype('<i2').tobytes()
    with wave.open(path, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data)


if __name__ == "__main__":
    write_wav(sys.argv[1] if len(sys.argv) > 1 else "/tmp/fox_audio.wav", build())
    print("WAV written")
