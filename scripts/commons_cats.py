"""Listează categoriile Wikimedia Commons care încep cu prefixele date (pentru alegerea surselor foto)."""
import sys, requests
UA = {"User-Agent": "MotorsportNewsBot/1.0 (https://github.com/RedBullG/motorsport-bot)"}
for pre in sys.argv[1:]:
    r = requests.get("https://commons.wikimedia.org/w/api.php", headers=UA, timeout=30, params={
        "action": "query", "format": "json", "list": "allcategories", "acprefix": pre, "aclimit": 200, "acprop": "size"}).json()
    for c in r.get("query", {}).get("allcategories", []):
        print(f"CAT {c['*']} | files={c.get('files')}")
