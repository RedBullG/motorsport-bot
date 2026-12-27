"""Descarcă la 1920 px fotografiile alese din candidați (licențe libere), cu meta pentru credite."""
import json, time
from pathlib import Path
import requests
UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
PICK = {"c013": "ep_valley", "c019": "ep_spray", "c020": "ep_dust", "c037": "ep_dunes_ssv", "c045": "ep_rocks",
        "c047": "ep_jump", "c111": "ep_storm", "c134": "ep_erg_gold", "c138": "ep_erg_caravan",
        "c117": "ep_bigdune", "c040": "ep_dunes2"}
src = json.load(open("assets/longform/candidates/meta.json"))
out = Path("assets/longform/photos"); out.mkdir(exist_ok=True)
meta = {}
for k, name in PICK.items():
    m = src[k + ".jpg"]
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
        "action": "query", "format": "json", "titles": m["title"], "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 1920}).json()
    ii = list(r["query"]["pages"].values())[0]["imageinfo"][0]
    time.sleep(1)
    img = requests.get(ii["thumburl"], headers=UA, timeout=60)
    print(name, img.status_code, len(img.content))
    if img.status_code == 200:
        (out / f"{name}.jpg").write_bytes(img.content)
        meta[name] = {k2: m[k2] for k2 in ("title", "author", "license", "page")}
json.dump(meta, open(out / "credits.json", "w"), indent=1, ensure_ascii=False)
