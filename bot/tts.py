"""Voce pentru videoclipurile lungi: dicționar de pronunție + motorul Kokoro (mai natural), cu Piper ca rezervă.
Pronunția se aplică doar textului citit; subtitrările păstrează scrierea corectă."""
import re
import wave
from pathlib import Path

import numpy as np

# cuvânt (regex) -> cum trebuie citit (respelling în engleză)
PRON = {
    r"\bGPS\b": "G P S", r"\bSSV\b": "S S V", r"\bKTM\b": "K T M", r"\bWRC\b": "W R C", r"\bWRC2\b": "W R C two",
    r"\bW2RC\b": "W 2 R C", r"\bF1\b": "F one", r"\bHRC\b": "H R C", r"\bASO\b": "A S O", r"\bFIA\b": "F I A",
    r"\bSS(\d+)\b": r"stage \1", r"\bRally1\b": "Rally One", r"\bRally2\b": "Rally Two", r"\bGR\b": "G R",
    r"\bM-Sport\b": "M Sport", r"\bT1\+": "T one plus", r"\bT3\b": "T three", r"\bT4\b": "T four",
    r"\bRovanperä\b": "Rovan-perra", r"\bTänak\b": "Tah-nack", r"\bŽala\b|\bZala\b": "Zha-la",
    r"\bLoulé\b": "Loo-lay", r"\bBouârfa\b": "Boo-arfa", r"\bNador\b": "Nah-door", r"\bZagora\b": "Za-gora",
    r"\bSmara\b": "Smah-ra", r"\bAgadir\b": "Aga-deer", r"\bMarrakech\b": "Marra-kesh",
    r"\bDévoluy\b": "Day-vo-lwee", r"\bDrôme\b": "Drome", r"\bEsclangon\b": "Ess-klon-gon",
    r"\bSeyne-les-Alpes\b": "Sen lay Alps", r"\bBollène\b": "Bo-len", r"\bMoulinet\b": "Moo-lee-nay",
    r"\bTurini\b": "Too-ree-nee", r"\bGap\b": "Gahp", r"\bSébastien\b": "Say-bastian", r"\bOgier\b": "O-zhee-ay",
    r"\bLoeb\b": "Lurb", r"\bLéo\b": "Lay-o", r"\bLefebvre\b": "Le-fevr", r"\bGryazin\b": "Gree-ah-zin",
    r"\bRossel\b": "Ro-sell", r"\bPajari\b": "Pa-ya-ree", r"\bKatsuta\b": "Kat-soo-ta", r"\bSchareina\b": "Sha-ray-na",
    r"\bBenavides\b": "Ben-a-vee-des", r"\bBrabec\b": "Bra-beck", r"\bAl-Attiyah\b": "Al Atti-yah",
    r"\bSainz\b": "Sinez", r"\bMoraes\b": "Mo-rice", r"\bNeuville\b": "Nur-veel", r"\bFourmaux\b": "Foor-mo",
    r"\bToksport\b": "Tok sport", r"\bSkoda\b": "Shkoda", r"\bYpsilons?\b": "Ipsilon", r"\bLancia\b": "Lan-cha",
}


def normalize(text):
    for pat, rep in PRON.items():
        text = re.sub(pat, rep, text)
    return text


_PIPE = {}


def kokoro_speak(text, out_wav, voice="am_michael", speed=1.0):
    """Text -> WAV (24 kHz mono) cu Kokoro. Întoarce durata (s) sau None."""
    try:
        from kokoro import KPipeline
    except Exception as e:
        print(f"  [kokoro] indisponibil: {e}")
        return None
    lang = "b" if voice.startswith("b") else "a"
    chunks = []
    try:
        if lang not in _PIPE:
            _PIPE[lang] = KPipeline(lang_code=lang)
        for _, _, audio in _PIPE[lang](normalize(text), voice=voice, speed=speed):
            a = audio.numpy() if hasattr(audio, "numpy") else np.asarray(audio)
            chunks.append(a.astype(np.float32))
    except Exception as e:
        import traceback
        print(f"  [kokoro] eroare: {e!r}")
        traceback.print_exc()
        return None
    if not chunks:
        return None
    a = np.concatenate(chunks)
    a = a / max(1e-6, np.abs(a).max()) * 0.9
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes((a * 32767).astype(np.int16).tobytes())
    return len(a) / 24000


def speak(text, out_wav, voice):
    """voice: 'kokoro:am_michael' sau un model Piper (ex. en_US-ryan-high)."""
    if voice.startswith("kokoro:"):
        name = voice.split(":", 1)[1]
        speed = 1.0
        if "@" in name:
            name, sp = name.split("@")
            speed = float(sp)
        d = kokoro_speak(text, out_wav, name, speed)
        if d:
            return d
        voice = "en_US-ryan-high"                     # rezervă
    from . import audio, config
    old = config.VOICE_NAME
    config.VOICE_NAME = voice
    audio._VOICE_FAILED = False
    try:
        return audio.speak(normalize(text), out_wav)
    finally:
        config.VOICE_NAME = old
