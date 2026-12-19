"""Muzică originală generată din cod, în 5 stiluri, cu variație la fiecare videoclip
(tempo, tonalitate, progresie, ritm, timbru). 100% originală, deci fără probleme
de drepturi de autor.

Stiluri (toate vesele, moi, potrivite pentru citit):
  chillhop      – pian electric cald, tobe moi, ușor „swing”
  soft_house    – house discret, bas moale, acorduri pe contratimp
  tropical      – marimba, shaker, vibe de vară
  bright_pop    – pop electronic luminos, pad-uri și bas
  sunset_synth  – synthwave luminos, arpegiu moale
"""
import numpy as np

SR = 44100
STYLES = ["chillhop", "soft_house", "tropical", "bright_pop", "sunset_synth"]



# ================================================================ blocuri de bază
def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def env(n, a=0.005, d=0.2, s=0.0, r=0.05, hold=None):
    """ADSR simplu pe n eșantioane."""
    t = np.arange(n) / SR
    hold = hold if hold is not None else n / SR
    e = np.where(t < a, t / max(a, 1e-5), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-5)))
    rel = t > hold
    e[rel] *= np.exp(-(t[rel] - hold) / max(r, 1e-5))
    return e


def osc(f, n, kind="saw", detune=0.0, phase=0.0):
    t = np.arange(n) / SR
    ph = (t * f * (1 + detune) + phase) % 1.0
    if kind == "sine":
        return np.sin(2 * np.pi * ph)
    if kind == "square":
        return np.sign(np.sin(2 * np.pi * ph)) * 0.7
    if kind == "tri":
        return 2 * np.abs(2 * ph - 1) - 1
    return 2 * ph - 1                                          # saw


def supersaw(f, n, voices=5, spread=0.012, rng=None):
    rng = rng or np.random.default_rng()
    out = np.zeros(n)
    for k in range(voices):
        d = spread * (k - (voices - 1) / 2) / max(1, (voices - 1) / 2)
        out += osc(f, n, "saw", d, rng.random())
    return out / voices


def lowpass(x, cutoff, taps=101):
    """Filtru FIR trece-jos (sinc cu fereastră)."""
    fc = min(0.49, cutoff / SR)
    m = np.arange(taps) - (taps - 1) / 2
    h = np.sinc(2 * fc * m) * np.hamming(taps)
    h /= h.sum()
    return np.convolve(x, h, mode="same")


def highpass(x, cutoff):
    return x - lowpass(x, cutoff)


def reverb(x, seconds=1.2, mix=0.25, seed=1):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    ir = rng.normal(0, 1, n) * np.exp(-np.arange(n) / (SR * seconds / 5))
    ir = lowpass(ir, 6000, 31)
    ir /= np.sqrt((ir ** 2).sum()) + 1e-9
    L = len(x) + n
    nfft = 1 << (L - 1).bit_length()
    wet = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[:len(x)]
    return x * (1 - mix) + wet * mix * 1.4


def place(track, sample, t, gain=1.0):
    s = int(t * SR)
    if s >= len(track):
        return
    e = min(len(track), s + len(sample))
    track[s:e] += sample[: e - s] * gain


# ================================================================ instrumente de percuție
def kick(rng, punch=1.0, length=0.45):
    n = int(length * SR)
    t = np.arange(n) / SR
    f = 42 + 110 * punch * np.exp(-t * 28)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7)
    click = rng.normal(0, 1, n) * np.exp(-t * 300) * 0.3
    return np.tanh((body + click) * 1.6)


def snare(rng, tone=190, length=0.3, noise=0.8):
    n = int(length * SR)
    t = np.arange(n) / SR
    nz = highpass(rng.normal(0, 1, n), 1500) * np.exp(-t * 18) * noise
    body = np.sin(2 * np.pi * tone * t) * np.exp(-t * 25)
    return nz + body * 0.6


def clap(rng):
    n = int(0.25 * SR)
    t = np.arange(n) / SR
    nz = highpass(rng.normal(0, 1, n), 1000)
    e = sum(np.exp(-np.maximum(0, t - k * 0.011) * 60) * (t >= k * 0.011) for k in range(3))
    return nz * (e * 0.4 + np.exp(-t * 14) * 0.6)


