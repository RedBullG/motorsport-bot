"""Materiale Monza: relief (AWS Terrain Tiles z15), traseele + drumurile din parc (OpenStreetMap, ODbL), candidați foto."""
import importlib.util, json, os, shutil, subprocess, sys
from pathlib import Path
import requests
sys.argv = [sys.argv[0]]
spec = importlib.util.spec_from_file_location("fa", "scripts/fetch_longform_assets.py")
fa = importlib.util.module_from_spec(spec); spec.loader.exec_module(fa)
out = Path("assets/longform")
BB = (45.598, 9.265, 45.640, 9.305)               # parcul Monza + autodromul
fa.dem(z=15, lon0=BB[1], lon1=BB[3], lat0=BB[0], lat1=BB[2])
shutil.move(out / "dem_morocco.png", out / "dem_monza.png"); shutil.move(out / "dem_morocco.json", out / "dem_monza.json")
UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
bb = ",".join(map(str, BB))
q = f"""[out:json][timeout:180];
(way["highway"="raceway"]({bb});
 way["sport"="motor"]({bb});
 way["highway"]({bb});
 way["natural"="wood"]({bb}); way["landuse"="forest"]({bb});
 way["waterway"]({bb}); way["building"]({bb}); way["leisure"]({bb}););
out geom tags;"""
for url in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
    try:
        r = requests.post(url, data={"data": q}, headers=UA, timeout=240)
        if r.status_code == 200:
            ways = [{"id": e["id"], "tags": e.get("tags", {}), "geom": [(p["lon"], p["lat"]) for p in e["geometry"]]}
                    for e in r.json()["elements"] if e["type"] == "way" and e.get("geometry")]
            json.dump(ways, open(out / "osm_monza.json", "w"))
            race = [w for w in ways if w["tags"].get("highway") == "raceway"]
            print("OSM ways", len(ways), "raceway", len(race))
            for w in race:
                print("  raceway", w["id"], w["tags"].get("name"), len(w["geom"]), w["geom"][0], w["geom"][-1])
            break
        print("overpass", url, r.status_code)
    except Exception as e:
        print("overpass", url, e)
os.environ["MAXN"] = "320"; os.environ["MINW"] = "1500"
os.environ["CAND_OUT"] = "assets/longform/candidates_monza"
subprocess.run([sys.executable, "scripts/fetch_photo_candidates.py", "prefix:Autodromo Nazionale Monza",
                "prefix:Autodromo di Monza", "prefix:Monza banking", "prefix:Monza Circuit",
                "Category:Parco di Monza", "prefix:Italian Grand Prix 19", "prefix:Gran Premio d'Italia 19"], check=False)
