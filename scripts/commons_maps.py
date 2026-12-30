"""Descarcă miniaturi PNG ale hărților de circuit dintr-o categorie Commons (doar ca referință pentru trasare)."""
import json, sys, time, requests
from pathlib import Path
UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
cat, out = sys.argv[1], Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
    "action": "query", "format": "json", "generator": "categorymembers", "gcmtitle": cat, "gcmlimit": 100,
    "gcmtype": "file", "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 900}).json()
meta = {}
for p in r.get("query", {}).get("pages", {}).values():
    ii = p["imageinfo"][0]
    t = requests.get(ii["thumburl"], headers=UA, timeout=30); time.sleep(0.4)
    k = f"m{len(meta):02d}.png"
    (out / k).write_bytes(t.content)
    meta[k] = {"title": p["title"], "license": ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", ""),
               "desc": ii.get("extmetadata", {}).get("ImageDescription", {}).get("value", "")[:300]}
    print(k, p["title"])
json.dump(meta, open(out / "meta.json", "w"), indent=1, ensure_ascii=False)