def hat(rng, open_=False):
    n = int((0.25 if open_ else 0.05) * SR)
    t = np.arange(n) / SR
    return highpass(rng.normal(0, 1, n), 7000) * np.exp(-t * (12 if open_ else 80))


def tom(rng, f=90, length=0.6):
    n = int(length * SR)
    t = np.arange(n) / SR
    ff = f * (1 + 0.5 * np.exp(-t * 20))
    return np.sin(2 * np.pi * np.cumsum(ff) / SR) * np.exp(-t * 5) + rng.normal(0, 1, n) * np.exp(-t * 60) * 0.2


def riser(rng, seconds):
    n = int(seconds * SR)
    t = np.arange(n) / SR
    nz = rng.normal(0, 1, n)
    out = np.zeros(n)
    for k in range(6):                      # filtru care se deschide treptat (în bucăți)
        a, b = k * n // 6, (k + 1) * n // 6
        out[a:b] = highpass(nz[a:b], 300 + k * 900)
    return lowpass(out, 7000, 31) * (t / seconds) ** 3 * 0.5


def impact(rng):
    n = int(1.8 * SR)
    t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * np.cumsum(35 + 60 * np.exp(-t * 6)) / SR) * np.exp(-t * 2.2)
    return np.tanh(boom * 1.5 + lowpass(rng.normal(0, 1, n), 800) * np.exp(-t * 4) * 0.6)


# ================================================================ generatorul
# Reguli (din studii despre muzica de fundal la citit și din practica video-urilor scurte):
#   instrumental · tonalitate majoră (ton pozitiv) · tempo vioi 100–120 BPM · volum și
#   intensitate MICI (tobe moi, fără zgomote bruște) · simplă și repetitivă (nu fură atenția) ·
#   intră direct în ritm, fără introducere lungă.

def _degree_quality(off):
    """Calitatea acordului pe treapta dată, în gamă majoră."""
    return "min" if off % 12 in (2, 4, 9) else "maj"


def _voicing(root, off, octave=12, seventh=True):
    q = _degree_quality(off)
    third = 3 if q == "min" else 4
    notes = [root + octave, root + third + octave, root + 7 + octave]
    if seventh:
        notes.append(root + (10 if q == "min" else 11) + octave)   # maj7 / m7: sunet cald
    return notes


PROGS = [[0, 7, 9, 5], [0, 9, 5, 7], [5, 0, 7, 9], [0, 5, 9, 7], [9, 5, 0, 7]]
PENTA = [0, 2, 4, 7, 9]                                            # pentatonica majoră


def soft_kick(rng):
    return kick(rng, punch=0.7, length=0.35) * 0.8


def shaker(rng):
    n = int(0.08 * SR)
    t = np.arange(n) / SR
    return highpass(rng.normal(0, 1, n), 5000) * np.minimum(1, t / 0.01) * np.exp(-t * 45)


def rim(rng):
    n = int(0.08 * SR)
    t = np.arange(n) / SR
    return (np.sin(2 * np.pi * 1700 * t) + 0.5 * np.sin(2 * np.pi * 820 * t)) * np.exp(-t * 70)


def marimba(f, n):
    t = np.arange(n) / SR
    return (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 4.0 * t) * np.exp(-t * 18)) * np.exp(-t * 5)


def epiano(f, n):
    t = np.arange(n) / SR
    tine = np.sin(2 * np.pi * f * t + 0.6 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 6))
    return tine * np.exp(-t * 2.2)


def pluck(f, n, bright=3000):
    return lowpass(osc(f, n, "saw") * env(n, 0.002, 0.12), bright, 61)


