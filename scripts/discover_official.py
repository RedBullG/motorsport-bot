"""Caută surse oficiale care funcționează: RSS pe site-uri, fluxuri YouTube (după @handle), conturi Bluesky.
Rulează în GitHub Actions (are internet) și afișează ce merge."""
import json
import re
import sys

import feedparser
import requests

UA = {"User-Agent": "Mozilla/5.0 (compatible; MotorsportNewsBot/1.0)"}

RSS = {
    "MotoGP.com": ["https://www.motogp.com/en/news/rss", "https://www.motogp.com/en/rss/news"],
    "FIA": ["https://www.fia.com/rss/press-release", "https://www.fia.com/rss/news", "https://www.fia.com/rss.xml"],
    "WRC.com": ["https://www.wrc.com/en/rss", "https://www.wrc.com/rss"],
    "FIA WEC": ["https://www.fiawec.com/en/news/rss", "https://www.fiawec.com/rss"],
    "McLaren": ["https://www.mclaren.com/racing/feed/", "https://www.mclaren.com/racing/rss/"],
    "Ferrari": ["https://www.ferrari.com/en-EN/formula1/rss", "https://www.ferrari.com/en-EN/rss"],
    "Red Bull Racing": ["https://www.redbullracing.com/int-en/rss", "https://www.redbull.com/int-en/rss/racing"],
    "Mercedes F1": ["https://www.mercedesamgf1.com/feed", "https://www.mercedesamgf1.com/news/rss"],
    "Williams": ["https://www.williamsf1.com/rss", "https://www.williamsf1.com/feed"],
    "Aprilia Racing": ["https://www.apriliaracing.com/en/news/rss"],
    "Ducati": ["https://www.ducati.com/ww/en/news/rss"],
    "Trackhouse": ["https://trackhouseentertainment.com/feed/", "https://www.trackhouseentertainment.com/feed/"],
    "IndyCar": ["https://www.indycar.com/rss", "https://www.indycar.com/News/rss"],
    "NASCAR": ["https://www.nascar.com/feed/", "https://www.nascar.com/news/feed/"],
    "Formula E": ["https://www.fiaformulae.com/en/news/rss"],
    "FRAS (RO)": ["https://www.fras.ro/feed/", "https://fras.ro/feed/"],
    "ERC": ["https://www.fiaerc.com/feed/"],
    "Dakar": ["https://www.dakar.com/en/rss"],
    "WorldSBK": ["https://www.worldsbk.com/en/rss"],
}

YOUTUBE = ["Formula1", "MotoGP", "FIA", "WRC", "FIAWEC", "ScuderiaFerrari", "MercedesAMGPETRONASF1Team",
           "McLaren", "redbullracing", "WilliamsRacing", "AstonMartinF1", "AlpineF1Team", "HaasF1Team",
           "visacashappRB", "AudiF1Team", "CadillacF1Team", "DucatiCorse", "ApriliaRacing", "KTMFactoryRacing",
           "HondaRacingGlobal", "YamahaMotoGP", "TrackhouseRacing", "IndyCar", "NASCAR", "FIAFormulaE",
           "WorldSBK", "DakarRally", "FIAERC", "ToyotaGazooRacingWRC", "HyundaiMotorsport", "MSportLtd",
           "Prema_Racing", "F1Academy", "FIAF2F3"]

BSKY_Q = ["Formula 1", "MotoGP", "FIA", "WRC", "WEC", "Ferrari", "Mercedes F1", "McLaren", "Red Bull Racing",
          "Williams Racing", "Aston Martin F1", "Alpine F1", "Haas F1", "Audi F1", "Cadillac F1", "Ducati Corse",
          "Aprilia Racing", "KTM Factory Racing", "Honda HRC", "Yamaha MotoGP", "Trackhouse", "IndyCar", "NASCAR",
          "Formula E", "WorldSBK", "Dakar", "PREMA", "F1 Academy"]

out = {"rss": {}, "youtube": {}, "bsky": {}}
for name, urls in RSS.items():
    for u in urls:
        try:
            r = requests.get(u, headers=UA, timeout=15)
            f = feedparser.parse(r.content)
            if r.status_code == 200 and len(f.entries) >= 3:
                out["rss"][name] = {"url": u, "n": len(f.entries), "last": f.entries[0].get("title", "")[:80]}
                break
        except Exception:
            pass
    print("RSS", name, out["rss"].get(name, "—"))

for h in YOUTUBE:
    try:
        r = requests.get(f"https://www.youtube.com/@{h}", headers=UA, timeout=15,
                         cookies={"CONSENT": "YES+1", "SOCS": "CAI"})
        m = re.search(r'"channelId":"(UC[\w-]{22})"', r.text) or re.search(r'channel/(UC[\w-]{22})', r.text)
        title = re.search(r'<meta property="og:title" content="([^"]+)"', r.text)
        if m:
            cid = m.group(1)
            f = feedparser.parse(requests.get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}",
                                              headers=UA, timeout=15).content)
            out["youtube"][h] = {"id": cid, "title": title.group(1) if title else "", "n": len(f.entries),
                                 "last": f.entries[0].get("title", "")[:70] if f.entries else ""}
    except Exception as e:
        out["youtube"][h] = {"err": str(e)[:80]}
    print("YT", h, out["youtube"].get(h, "—"))

for q in BSKY_Q:
    try:
        r = requests.get("https://public.api.bsky.app/xrpc/app.bsky.actor.searchActors",
                         params={"q": q, "limit": 5}, headers=UA, timeout=15).json()
        cands = [(a["handle"], a.get("displayName", ""), a.get("followersCount", 0),
                  bool((a.get("verification") or {}).get("verifiedStatus") == "valid"))
                 for a in r.get("actors", [])]
        # followersCount nu vine din search; îl luăm din getProfiles
        if cands:
            prof = requests.get("https://public.api.bsky.app/xrpc/app.bsky.actor.getProfiles",
                                params=[("actors", c[0]) for c in cands], headers=UA, timeout=15).json()
            fc = {p["handle"]: p.get("followersCount", 0) for p in prof.get("profiles", [])}
            cands = [(h, n, fc.get(h, 0), v) for h, n, _, v in cands]
        out["bsky"][q] = sorted(cands, key=lambda c: -c[2])[:3]
    except Exception as e:
        out["bsky"][q] = str(e)[:80]
    print("BSKY", q, out["bsky"][q])

json.dump(out, open("data/official_discovery.json", "w"), indent=1, ensure_ascii=False)
