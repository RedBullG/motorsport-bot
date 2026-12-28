"""Trailer vertical (Reel / Short, ~55 s) din episodul lung: momentele-cheie + „FULL EPISODE ON YOUTUBE”."""
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from . import config
from .render import font, slant_label

ACC = (236, 160, 52)
# (de la, până la) – chei de replici din episode.SCRIPT; tăieturile cad în pauzele dintre replici
CUTS = [("o1", "title_end"), ("m4", "m4"), ("k3", "k4"), ("c3", "c4"), ("f4", "f4")]
END_S = 3.4


def overlay(out, title="DAKAR 2027", topics="ROUTE · MARATHON · MACHINES · FAVOURITES"):
    im = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((540, 250), title, font=font("display", 150 if len(title) < 12 else 120), fill=(255, 255, 255, 255),
           anchor="mm")
    slant_label(im, 330, 345, "EXPLAINED", font("cond", 64), ACC, h=96, pad=34)
    d.text((540, 1450), "FULL EPISODE ON YOUTUBE", font=font("display", 84), fill=ACC + (255,), anchor="mm")
    d.text((540, 1540), topics, font=font("cond", 44), fill=(230, 226, 220, 255), anchor="mm")
    d.text((540, 1640), config.HANDLE.upper(), font=font("cond", 46), fill=(210, 210, 216, 255), anchor="mm")
    im.save(out)


def end_card(out):
    im = Image.new("RGB", (1080, 1920), (12, 11, 10))
    d = ImageDraw.Draw(im)
    d.text((540, 760), "WATCH THE", font=font("display", 110), fill=(255, 255, 255), anchor="mm")
    d.text((540, 890), "FULL EPISODE", font=font("display", 130), fill=ACC, anchor="mm")
    d.text((540, 1020), "ON YOUTUBE", font=font("display", 110), fill=(255, 255, 255), anchor="mm")
    d.text((540, 1160), "LINK IN BIO · " + config.HANDLE.upper(), font=font("cond", 50), fill=(210, 210, 216), anchor="mm")
    im.save(out)


def make(episode_mp4, info, out_path, cuts=None, title="DAKAR 2027",
         topics="ROUTE · MARATHON · MACHINES · FAVOURITES"):
    tmp = Path(tempfile.mkdtemp())
    cuts = cuts or CUTS
    seg = info["seg"]
    title_end = [s[1] for s in info["scenes"] if s[0] == "menu"][0] - 0.3
    parts = []
    for a, b in cuts:
        t0 = max(0.0, seg[a][0] - 0.25)
        t1 = title_end if b == "title_end" else seg[b][0] + seg[b][1] + 0.35
        parts.append((t0, t1))
    ov, ec = tmp / "ov.png", tmp / "end.png"
    overlay(ov, title, topics)
    end_card(ec)
    files = []
    for i, (t0, t1) in enumerate(parts):
        f = tmp / f"p{i}.mp4"
        d = t1 - t0
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t0:.2f}", "-t", f"{d:.2f}", "-i", str(episode_mp4),
            "-i", str(ov), "-filter_complex",
            "[0:v]split[a][b];[a]scale=-2:1920,crop=1080:1920,boxblur=24:2,eq=brightness=-0.18[bg];"
            "[b]scale=1080:-2[fg];[bg][fg]overlay=0:(H-h)/2+40[v1];[v1][1:v]overlay=0:0,"
            f"fade=t=in:st=0:d=0.2,fade=t=out:st={d - 0.2:.2f}:d=0.2[v]",
            "-map", "[v]", "-map", "0:a", "-af", f"afade=t=in:d=0.15,afade=t=out:st={d - 0.25:.2f}:d=0.25",
            "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", str(f)], check=True)
        files.append(f)
    f = tmp / "end.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-t", str(END_S), "-i", str(ec),
                    "-f", "lavfi", "-t", str(END_S), "-i", "anullsrc=r=44100:cl=stereo",
                    "-vf", "fade=t=in:st=0:d=0.3", "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", str(f)], check=True)
    files.append(f)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{x}'\n" for x in files))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", str(out_path)], check=True)
    dur = sum(b - a for a, b in parts) + END_S
    return {"duration": round(dur, 1), "parts": parts}


def srt(info, texts, out):
    """Fișier de subtitrări .srt (pentru YouTube) din cronologia vocii."""
    from .wow_video import subtitle_cues
    seg = {k: (v[0], v[1], texts[k]) for k, v in info["seg"].items() if k in texts}

    def ts(x):
        h, r = divmod(x, 3600)
        m, s_ = divmod(r, 60)
        return f"{int(h):02d}:{int(m):02d}:{int(s_):02d},{int((s_ - int(s_)) * 1000):03d}"
    lines = []
    for i, (a, b, t) in enumerate(subtitle_cues(seg), 1):
        lines += [str(i), f"{ts(a)} --> {ts(b)}", t, ""]
    Path(out).write_text("\n".join(lines), encoding="utf-8")
    return out
