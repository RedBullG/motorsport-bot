"""Descarcă la 1920 px fotografiile alese din candidați (licențe libere), cu meta pentru credite."""
import json, time
from pathlib import Path
import requests
UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
import sys as _sys
PICK_MC = {"candidates_mc2/c047": "mc_newera", "candidates_mc/c003": "mc_route", "candidates_mc/c001": "mc_hard",
           "candidates_mc2/c019": "mc_stages", "candidates_mc2/c006": "mc_teams", "candidates_mc2/c042": "mc_records",
           "candidates_mc2/c010": "mc_win"}
PICK_SPA = {f"candidates_spa/{k}": v for k, v in {
    "c057": "sp_snow", "c164": "sp_stream", "c060": "sp_raidillon", "c055": "sp_eau", "c064": "sp_fog",
    "c077": "sp_70s", "c081": "sp_wreck", "c069": "sp_bikes", "c152": "sp_trophy", "c054": "sp_crowd",
    "c008": "sp_today", "c047": "sp_lasource", "c053": "sp_valley"}.items()}
PICK_SPA2 = {f"candidates_spa2/{k}": v for k, v in {
    "c154": "sp_mist", "c104": "sp_valley05", "c014": "sp_1925", "c017": "sp_1930", "c024": "sp_1931",
    "c030": "sp_1939", "c265": "sp_er1997", "c269": "sp_er1999", "c266": "sp_er2007", "c260": "sp_er2021",
    "c252": "sp_er2022", "c255": "sp_redwater", "c039": "sp_1989a", "c041": "sp_1989b", "c043": "sp_1989c",
    "c156": "sp_clouds", "c180": "sp_lights", "c223": "sp_pouhon", "c155": "sp_sign", "c162": "sp_dryline"}.items()}
PICK_SPA2.update({f"candidates_spa/{k}": v for k, v in {"c009": "sp_24h2001", "c008": "sp_today", "c017": "sp_stand"}.items()})
PICK_MONZA = {f"candidates_monza/{k}": v for k, v in {
    "c013": "mz_aerial", "c005": "mz_banking1", "c048": "mz_banking2", "c032": "mz_park", "c001": "mz_straight",
    "c044": "mz_start", "c045": "mz_sunset", "c025": "mz_start2", "c026": "mz_kerb", "c111": "mz_ascari",
    "c010": "mz_crowd", "c014": "mz_tunnel", "c012": "mz_trees"}.items()}
PICK_MONZA.update({f"candidates_monza2/{k}": v for k, v in {
    "c020": "mz_1922bridge", "c004": "mz_1922stand", "c026": "mz_1922crowd", "c039": "mz_1922start",
    "c040": "mz_1922straight", "c009": "mz_1922banking", "c065": "mz_1922open", "c011": "mz_1922tower",
    "c090": "mz_1959", "c041": "mz_ferrari", "c053": "mz_historic", "c049": "mz_maserati"}.items()})
PICK_YE = {"candidates_ye/abudhabi_19": "ye_intro", "candidates_ye/nascar_00": "ye_nascar", "candidates_ye/nascar_01": "ye_nascar2",
           "candidates_ye2/ferrari_14": "ye_ferrari", "candidates_ye/wrc_08": "ye_wrc",
           "candidates_ye/abudhabi_14": "ye_lights", "candidates_ye/ducati_00": "ye_ducati",
           "candidates_ye2/redbull_13": "ye_redbull", "candidates_ye/abudhabi_11": "ye_sunset"}
PICK_NY = {"candidates_ny/bahrain_04": "ny_bahrain", "candidates_ny/lemans_01": "ny_lemans"}
PICK = {"c013": "ep_valley", "c019": "ep_spray", "c020": "ep_dust", "c037": "ep_dunes_ssv", "c045": "ep_rocks",
        "c047": "ep_jump", "c111": "ep_storm", "c134": "ep_erg_gold", "c138": "ep_erg_caravan",
        "c117": "ep_bigdune", "c040": "ep_dunes2"}
out = Path("assets/longform/photos"); out.mkdir(exist_ok=True)
try:
    meta = json.load(open(out / "credits.json"))
except Exception:
    meta = {}
picks = PICK_NY if "--ny" in _sys.argv else PICK_YE if "--ye" in _sys.argv else PICK_MONZA if "--monza" in _sys.argv else PICK_SPA2 if "--spa2" in _sys.argv else PICK_SPA if "--spa" in _sys.argv else PICK_MC if "--mc" in _sys.argv else {"candidates/" + k: v for k, v in PICK.items()}
for k, name in picks.items():
    d, key = k.split("/")
    m = json.load(open(f"assets/longform/{d}/meta.json"))[key + ".jpg"]
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
        "action": "query", "format": "json", "titles": m["title"], "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 1920}).json()
    ii = list(r["query"]["pages"].values())[0]["imageinfo"][0]
    time.sleep(1)
    img = requests.get(ii["thumburl"], headers=UA, timeout=60)
    print(name, img.status_code, len(img.content))
    if img.status_code == 200:
        (out / f"{name}.jpg").write_bytes(img.content)
        meta[name] = {"title": m["title"], "author": m.get("author") or m.get("artist", ""), "license": m.get("license", ""),
                      "page": m.get("page") or "https://commons.wikimedia.org/wiki/" + m["title"].replace(" ", "_")}
json.dump(meta, open(out / "credits.json", "w"), indent=1, ensure_ascii=False)
