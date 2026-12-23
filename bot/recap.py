"""Rezumatul săptămânii (duminica): „5 stories you missed”, carusel de salvat, din postările trimise."""
import datetime as dt
import random

from . import backgrounds, config, render

NUM = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]


def pick_week(conn, now=None, n=5):
    """Ultimele 7 zile: câte o știre din fiecare campionat întâi (varietate), apoi cele mai noi."""
    now = now or dt.datetime.now(dt.timezone.utc)
    since = int((now - dt.timedelta(days=7)).timestamp())
    rows = [dict(r) for r in conn.execute(
        "SELECT id, series, headline, summary, created FROM posts WHERE created >= ? AND status IN "
        "('sent','posted','published') AND COALESCE(kind,'regular') IN ('regular','breaking') "
        "AND headline IS NOT NULL ORDER BY created DESC", (since,))]
    picked, seen_series, seen_head = [], set(), set()
    for r in rows:                                     # 1) câte unul pe campionat
        if r["series"] not in seen_series and r["headline"].lower() not in seen_head:
            picked.append(r); seen_series.add(r["series"]); seen_head.add(r["headline"].lower())
    for r in rows:                                     # 2) completăm cu cele mai noi
        if len(picked) >= n:
            break
        if r["headline"].lower() not in seen_head:
            picked.append(r); seen_head.add(r["headline"].lower())
    picked = picked[:n]
    picked.sort(key=lambda r: r["created"])            # în ordinea zilelor
    return picked


def _summary(r):
    import re
    s = (r.get("summary") or "").strip().split(" 🚨")[0].split("\n")[0]
    s = re.sub(r"([a-z0-9)])\s+(A|An|The)\s+(?=[a-z])", r"\1. \2 ", s, count=1)   # „…debut A fresh look” (dek+text lipite)
    sents = re.split(r"(?<=[.!?])\s+", s)
    out = ""
    for x in sents:
        if not x:
            continue
        if len(out) + len(x) > 170 and out:
            break
        out = (out + " " + x).strip()
        if len(out) > 90:
            break
    return out[:200]


def recap_post(conn, out_dir, now=None, seed=None):
    items = pick_week(conn, now)
    if len(items) < 3:
        return None, None
    rng = random.Random(seed)
    now = now or dt.datetime.now(dt.timezone.utc)
    week = now.isocalendar()[1]
    d0 = (now - dt.timedelta(days=6)).strftime("%d %b").upper()
    d1 = now.strftime("%d %b").upper()
    total = len(items) + 2
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    acc0 = config.SERIES_STYLE["OTHER"]["accent"]
    bg0 = backgrounds.generated_background("OTHER", acc0, seed=rng.randint(0, 10**6), size=(render.W, render.H))
    cov = {"series": "OTHER", "tag": "WEEKLY RECAP", "headline": f"{len(items)} stories you missed this week",
           "highlight": [str(len(items))], "dek": f"Week {week} · {d0} – {d1} · Save it for later"}
    p = out_dir / "recap_00.jpg"
    render.cover(bg0, cov, acc0, total).save(p, quality=92)
    files.append(p)
    for i, r in enumerate(items):
        st = config.SERIES_STYLE.get(r["series"], config.SERIES_STYLE["OTHER"])
        acc = st["accent"]
        bg = backgrounds.generated_background(r["series"] if r["series"] in config.SERIES_STYLE else "OTHER", acc,
                                              seed=rng.randint(0, 10**6), size=(render.W, render.H))
        img = render.info(bg, {"title": r["headline"], "body": _summary(r) or r["headline"]}, i + 1, acc, i + 1,
                          total, st["label"])
        p = out_dir / f"recap_{i + 1:02d}.jpg"
        img.save(p, quality=92)
        files.append(p)
    p = out_dir / f"recap_{total - 1:02d}.jpg"
    render.outro(bg0, "Which story was the biggest?", acc0, total - 1, total, "MOTORSPORT").save(p, quality=92)
    files.append(p)
    lines = "\n".join(f"{NUM[i]} {r['headline']}" for i, r in enumerate(items))
    series_tags = []
    for r in items:
        t = {"F1": "#F1", "MOTOGP": "#MotoGP", "WEC": "#WEC", "WRC": "#WRC", "DAKAR": "#Dakar",
             "INDYCAR": "#IndyCar", "FORMULA E": "#FormulaE", "WSBK": "#WorldSBK", "NASCAR": "#NASCAR"}.get(r["series"])
        if t and t not in series_tags:
            series_tags.append(t)
    tags = (["#motorsport"] + series_tags + ["#MotorsportNews"])[:5]
    caption = (f"🗳️ Which story was the biggest this week? Reply with its number 👇\n\n"
               f"📋 {len(items)} stories you missed (week {week})\n\n{lines}\n\n"
               f"📌 Save it so you're up to date before the next race weekend.\n\n"
               f"🇷🇴 Cele mai importante {len(items)} știri din motorsport ale săptămânii, într-un singur carusel.\n\n"
               + " ".join(tags))
    return files, caption
