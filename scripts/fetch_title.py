"""Descarcă la 1920 px un fișier Wikimedia Commons dat după titlu: python scripts/fetch_title.py "File:X.jpg" nume"""
import json, sys
from pathlib import Path
import re
import requests
UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
title, name = sys.argv[1], sys.argv[2]
r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
    "action": "query", "format": "json", "titles": title, "prop": "imageinfo",
    "iiprop": "url|extmetadata", "iiurlwidth": 1920}).json()
ii = list(r["query"]["pages"].values())[0]["imageinfo"][0]
em = ii.get("extmetadata") or {}
strip = lambda v: re.sub("<[^>]+>", "", v or "").strip()
out = Path("assets/longform/photos")
img = requests.get(ii["thumburl"], headers=UA, timeout=60)
img.raise_for_status()
(out / f"{name}.jpg").write_bytes(img.content)
meta = json.load(open(out / "credits.json"))
meta[name] = {"title": title, "author": strip((em.get("Artist") or {}).get("value"))[:80],
              "license": strip((em.get("LicenseShortName") or {}).get("value")),
              "page": "https://commons.wikimedia.org/wiki/" + title.replace(" ", "_")}
print(meta[name])
json.dump(meta, open(out / "credits.json", "w"), indent=1, ensure_ascii=False)
