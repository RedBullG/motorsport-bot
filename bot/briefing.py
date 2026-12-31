"""Briefing-ul de dimineață: un Reel scurt cu cele mai importante 4 știri apărute peste noapte."""
import datetime as dt
import random
import re

from . import backgrounds, config, render, slideshow

NUM = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]
TAGS = {"F1": "#F1", "MOTOGP": "#MotoGP", "WEC": "#WEC", "WRC": "#WRC", "DAKAR": "#Dakar", "INDYCAR": "#IndyCar",
        "FORMULA E": "#FormulaE", "WSBK": "#WorldSBK", "NASCAR": "#NASCAR"}

SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "n": {"type": "integer", "description": "The story number given in the input"},
            "title": {"type": "string", "description": "Max 8 words, punchy, factual headline"},
            "line": {"type": "string", "description": "One sentence, max 130 characters: the key fact, "
                                                      "using ONLY information in the input. It must say something "
                                                      "concrete (who did what, a number, a decision), never just "
                                                      "restate the headline"},
            "news": {"type": "boolean", "description": "true if the story reports something concrete: an event, "
                                                        "announcement, decision, result, signing, rule change, a "
                                                        "death or tribute, or a notable quote. false ONLY for "
                                                        "season reviews, 'key moments' or best-of lists, features, "
                                                        "opinion pieces, nostalgia and pop-culture tie-ins (anime, "
                                                        "games, films), or when the input has too little to explain "
                                                        "it to a casual fan"}},
        "required": ["n", "title", "line", "news"]}},
        "pick_why": {"type": "string", "description": "In ENGLISH, max 90 characters: why the most important "
                                                     "real news story is the biggest of the night, a confident "
                                                     "pundit's take using ONLY facts given"},
        "pick": {"type": "integer", "description": "The story number (n) that pick_why is about"},
        "ro": {"type": "string", "description": "Entirely in Romanian (with diacritics, no English words or "
                                                "phrases), one natural sentence, max 200 characters, summing up "
                                                "the real news stories"}},
    "required": ["items", "pick_why", "pick", "ro"]}

SYSTEM = ("You write a morning motorsport news briefing for Instagram Reels. For each numbered story write a short "
          "headline and one sentence with the key fact. Use ONLY facts in the given text: never add roles, teams, "
          "results or dates from memory. If a story is only a report or rumour, say so ('reportedly', 'could'). "
          "Plain English, no emojis, no hashtags.")


WEIGHT = {"F1": 3.0, "MOTOGP": 2.0, "WEC": 1.2, "WRC": 1.2, "DAKAR": 1.4, "INDYCAR": 1.0, "FORMULA E": 1.0,
          "WSBK": 1.0}


def pick(stories, since_ts, n=4):
    """Știrile de peste noapte, după importanță (surse multe, campionate mari), cel mult 2 pe campionat."""
    roundup = re.compile(r"\b(review|reviewed|ranking|ranked|rated|ratings|best of|top \d+|quiz|podcast|live|"
                         r"moments of|key moments|moments from|year in|recap|gallery|in pictures|power rankings|season review|"
                         r"looking back|look back|lookback|what we learned|highs and lows|report card|verdict|"
                         r"story of|biggest|greatest|memorable|unforgettable)\b", re.I)
    fresh = [s for s in stories if s.newest >= since_ts and s.main.title and not roundup.search(s.main.title)]
    fresh.sort(key=lambda s: -(s.score() * WEIGHT.get(s.main.series, 0.6)))
    out, per = [], {}
    for s in fresh:
        if per.get(s.main.series, 0) >= 2:
            continue
        out.append(s)
        per[s.main.series] = per.get(s.main.series, 0) + 1
        if len(out) >= n:
            break
    return out


def _first_sentence(text, limit=130):
    text = re.sub(r"<[^>]+>|\s+", " ", text or "").strip()
    s = re.split(r"(?<=[.!?])\s+", text)[0] if text else ""
    return s if len(s) <= limit else s[:limit].rsplit(" ", 1)[0] + "…"


def write(stories, n=4):
    """Titlu + o propoziție pentru fiecare știre (Gemini), cu variantă de rezervă din titlul și rezumatul sursei."""
    from .sources import display_source
    base = [{"title": re.sub(r"\s+-\s+[^-]+$", "", s.main.title).strip(),
             "line": _first_sentence(s.main.summary), "series": s.main.series,
             "source": display_source(s.main), "link": s.main.link} for s in stories]
    extra = {"pick_why": "", "pick": 1, "ro": ""}
    keep = list(range(len(base)))
    try:
        from .writer import structured
        user = "\n\n".join(f"{i + 1}. {b['title']}\n{(s.main.summary or '')[:700]}"
                           for i, (b, s) in enumerate(zip(base, stories)))
        res = structured(SYSTEM, user, SCHEMA, "briefing", heavy=False, max_tokens=1500)
        drop = set()
        for it in res.get("items", []):
            i = int(it.get("n", 0)) - 1
            if 0 <= i < len(base) and it.get("title") and it.get("line"):
                base[i]["title"] = it["title"].strip()[:80]
                base[i]["line"] = it["line"].strip()[:160]
                if it.get("news") is False:
                    drop.add(i)
        from .verify import RO_CHARS, RO_WORDS, _similar, _truncated
        for i, b in enumerate(base):           # verificări mecanice: repetă titlul, tăiat, română în engleză
            if _similar(b["line"], b["title"]) > 0.82 or _truncated(b["line"], True) or \
                    RO_CHARS.search(b["title"] + b["line"]) or RO_WORDS.search(b["title"] + " " + b["line"]):
                drop.add(i)
        keep = [i for i in range(len(base)) if i not in drop]
        why = str(res.get("pick_why") or "").strip()[:110]
        if RO_CHARS.search(why) or RO_WORDS.search(why) or _truncated(why, False):
            why = ""
        extra = {"pick_why": why, "pick": int(res.get("pick") or 1),
                 "ro": str(res.get("ro") or "").strip()[:240]}
        print(f"  [briefing] eliminate (nu sunt știri): {[base[i]['title'] for i in sorted(drop)]}")
    except Exception as e:
        print(f"  [briefing] fără AI: {e}")
    for b in base:
        if not b["line"]:
            b["line"] = b["title"]
    pick_i = extra["pick"] - 1
    order = ([pick_i] if pick_i in keep else []) + [i for i in keep if i != pick_i]
    out = [base[i] for i in order][:n]
    if out:
        out[0]["_extra"] = extra
    return out


