"""Partea audio a videoclipurilor: voce (opțional) + muzică de fundal.

- Vocea: Piper TTS (open-source, rulează local pe GitHub Actions, gratuit).
- Muzica: un fișier din folderul muzica/ (pune acolo doar piese fără drepturi
  de autor, de ex. din YouTube Audio Library sau Pixabay Music) sau, dacă
  folderul e gol, un beat electronic generat din cod (100% original).
"""
import random
import shutil
import subprocess
import wave

import numpy as np

from . import config

SR = 44100


# ================================================================ utilitare WAV
def read_wav(path):
    """Citește orice fișier audio (prin ffmpeg) ca mono float32 la 44.1 kHz."""
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1",
                          "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def write_wav(path, samples, channels=2):
    s = np.clip(samples, -1, 1)
    if channels == 2 and s.ndim == 1:
        s = np.stack([s, s], axis=1)
    pcm = (s * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


# ================================================================ voce (Piper)
_VOICE_FAILED = False


def voice_model():
    """Descarcă (o singură dată) modelul de voce și întoarce calea, sau None."""
    global _VOICE_FAILED
    if _VOICE_FAILED or not shutil.which("piper"):
        return None
    d = config.ROOT / ".voices"
    d.mkdir(exist_ok=True)
    model = d / f"{config.VOICE_NAME}.onnx"
    if not model.exists():
        try:
            subprocess.run(["python", "-m", "piper.download_voices", "--download-dir", str(d),
                            config.VOICE_NAME], check=True, capture_output=True, timeout=180)
        except Exception as e:
            print(f"  [voce] nu am putut descărca vocea: {e}")
            _VOICE_FAILED = True
            return None
    return model if model.exists() else None


def speak(text, out_wav):
    """Text -> WAV. Întoarce durata în secunde sau None dacă vocea nu e disponibilă."""
    model = voice_model()
    if not model:
        return None
    try:
        subprocess.run(["piper", "-m", str(model), "-f", str(out_wav),
                        "--length-scale", str(config.VOICE_SPEED), "--sentence-silence", "0.15"],
                       input=text.encode("utf-8"), check=True, capture_output=True, timeout=120)
        with wave.open(str(out_wav)) as wf:
            return wf.getnframes() / wf.getframerate()
    except Exception as e:
        print(f"  [voce] eroare: {e}")
        return None


# ================================================================ muzică generată
def _env(n, attack, decay):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(attack, 1e-4)) * np.exp(-t / decay)


def generated_music(duration, seed=None):
    """Beat electronic original (kick, hi-hat, bas, pad) ~ 118 BPM, în tonalitate minoră."""
    rnd = np.random.default_rng(seed)
    bpm = 118
    beat = 60 / bpm
    n = int((duration + 1) * SR)
    mix = np.zeros(n, np.float32)
    roots = rnd.choice([[57, 53, 48, 55], [52, 48, 55, 50], [50, 46, 53, 48]])   # progresii minore (MIDI)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    bar = beat * 4

    # kick pe fiecare timp
    kn = int(0.35 * SR)
    tk = np.arange(kn) / SR
    kick = np.sin(2 * np.pi * (45 + 90 * np.exp(-tk * 25)) * tk) * np.exp(-tk * 9)
    # hi-hat pe optimi
    hn = int(0.06 * SR)
    hat = rnd.normal(0, 1, hn) * _env(hn, 0.001, 0.015)
    hat = np.diff(hat, prepend=0)                      # filtru trece-sus simplu
    # clap pe timpii 2 și 4
    cn = int(0.18 * SR)
    clap = rnd.normal(0, 1, cn) * _env(cn, 0.002, 0.05)

    t = 0.0
    i = 0
    while t < duration + 1:
        s = int(t * SR)
        if i % 2 == 0:
            e = min(n, s + kn); mix[s:e] += 0.9 * kick[:e - s]
            if (i // 2) % 2 == 1:
                e = min(n, s + cn); mix[s:e] += 0.25 * clap[:e - s]
        e = min(n, s + hn); mix[s:e] += 0.12 * hat[:e - s] * (1.0 if i % 2 else 0.6)
        t += beat / 2
        i += 1

    # bas + pad pe fiecare măsură
    b = 0
    t = 0.0
    while t < duration + 1:
        root = roots[b % 4]
        s = int(t * SR)
        ln = int(bar * SR)
        e = min(n, s + ln)
        tt = np.arange(e - s) / SR
        # bas pe optimi sincopate
        bass = np.zeros(e - s)
        for k, on in enumerate([1, 0, 1, 1, 0, 1, 1, 0]):
            if on:
                a = int(k * beat / 2 * SR)
                bl = min(int(beat / 2 * SR * 0.9), len(bass) - a)
                if bl > 0:
                    tb = np.arange(bl) / SR
                    f = hz(root - 12)
                    saw = 2 * ((tb * f) % 1) - 1
                    bass[a:a + bl] += saw * _env(bl, 0.005, 0.18)
        mix[s:e] += 0.22 * np.tanh(bass * 1.5)
        # pad (acord minor) moale
        chord = [root, root + 3, root + 7]
        pad = sum(np.sin(2 * np.pi * hz(m) * tt) + 0.3 * np.sin(2 * np.pi * hz(m) * 2.003 * tt) for m in chord)
        fade = np.minimum(1, tt / 0.4) * np.minimum(1, (bar - tt) / 0.4)
        mix[s:e] += 0.05 * pad * fade
        t += bar
        b += 1

    mix = mix[: int(duration * SR)]
    mix /= max(1e-6, np.abs(mix).max())
    return mix * 0.8


def music_track(duration, seed=None, style=None):
    files = [p for p in (config.ROOT / "muzica").glob("*") if p.suffix.lower() in (".mp3", ".wav", ".ogg", ".m4a")]
    if files:
        try:
            m = read_wav(random.Random(seed).choice(files))
            if len(m) < duration * SR:                     # repetă dacă piesa e prea scurtă
                m = np.tile(m, int(duration * SR / max(1, len(m))) + 1)
            return m[: int(duration * SR)] / max(1e-6, np.abs(m).max())
        except Exception as e:
            print(f"  [muzică] {e}")
    from . import music
    return music.generate(style or "drive", duration, seed)


def mix_track(duration, voice_clips, out_wav, seed=None, style=None):
    """voice_clips = [(start_secunde, cale_wav)]. Muzica scade automat sub voce."""
    n = int(duration * SR)
    music = music_track(duration, seed, style)
    music = np.pad(music, (0, max(0, n - len(music))))[:n]
    voice = np.zeros(n, np.float32)
    for start, path in voice_clips:
        v = read_wav(path)
        s = int(start * SR)
        e = min(n, s + len(v))
        voice[s:e] += v[: e - s]
    has_voice = bool(voice_clips)
    if has_voice:
        # „ducking”: muzica scade când vorbește vocea
        env = np.abs(voice)
        k = int(0.25 * SR)
        env = np.convolve(env, np.ones(k) / k, mode="same")
        duck = 1 - 0.75 * np.clip(env * 12, 0, 1)
        music = music * 0.35 * duck
        voice = voice / max(1e-6, np.abs(voice).max()) * 0.95
    else:
        music = music * 0.7
    fade = int(1.2 * SR)
    music[:fade // 3] *= np.linspace(0, 1, fade // 3)
    music[-fade:] *= np.linspace(1, 0, fade)
    write_wav(out_wav, np.tanh((music + voice) * 1.1))
