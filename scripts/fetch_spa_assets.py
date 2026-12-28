"""Materiale Spa: relief (AWS Terrain Tiles z13), traseu actual + drumuri (OpenStreetMap, ODbL), candidați foto."""
import importlib.util, json, shutil, subprocess, sys, time
from pathlib import Path
import requests
sys.argv = [sys.argv[0]]
spec = importlib.util.spec_from_file_location("fa", "scripts/fetch_longform_assets.py")
fa = importlib.util.module_from_spec(spec); spec.loader.exec_module(fa)
out = Path("assets/longform")
fa.dem(z=13, lon0=5.86, lon1=6.09, lat0=50.37, lat1=50.48)
shutil.move(out / "dem_morocco.png", out / "dem_spa.png"); shutil.move(out / "dem_morocco.json", out / "dem_spa.json")
UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
q = """[out:json][timeout:120];
(way["highway"="raceway"](50.37,5.86,50.48,6.09);
 way["highway"~"^(primary|secondary|tertiary|unclassified|trunk|residential)$"](50.37,5.86,50.48,6.09););
out geom tags;"""
for url in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
    try:
        r = requests.post(url, data={"data": q}, headers=UA, timeout=180)
        if r.status_code == 200:
            ways = [{"id": e["id"], "tags": e.get("tags", {}), "geom": [(p["lon"], p["lat"]) for p in e["geometry"]]}
                    for e in r.json()["elements"] if e["type"] == "way"]
            json.dump(ways, open(out / "osm_spa.json", "w"))
            print("OSM ways", len(ways)); break
    except Exception as e:
        print("overpass", url, e)
# localități / viraje (Nominatim, 1 cerere/s)
places = {}
for name in ["La Source, Stavelot", "Eau Rouge, Stavelot", "Burnenville, Malmedy", "Malmedy", "Masta, Stavelot",
             "Stavelot", "Blanchimont, Stavelot", "Francorchamps", "Raidillon, Stavelot", "Les Combes, Stavelot"]:
    time.sleep(1.2)
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search", params={"q": name + ", Belgium", "format": "json",
                         "limit": 1}, headers=UA, timeout=30).json()
        if r:
            places[name] = (float(r[0]["lon"]), float(r[0]["lat"]), r[0].get("display_name", "")[:80])
    except Exception as e:
        print("nominatim", name, e)
json.dump(places, open(out / "places_spa.json", "w"), indent=1, ensure_ascii=False)
print(places)
subprocess.run([sys.executable, "scripts/fetch_photo_candidates.py", "prefix:Circuit de Spa-Francorchamps",
                "prefix:Belgian Grand Prix", "prefix:Grand Prix de Belgique", "prefix:Eau Rouge", "Category:Masta"], check=True)
c = Path("assets/longform/candidates")
if c.exists():
    shutil.rmtree(out / "candidates_spa", ignore_errors=True); shutil.move(str(c), out / "candidates_spa")