def generate(style, duration, seed=None):
    rng = np.random.default_rng(seed)
    if style not in STYLES:
        style = str(rng.choice(STYLES))
    bpm = {"chillhop": (98, 106), "soft_house": (114, 120), "tropical": (100, 110),
           "bright_pop": (110, 118), "sunset_synth": (104, 112)}[style]
    bpm = rng.uniform(*bpm)
    beat = 60 / bpm
    bar = beat * 4
    tonic = 48 + int(rng.integers(0, 8))                    # C3 .. G3
    prog = PROGS[int(rng.integers(0, len(PROGS)))]
    n = int((duration + 2) * SR)
    drums, music, side = np.zeros(n), np.zeros(n), np.ones(n)
    n_bars = int(np.ceil((duration + 2) / bar))
    K, Sh, R, H = soft_kick(rng), shaker(rng), rim(rng), hat(rng)
    Cl = clap(rng) * 0.6
    # motiv melodic de 2 măsuri, repetat (prinde, dar nu cere atenție)
    rhythm = [rng.random() < p for p in (0.9, 0.2, 0.6, 0.3, 0.8, 0.2, 0.5, 0.1)] * 2
    motif = [PENTA[int(rng.integers(0, 5))] + (12 if rng.random() < 0.3 else 0) for _ in range(16)]

    def duck_at(t, depth=0.35):
        st = int(t * SR)
        e = min(n, st + int(beat * 0.8 * SR))
        side[st:e] = np.minimum(side[st:e], 1 - depth * np.exp(-np.arange(e - st) / (0.1 * SR)))

    for b in range(n_bars):
        t0 = b * bar
        off = prog[b % len(prog)]
        root = tonic + off
        chord = _voicing(root, off)
        second_half = (b % 8) >= 4
        ln_bar = int(bar * SR)

        if style == "chillhop":
            for k in (0, 2.5) if b % 2 == 0 else (0, 1.75, 2.5):
                place(drums, K, t0 + k * beat, 0.7); duck_at(t0 + k * beat, 0.25)
            for k in (1, 3):
                place(drums, reverb(snare(rng, 210, 0.25, 0.5), 0.6, 0.3, b), t0 + k * beat, 0.25)
            for k in range(8):
                place(drums, H, t0 + k * beat / 2 + (0.03 if k % 2 else 0), 0.05)   # „swing” ușor
            for i, m in enumerate(chord):                                          # acorduri e-piano
                place(music, epiano(hz(m), ln_bar), t0 + i * 0.012, 0.09)
            place(music, lowpass(osc(hz(root - 12), ln_bar, "sine") * env(ln_bar, 0.01, 1.2, 0.5, 0.1, bar * 0.9), 400),
                  t0, 0.3)

        elif style == "soft_house":
            for k in range(4):
                place(drums, K, t0 + k * beat, 0.65); duck_at(t0 + k * beat, 0.4)
                place(drums, Sh, t0 + (k + 0.5) * beat, 0.12)
            for k in (1, 3):
                place(drums, Cl, t0 + k * beat, 0.18)
            for k in range(4):                                                     # acorduri pe contratimp
                ln = int(beat * 0.4 * SR)
                st = sum(osc(hz(m), ln, "tri") for m in chord) * env(ln, 0.005, 0.15)
                place(music, lowpass(st, 3500), t0 + (k + 0.5) * beat, 0.08)
            for k in range(8):
                ln = int(beat / 2 * SR * 0.8)
                place(music, lowpass(osc(hz(root - 12), ln, "sine") + 0.2 * osc(hz(root - 12), ln, "saw"), 500)
                      * env(ln, 0.004, 0.18), t0 + k * beat / 2, 0.22 if k % 2 else 0.14)

        elif style == "tropical":
            for k in (0, 1.5, 2, 3):
                place(drums, K, t0 + k * beat, 0.55 if k else 0.65)
            for k in range(16):
                if k % 4 in (1, 3) or rng.random() < 0.2:
                    place(drums, Sh, t0 + k * beat / 4, 0.09)
            place(drums, R, t0 + 1.5 * beat, 0.12); place(drums, R, t0 + 3 * beat, 0.12)
            ln_pad = ln_bar
            pad = sum(osc(hz(m), ln_pad, "sine") for m in chord[:3]) * env(ln_pad, 0.3, 9, 1, 0.3, bar - 0.2)
            place(music, pad, t0, 0.04)
            for k in range(8):                                                     # marimba pe acord
                m = chord[[0, 2, 1, 2, 3, 2, 1, 2][k]]
                place(music, marimba(hz(m + 12), int(beat * SR)), t0 + k * beat / 2, 0.07)
            place(music, lowpass(osc(hz(root - 12), ln_bar, "sine") * env(ln_bar, 0.01, 0.5, 0.3, 0.1, bar * 0.6), 350),
                  t0, 0.3)

        elif style == "bright_pop":
            for k in (0, 1, 2, 3):
                place(drums, K, t0 + k * beat, 0.6); duck_at(t0 + k * beat, 0.3)
            for k in (1, 3):
                place(drums, Cl, t0 + k * beat, 0.2)
            for k in range(8):
                place(drums, H, t0 + k * beat / 2, 0.04)
            ln = ln_bar
            pad = sum(supersaw(hz(m), ln, 3, 0.006, rng) for m in chord[:3])
            place(music, lowpass(pad, 2200) * env(ln, 0.15, 9, 1, 0.3, bar - 0.2), t0, 0.07)
            for k in range(8):
                ln = int(beat / 2 * SR * 0.85)
                place(music, lowpass(osc(hz(root - 12), ln, "saw"), 600) * env(ln, 0.004, 0.2),
                      t0 + k * beat / 2, 0.18)

        else:  # sunset_synth
            for k in (0, 2):
                place(drums, K, t0 + k * beat, 0.6); duck_at(t0 + k * beat, 0.3)
            for k in (1, 3):
                place(drums, reverb(snare(rng, 200, 0.35, 0.6), 0.9, 0.35, b), t0 + k * beat, 0.2)
            for k in range(8):
                place(drums, H, t0 + k * beat / 2, 0.04)
            for k in range(16):                                                    # arpegiu moale
                m = chord[[0, 1, 2, 3, 2, 1, 2, 3][k % 8]] + 12
                ln = int(beat / 4 * SR)
                place(music, pluck(hz(m), ln, 2200), t0 + k * beat / 4, 0.05)
            pad = sum(supersaw(hz(m), ln_bar, 3, 0.008, rng) for m in chord[:3])
            place(music, lowpass(pad, 1600) * env(ln_bar, 0.3, 9, 1, 0.3, bar - 0.2), t0, 0.06)
            place(music, lowpass(osc(hz(root - 12), ln_bar, "saw"), 450) * env(ln_bar, 0.01, 2, 0.6, 0.1, bar * 0.9),
                  t0, 0.15)

        # melodia (în a doua jumătate a fiecărei fraze de 8 măsuri), discretă
        if second_half and style != "chillhop":
            for k in range(8):
                idx = (b % 2) * 8 + k
                if rhythm[idx]:
                    m = tonic + 24 + motif[idx]
                    ln = int(beat / 2 * SR * 1.6)
                    voice = marimba(hz(m), ln) if style == "tropical" else pluck(hz(m), ln, 2800)
                    place(music, voice, t0 + k * beat / 2, 0.06)
        elif second_half:
            for k in range(8):
                idx = (b % 2) * 8 + k
                if rhythm[idx]:
                    m = tonic + 24 + motif[idx]
                    place(music, epiano(hz(m), int(beat * SR)), t0 + k * beat / 2, 0.05)

    music = reverb(music * side, 0.9, 0.16, seed or 0)
    mix = drums * 0.75 + music
    mix = mix[: int(duration * SR)]
    mix = lowpass(highpass(mix, 35), 11000)                 # cald, fără sunete stridente
    mix /= np.abs(mix).max() + 1e-9
    return np.tanh(mix * 1.1) * 0.8


def style_for(content, last=None, seed=None):
    """Stilul potrivit tonului postării; evită să repete stilul videoclipului anterior."""
    rng = np.random.default_rng(seed)
    tag = (content or {}).get("tag", "NEWS")
    pools = {
        "BREAKING": ["soft_house", "bright_pop"], "RUMOUR": ["sunset_synth", "chillhop"],
        "RESULT": ["bright_pop", "soft_house", "tropical"], "OFFICIAL": ["bright_pop", "tropical"],
        "ANALYSIS": ["chillhop", "sunset_synth"], "TECH": ["chillhop", "sunset_synth"],
        "QUOTE": ["chillhop", "tropical", "sunset_synth"], "NEWS": STYLES,
    }
    pool = [s for s in pools.get(tag, STYLES) if s != last] or [s for s in STYLES if s != last]
    return str(rng.choice(pool))
