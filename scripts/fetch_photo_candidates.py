"""Candidați foto din categorii Wikimedia Commons (fără căutare): miniaturi 500px + meta, ca să alegem."""
import json, os, re, time, sys
from pathlib import Path
import requests
OUT = Path(os.environ.get("CAND_OUT", "assets/longform/candidates")); OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
API = "https://commons.wikimedia.org/w/api.php"
OK = ("cc by", "cc-by", "cc0", "public domain")
ROOTS = sys.argv[1:] or ["Category:Dakar Rally 2020", "Category:Dakar Rally 2021", "Category:Dakar Rally 2022",
                         "Category:Dakar Rally 2023", "Category:Dakar Rally 2024", "Category:Dakar Rally 2025",
                         "Category:Erg Chebbi", "Category:Draa Valley", "Category:Tizi n'Tichka"]
def get(**p):
    for i in range(4):
        r = requests.get(API, headers=UA, timeout=30, params=dict(format="json", action="query", **p)).json()
        if "error" not in r: return r
        print("  err", r["error"].get("code")); time.sleep(5)
    return {}
seen, meta = set(), {}
def walk(cat, depth):
    if cat in seen or len(meta) > int(os.environ.get("MAXN", "160")): return
    seen.add(cat)
    r = get(generator="categorymembers", gcmtitle=cat, gcmlimit=200, gcmtype="file|subcat",
            prop="imageinfo", iiprop="url|extmetadata|size|mime", iiurlwidth=500)
    for p in (r.get("query", {}).get("pages", {}) or {}).values():
        if p["ns"] == 14:
            if depth > 0: walk(p["title"], depth - 1)
            continue
        ii = (p.get("imageinfo") or [{}])[0]; em = ii.get("extmetadata", {})
        lic = em.get("LicenseShortName", {}).get("value", "")
        if ii.get("mime") != "image/jpeg" or not any(o in lic.lower() for o in OK): continue
        if ii.get("width", 0) < int(os.environ.get("MINW", "1600")) or ii["width"] < ii["height"] * 1.25: continue
        k = f"c{len(meta):03d}.jpg"
        time.sleep(0.5)
        t = requests.get(ii["thumburl"], headers=UA, timeout=30)
        if t.status_code != 200: continue
        (OUT / k).write_bytes(t.content)
        meta[k] = {"title": p["title"], "cat": cat, "author": re.sub("<[^>]+>", "", em.get("Artist", {}).get("value", "")).strip(),
                   "license": lic, "page": ii.get("descriptionurl"), "url": ii["url"], "w": ii["width"], "h": ii["height"]}
    time.sleep(1)
def expand(root):
    """'prefix:Text' -> toate categoriile care încep cu Text (list=allcategories, fără căutare)."""
    if not root.startswith("prefix:"):
        return [root]
    r = get(list="allcategories", acprefix=root[7:], aclimit=100)
    cats = ["Category:" + c["*"] for c in r.get("query", {}).get("allcategories", [])]
    print(root, "->", cats[:30])
    return cats
for root in ROOTS:
    for c in expand(root):
        walk(c, 1); print(c, len(meta))
json.dump(meta, open(OUT / "meta.json", "w"), indent=1, ensure_ascii=False)
