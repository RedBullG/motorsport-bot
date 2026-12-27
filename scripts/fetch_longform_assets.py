"""Descarcă materialele pentru videoclipurile lungi: relief (AWS Terrain Tiles, date publice)
și fotografii libere de drepturi de pe Wikimedia Commons (cu autor + licență salvate)."""
import io, json, math, sys
from pathlib import Path
import numpy as np, requests
from PIL import Image

OUT = Path("assets/longform"); OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}

def dem(z=7, lon0=-18.5, lon1=1.0, lat0=22.0, lat1=40.5):
    def tx(lon): return (lon + 180) / 360 * 2 ** z
    def ty(lat):
        r = math.radians(lat); return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z
    x0, x1, y0, y1 = int(tx(lon0)), int(tx(lon1)), int(ty(lat1)), int(ty(lat0))
    W, H = (x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256
    arr = np.zeros((H, W), np.float32)
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            r = requests.get(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png", timeout=30)
            r.raise_for_status()
            a = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB")).astype(np.float32)
            h = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
            arr[(y - y0) * 256:(y - y0 + 1) * 256, (x - x0) * 256:(x - x0 + 1) * 256] = h
    # mare = sub 0 -> 0 ; salvăm metri + 1000 în uint16
    Image.fromarray(np.clip(arr + 1000, 0, 65535).astype(np.uint16)).save(OUT / "dem_morocco.png")
    json.dump({"z": z, "x0": x0, "y0": y0, "w": W, "h": H, "offset": 1000,
               "source": "AWS Terrain Tiles (Mapzen terrarium; SRTM/GMTED/ETOPO1 etc.), public data"},
              open(OUT / "dem_morocco.json", "w"), indent=1)
    print("DEM", W, H, arr.min(), arr.max())

OK_LIC = ("cc by", "cc-by", "cc0", "public domain", "pd")

def photos():
    queries = {"bike": "Dakar motorcycle", "car": "Dakar Rally car",
               "truck": "Dakar Rally truck", "dunes": "Erg Chebbi", "atlas": "High Atlas Morocco",
               "bivouac": "Dakar Rally bivouac"}
    meta = {}
    for key, q in queries.items():
        import time; time.sleep(3)
        r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrsearch": q,
            "gsrlimit": 30, "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 1920}).json()
        if "query" not in r:
            print("   API:", str(r)[:300])
        pages = sorted(r.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        n = 0
        for p in pages:
            ii = (p.get("imageinfo") or [{}])[0]
            em = ii.get("extmetadata", {})
            lic = em.get("LicenseShortName", {}).get("value", "")
            if ii.get("mime") != "image/jpeg" or not any(l in lic.lower() for l in OK_LIC):
                print("   skip lic/mime", p["title"][:60], lic); continue
            if ii.get("width", 0) < 1600 or ii["width"] < ii["height"] * 1.2:
                print("   skip size", p["title"][:60], ii.get("width"), ii.get("height")); continue
            import time; time.sleep(1.5)
            img = requests.get(ii.get("thumburl") or ii["url"], headers=UA, timeout=60)
            if img.status_code != 200:
                print("   skip http", img.status_code, p["title"][:60]); continue
            name = f"{key}_{n}.jpg"
            (OUT / name).write_bytes(img.content)
            import re
            artist = re.sub("<[^>]+>", "", em.get("Artist", {}).get("value", "")).strip()
            meta[name] = {"title": p["title"], "author": artist, "license": lic,
                          "page": ii.get("descriptionurl"), "w": ii["width"], "h": ii["height"]}
            n += 1
            if n >= 4:
                break
        print(key, n)
    json.dump(meta, open(OUT / "photos.json", "w"), indent=1, ensure_ascii=False)

if __name__ == "__main__":
    if "--photos" not in sys.argv:
        dem()
    photos()
