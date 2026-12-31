"""Rezerva gata aprobată (treapta 4): clipuri verticale din episoadele Circuit Stories, folosite DOAR când o
postare programată nu trece verificarea. Faptele vin din episoade deja verificate și văzute de George.
Fiecare clip trimite spre episodul lung („Full episode on YouTube”)."""
import json
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from . import config
from .render import font, slant_label

ACC = (236, 160, 52)
DATA = config.ROOT / "data" / "reserve" / "clips.json"
RELEASE = "reserve-clips"

_N = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
      "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
      "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
      "seventy": 70, "eighty": 80, "ninety": 90}


def _two(words):
    """„sixty-six” -> 66, „twenty” -> 20, „five” -> 5."""
    parts = words.split("-")
    return sum(_N[p] for p in parts) if all(p in _N for p in parts) else None


def digits(text):
    """Anii spuși de voce („nineteen sixty-six”, „twenty twenty-one”, „two thousand”) -> cifre în subtitrare."""
    def year(m):
        a, b = _N.get(m.group(1)), _two(m.group(2))
        return str(a * 100 + b) if a and b is not None else m.group(0)
    text = re.sub(r"\b(nineteen|twenty) ([a-z]+(?:-[a-z]+)?)\b", year, text)
    text = re.sub(r"\btwo thousand\b", "2000", text)
    return text


def overlay(out, title, label):
    im = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    size = 120 if len(title) <= 14 else 96 if len(title) <= 20 else 80
    d.text((540, 250), title, font=font("display", size), fill=(255, 255, 255, 255), anchor="mm")
    slant_label(im, 540 - 210, 345, label, font("cond", 56), ACC, h=88, pad=30)
    d.text((540, 1700), "FULL EPISODE ON YOUTUBE · " + config.HANDLE.upper(), font=font("cond", 40),
           fill=(230, 226, 220, 255), anchor="mm")
    im.save(out)


def end_card(out, episode):
    im = Image.new("RGB", (1080, 1920), (12, 11, 10))
    d = ImageDraw.Draw(im)
    d.text((540, 700), "THE FULL STORY", font=font("display", 110), fill=(255, 255, 255), anchor="mm")
    d.text((540, 840), episode, font=font("display", 120 if len(episode) <= 12 else 90), fill=ACC, anchor="mm")
    d.text((540, 980), "ON YOUTUBE", font=font("display", 110), fill=(255, 255, 255), anchor="mm")
    d.text((540, 1120), "LINK IN BIO · " + config.HANDLE.upper(), font=font("cond", 50), fill=(210, 210, 216),
           anchor="mm")
    im.save(out)


def _srt(cues, path):
    def ts(x):
        h, r = divmod(max(0.0, x), 3600)
        m, s_ = divmod(r, 60)
        return f"{int(h):02d}:{int(m):02d}:{int(s_):02d},{int((s_ - int(s_)) * 1000):03d}"
    path.write_text("\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1)),
                    encoding="utf-8")


