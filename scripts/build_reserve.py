"""Construiește clipurile de rezervă care lipsesc și le urcă în release-ul reserve-clips."""
import importlib, json, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, ".")
import requests
from bot import reserve

REPO = "RedBullG/motorsport-bot"
data = json.load(open(reserve.DATA))
tmp = Path(tempfile.mkdtemp())
subprocess.run(["gh", "release", "view", reserve.RELEASE], capture_output=True).returncode == 0 or \
    subprocess.run(["gh", "release", "create", reserve.RELEASE, "--title", "Reserve clips",
                    "--notes", "Vertical clips from Circuit Stories, used when a post fails verification"], check=True)
cache = {}
for c in data["clips"]:
    if c.get("built") and "--all" not in sys.argv:
        continue
    key = (c["release"], c["file"])
    if key not in cache:
        base = f"https://github.com/{REPO}/releases/download/{c['release']}"
        mp4 = tmp / f"{c['episode']}.mp4"
        with requests.get(f"{base}/{c['file']}", stream=True, timeout=600) as r:
            r.raise_for_status()
            with open(mp4, "wb") as fh:
                for ch in r.iter_content(1 << 20):
                    fh.write(ch)
        info = requests.get(f"{base}/info.json", timeout=60).json()
        mod = importlib.import_module(f"bot.episode_{c['episode']}")
        texts = {row[1]: row[2] for row in mod.SCRIPT if row[1]}
        cache[key] = (mp4, info, texts)
    mp4, info, texts = cache[key]
    out = tmp / f"{c['id']}.mp4"
    meta = reserve.build_clip(mp4, info, texts, c, out)
    subprocess.run(["gh", "release", "upload", reserve.RELEASE, str(out), "--clobber"], check=True)
    c["built"], c["duration"] = True, meta["duration"]
    print(c["id"], meta)
json.dump(data, open(reserve.DATA, "w"), indent=1, ensure_ascii=False)