def build(items, out_dir, now_local, seed=None):
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    total = len(items) + 2
    day = now_local.strftime("%a %d %b").upper()
    acc0 = config.SERIES_STYLE["OTHER"]["accent"]
    bg0 = backgrounds.generated_background("OTHER", acc0, seed=rng.randint(0, 10**6), size=(render.W, render.H))
    files = []
    first = items[0]["title"].rstrip(".")
    cov = {"series": items[0]["series"] if items[0]["series"] in config.SERIES_STYLE else "OTHER",
           "tag": f"MORNING BRIEFING · {day}", "headline": first, "highlight": first.split()[:1],
           "dek": f"+ {len(items) - 1} more stories you missed overnight · under a minute"}
    p = out_dir / "brief_00.jpg"
    render.cover(bg0, cov, acc0, total).save(p, quality=92)
    files.append(p)
    for i, it in enumerate(items):
        st = config.SERIES_STYLE.get(it["series"], config.SERIES_STYLE["OTHER"])
        bg = backgrounds.generated_background(it["series"] if it["series"] in config.SERIES_STYLE else "OTHER",
                                              st["accent"], seed=rng.randint(0, 10**6), size=(render.W, render.H))
        img = render.info(bg, {"title": it["title"], "body": it["line"]}, i + 1, st["accent"], i + 1, total,
                          st["label"])
        p = out_dir / f"brief_{i + 1:02d}.jpg"
        img.save(p, quality=92)
        files.append(p)
    p = out_dir / f"brief_{total - 1:02d}.jpg"
    render.outro(bg0, "Which story matters most? Follow for tomorrow's briefing", acc0, total - 1, total,
                 "MOTORSPORT").save(p, quality=92)
    files.append(p)
    video = out_dir / "briefing.mp4"
    info = slideshow.make_slideshow(files, video, acc0, per=4.6, first=3.4,
                                    cta="FOLLOW FOR TOMORROW'S BRIEFING", seed=rng.randint(0, 10**6))
    return files, video, info


def texts(items, now_local):
    day = now_local.strftime("%d %b %Y")
    lines = "\n".join(f"{NUM[i]} {it['title']}" for i, it in enumerate(items))
    long_lines = "\n\n".join(f"{NUM[i]} {it['title']}\n{it['line']}" for i, it in enumerate(items))
    tags = ["#Motorsport"]
    for it in items:
        t = TAGS.get(it["series"])
        if t and t not in tags:
            tags.append(t)
    tags = (tags + ["#MotorsportNews", "#Racing"])[:5]
    sources = ", ".join(sorted({it["source"] for it in items if it["source"]})) or "News"
    ro = (items[0].get("_extra") or {}).get("ro", "")
    caption = (f"☕ {items[0]['title']} – and {len(items) - 1} more stories you missed overnight\n\n{long_lines}\n\n"
               f"🗳️ Which one matters most? Reply with its number 👇\n"
               f"🔔 Follow for your briefing every morning.\n\n" + (f"🇷🇴 {ro}\n\n" if ro else "") +
               f"Source: {sources}\n\n" + " ".join(tags))
    yt_title = f"Motorsport Morning Briefing – {day} #Shorts"
    yt_desc = (f"☕ {len(items)} motorsport stories from overnight, in under a minute.\n\n{long_lines}\n\n"
               f"🔔 Subscribe for a new briefing every morning.\n\n"
               f"📲 Follow us for daily motorsport news:\n📸 Instagram: {config.INSTAGRAM_URL}\n"
               f"🎵 TikTok: {config.TIKTOK_URL}\n📣 Telegram: {config.TELEGRAM_URL}\n"
               f"🦋 Bluesky: {config.BLUESKY_URL}\n𝕏 X: {config.X_URL}\n\nSources: {sources}\n\n" + " ".join(tags))
    tiktok = (f"☕ {items[0]['title']} + {len(items) - 1} more · Morning Briefing\n\n{lines}\n\nWhich one matters most? 👇\n"
              f"Follow for your briefing every morning 🏁\n▶️ YouTube: youtube.com/@motorsport_news_intl\n\n"
              + " ".join(tags))
    sky = {"headline": f"☕ Morning Briefing – {day}", "dek": lines, "hashtags": tags[1:3], "series": "OTHER",
           "alt_text": "Morning motorsport news briefing: " + "; ".join(it["title"] for it in items)}
    why = (items[0].get("_extra") or {}).get("pick_why", "") or "the biggest story of the night"
    first_comment = (f"📌 My pick: 1 – {why.rstrip('.')}. Agree, or is another one bigger? "
                     f"Reply {', '.join(str(i + 1) for i in range(len(items) - 1))} or {len(items)} 👇")
    sky["first_comment"] = first_comment
    return caption, yt_title, yt_desc, tiktok, sky