def build_clip(episode_mp4, info, texts, clip, out_path):
    """Un clip vertical: episodul 16:9 (fără banda de subtitrare mică de jos) pe fundal estompat, titlu sus, subtitrare mare, card final."""
    from .wow_video import subtitle_cues
    tmp = Path(tempfile.mkdtemp())
    seg = info["seg"]
    a, b = clip["keys"]
    keys = [k for k in seg if seg[a][0] <= seg[k][0] <= seg[b][0] and k in texts]
    t0 = max(0.0, seg[a][0] - 0.25)
    t1 = seg[b][0] + seg[b][1] + 0.4
    d = t1 - t0
    cues = [(x - t0, y - t0, digits(t)) for x, y, t in
            subtitle_cues({k: (seg[k][0], seg[k][1], texts[k]) for k in keys}, max_chars=30)]
    srt = tmp / "c.srt"
    _srt(cues, srt)
    ov, ec = tmp / "ov.png", tmp / "end.png"
    overlay(ov, clip["title"], clip.get("label", "CIRCUIT STORIES"))
    end_card(ec, clip["episode_name"])
    style = ("FontName=Barlow Condensed ExtraBold,FontSize=11,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
             "BorderStyle=1,Outline=1.6,Shadow=0,Alignment=2,MarginV=55")
    body = tmp / "body.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t0:.2f}", "-t", f"{d:.2f}", "-i", str(episode_mp4),
        "-i", str(ov), "-filter_complex",
        "[0:v]crop=iw:ih*0.86:0:0,split[a][b];[a]scale=-2:1920,crop=1080:1920,boxblur=24:2,eq=brightness=-0.22[bg];"
        "[b]scale=1080:-2[fg];[bg][fg]overlay=0:(H-h)/2-60[v1];[v1][1:v]overlay=0:0[v2];"
        f"[v2]subtitles={srt}:fontsdir={config.FONTS_DIR}:force_style='{style}',"
        f"fade=t=in:st=0:d=0.2,fade=t=out:st={d - 0.2:.2f}:d=0.2[v]",
        "-map", "[v]", "-map", "0:a", "-af", f"afade=t=in:d=0.15,afade=t=out:st={d - 0.25:.2f}:d=0.25",
        "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", str(body)], check=True)
    end = tmp / "end.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-t", "3", "-i", str(ec),
                    "-f", "lavfi", "-t", "3", "-i", "anullsrc=r=44100:cl=stereo", "-vf", "fade=t=in:st=0:d=0.3",
                    "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-b:a", "160k", str(end)], check=True)
    lst = tmp / "l.txt"
    lst.write_text(f"file '{body}'\nfile '{end}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    "-movflags", "+faststart", str(out_path)], check=True)
    return {"duration": round(d + 3, 1), "width": 1080, "height": 1920}


# ---- folosirea rezervei ----

def clips():
    return json.load(open(DATA))["clips"]


def next_clip(conn, today):
    """Primul clip aprobat, construit, disponibil azi și nefolosit; altfel cel mai vechi folosit (după 30 de zile)."""
    from . import storage
    used = json.loads(storage.kv_get(conn, "reserve_used") or "{}")
    ok = [c for c in clips() if c.get("approved") and c.get("built") and c.get("available_from", "") <= str(today)]
    fresh = [c for c in ok if c["id"] not in used]
    if fresh:
        return fresh[0]
    old = sorted((c for c in ok if used.get(c["id"], "") <= str(today.toordinal() - 30)), key=lambda c: used[c["id"]])
    return old[0] if old else None


def stock(conn, today):
    from . import storage
    used = json.loads(storage.kv_get(conn, "reserve_used") or "{}")
    return sum(1 for c in clips() if c.get("approved") and c.get("built") and c["id"] not in used
               and c.get("available_from", "") <= str(today))


def send(conn, clip, today, test=False):
    """Trimite clipul în chatul de postări, cu textele pentru fiecare platformă."""
    import requests
    from . import storage, telegram
    repo = config.GITHUB_REPOSITORY or "RedBullG/motorsport-bot"
    url = f"https://github.com/{repo}/releases/download/{RELEASE}/{clip['id']}.mp4"
    tmp = Path(tempfile.mkdtemp()) / f"{clip['id']}.mp4"
    r = requests.get(url, timeout=180)
    r.raise_for_status()
    tmp.write_bytes(r.content)
    telegram.notify(("🧪 TEST – " if test else "") + "🛟 REZERVĂ: știrile de acum n-au trecut verificarea, așa că "
                    f"botul a ales un clip din Circuit Stories ({clip['episode_name']}). E verificat dinainte.")
    yt_desc = clip["caption"] + f"\n\n▶️ Full episode: {clip.get('episode_url') or config.YOUTUBE_URL}"
    telegram.send_video_post(tmp, {"duration": clip.get("duration", 40)}, clip["yt_title"], yt_desc,
                             clip["caption"], 0, clip["title"], clip.get("episode_url") or config.YOUTUBE_URL,
                             tiktok=clip["tiktok"])
    if not test:
        used = json.loads(storage.kv_get(conn, "reserve_used") or "{}")
        used[clip["id"]] = str(today.toordinal())
        storage.kv_set(conn, "reserve_used", json.dumps(used))
