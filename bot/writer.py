"""Textul postării: alege cea mai bună știre și scrie conținutul
(titlu, slide-uri, descriere, hashtag-uri).

Furnizori (config.TEXT_AI):
  "gemini"    – Google Gemini, nivel gratuit (implicit dacă există GEMINI_API_KEY)
  "anthropic" – Claude (plătit, opțional)
  "none"      – fără AI: text extras direct din știre (gratuit, calitate mai slabă)
Dacă AI-ul dă eroare (de ex. limita gratuită), se trece automat pe "none".
"""
import json
import re
import time

import requests

from . import config


# ================================================================ apel AI generic
def _anthropic(model, system, user, schema, name, max_tokens):
    import anthropic
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    tool = {"name": name, "description": "Return the structured result.", "input_schema": schema}
    resp = client.messages.create(model=model, max_tokens=max_tokens, system=system,
                                  messages=[{"role": "user", "content": user}],
                                  tools=[tool], tool_choice={"type": "tool", "name": name})
    for block in resp.content:
        if block.type == "tool_use":
            return block.input
    raise RuntimeError("Claude nu a întors JSON")


def _gemini(model, system, user, schema, max_tokens, think=True):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    prompt = (user + "\n\nRespond ONLY with a JSON object that follows this JSON Schema exactly "
              "(all required fields present):\n" + json.dumps(schema))
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7,
                             "maxOutputTokens": max_tokens},
    }
    if think:
        # Gândire redusă = răspuns mult mai rapid; dacă modelul nu acceptă opțiunea, reîncearcă fără
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": "low"}
    r = requests.post(url, headers={"x-goog-api-key": config.GEMINI_API_KEY}, json=body, timeout=120)
    if r.status_code == 400 and think and "think" in r.text.lower():
        return _gemini(model, system, user, schema, max_tokens, think=False)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini {model} HTTP {r.status_code}: {r.text[:300]}")
    parts = r.json()["candidates"][0]["content"]["parts"]
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    text = re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()
    return json.loads(text)


def structured(system, user, schema, name, heavy=True, max_tokens=4000, lite_first=False):
    """Întoarce un dict conform schemei, folosind furnizorul configurat."""
    if config.TEXT_AI == "anthropic":
        model = config.MODEL_WRITE if heavy else config.MODEL_PICK
        return _anthropic(model, system, user, schema, name, max_tokens)
    if config.TEXT_AI == "gemini":
        last = None
        models = list(config.GEMINI_MODELS)
        if lite_first:                      # verificarea începe cu modelele lite: altă cotă decât scrierea
            models = [m for m in models if "lite" in m] + [m for m in models if "lite" not in m]
        for model in models:
            for attempt in range(2):
                try:
                    return _gemini(model, system, user, schema, max_tokens)
                except Exception as e:
                    last = e
                    print(f"  [AI] {model}: {e}", flush=True)
                    if any(k in str(e) for k in ("HTTP 404", "HTTP 400", "HTTP 503", "timed out")):
                        break          # model inexistent, supraîncărcat sau lent: trece la următorul
                    time.sleep(15 if "429" in str(e) else 2)
        raise RuntimeError(f"Gemini indisponibil: {last}")
    raise RuntimeError("Fără AI configurat")


# ================================================================ alegerea știrii
PICK_SCHEMA = {
    "type": "object",
    "properties": {
        "choice": {"type": "integer", "description": "Index of chosen story, or -1 to skip"},
        "reason": {"type": "string"},
    },
    "required": ["choice", "reason"],
}

PICK_SYSTEM = """You are the editor of a fast-growing international motorsport news Instagram account.
Pick the ONE story most likely to get engagement right now (reach, comments, saves).
Prefer: breaking news, official confirmations, driver/rider moves, penalties and controversies,
race results, big technical stories, quotes that spark debate.
PEOPLE FIRST: our analytics show stories built around a person (a star driver/rider, a team boss, an
engineer) with a narrative – conflict, rivalry, behind-the-scenes, "almost happened", origin stories –
get 5-10x more views than dry announcements (launch dates, sponsor deals, calendar notes). Prefer them,
unless the announcement is genuinely major.
Avoid: TV schedules / "how to watch" pieces, betting, live blogs, galleries, quizzes,
podcasts, minor stories, and anything that covers the same topic as a recently posted headline.
The editor's feedback (stories they posted vs rejected) shows their taste: follow it.
Two stories are THE SAME TOPIC if they come from the same event, interview, press conference or
announcement, or are about the same person/team in the same situation – even when the headlines
emphasise different quotes. Never pick a story that is the same topic as an already posted one,
unless there is a genuinely NEW development (e.g. rumour -> official confirmation). Another outlet's
report, new details, a new angle or another quote about the SAME rumour is NOT a new development.
WHAT OUR AUDIENCE WATCHES MOST (Instagram + YouTube analytics, Dec 2026), in order of priority:
1) Star names with a story, in F1 or MotoGP (Verstappen, Hamilton, Norris, Alonso, Marc Marquez,
   Bagnaia, Acosta...): our top Shorts were Verstappen (1,259 views) and Marquez (1,234 views).
   On Instagram F1 does a bit better than MotoGP, so with equal quality prefer F1.
2) Useful, saveable stories: calendars, launch dates, rule changes explained, line-ups.
3) Light, fun, personality stories (pranks, Secret Santa, funny quotes, off-track moments).
WEC, WRC, Dakar and others stay welcome when the story is big or has a strong personality angle.
3b) The human side of drivers: charity, family, mental health, personal confessions, friendships and
   rivalries off track (e.g. Norris saying his MBE for charity means more than his title). These drew the
   most outside comments of any posts so far, so prefer them when the story is concrete and fresh.
4) Romanian drivers and riders, at home and abroad (F4, Formula Regional, GT, WEC, rallies): NOT a focus
   and no bonus. Judge them like any other story: pick one only when there is real, concrete news (a
   result, signing or milestone) that stands up on its own next to today's other stories. Never pick a
   weak Romanian story over a stronger international one. Sources may be in Romanian: that is fine, the
   post is written in English.
We post only 3 times a day, so every pick must be strong.
Return -1 if nothing is genuinely worth posting."""

JUNK = re.compile(r"(?i)\b(how to watch|what time|live (blog|updates|stream)|as it happened|gallery|"
                  r"quiz|podcast|betting|odds|tv schedule|start time|farewell to|tribute to|remembering|"
                  r"looking back|look back|in memoriam|career in pictures|the story of|why we'll miss|"
                  r"rated|ranked|ranking|review of)\b")


def _similar(a, b):
    ta = {w for w in re.findall(r"[a-z0-9]+", a.lower()) if len(w) > 3}
    tb = {w for w in re.findall(r"[a-z0-9]+", b.lower()) if len(w) > 3}
    return bool(ta and tb) and len(ta & tb) / len(ta | tb) > 0.4


NAME_STOP = {"Formula", "Grand", "Prix", "Team", "Why", "What", "How", "The", "This", "That", "With", "After",
             "Before", "From", "Into", "Over", "Will", "Could", "Says", "Reveals", "Shorts", "World", "Championship",
             "Season", "Race", "Racing", "News", "Report", "Reports", "Here", "When", "Where", "Boss", "Driver",
             "Rider", "Principal", "Move", "Deal", "Shock", "Contract", "Future", "Role", "Chief", "Former"}


def _names(title):
    """Numele proprii dintr-un titlu (persoane, echipe, locuri)."""
    return {w for w in re.findall(r"\b[A-Z][a-zA-Z\u00C0-\u017F'.-]{3,}", title or "") if w not in NAME_STOP}


def _same_people(title, recent_24h):
    """Aceleași două nume proprii ca o postare din ultimele 24 h (ex. Horner + Ferrari) = același subiect."""
    if re.search(r"(?i)\b(official|confirm\w*|announc\w*|signs?|signed|appoint\w*|named)\b", title or ""):
        return False                                    # o confirmare oficială e o noutate reală
    n = _names(title)
    return any(len(n & _names(h)) >= 2 for h in recent_24h)


def pick_story(stories, recent_headlines, feedback, topics=None, recent_24h=()):
    candidates = [i for i, s in enumerate(stories)
                  if not JUNK.search(s.main.title)
                  and not any(_similar(s.main.title, h) for h in recent_headlines)
                  and not _same_people(s.main.title, recent_24h)]
    if not candidates:
        return -1, "nimic nou relevant"
    if config.TEXT_AI != "none":
        lines = []
        for i in candidates[:40]:
            s = stories[i]
            srcs = ", ".join(sorted({a.source for a in s.articles}))
            lines.append(f"[{i}] ({s.main.series}; {s.n_sources} source(s): {srcs})\n"
                         f"    {s.main.title}\n    {s.main.summary[:220]}")
        user = ("CANDIDATE STORIES:\n" + "\n".join(lines) +
                "\n\nALREADY POSTED (last 48h) – do NOT pick anything about the same event, press "
                "conference, announcement or person-in-the-same-situation, even if the angle or wording "
                "differs:\n" +
                ("\n".join(f"- {h}" for h in (topics or recent_headlines)) or "(none)") +
                "\n\nEDITOR FEEDBACK:\n" + json.dumps(feedback))
        try:
            out = structured(PICK_SYSTEM, user, PICK_SCHEMA, "pick_story", heavy=False, max_tokens=1500)
            ch = int(out.get("choice", -1))
            if ch < 0:                             # zi liniștită: a doua încercare, cu ștacheta mai jos
                user2 = user + ("\n\nQUIET NEWS DAY: this is a scheduled post slot and the account must post. "
                                "Pick the BEST AVAILABLE genuine news story (a concrete event, announcement, quote, "
                                "signing, date or result), even if it is not huge. Return -1 ONLY if every candidate "
                                "is a recap, best-of list, betting piece, opinion column or a duplicate of ALREADY "
                                "POSTED.")
                out = structured(PICK_SYSTEM, user2, PICK_SCHEMA, "pick_story", heavy=False, max_tokens=1500)
                ch = int(out.get("choice", -1))
            return ch, out.get("reason", "")
        except Exception as e:
            print(f"  [AI] alegere fără AI: {e}")
    return candidates[0], "cel mai mare scor (surse + noutate)"


# ================================================================ scrierea postării
WRITE_SCHEMA = {
    "type": "object",
    "properties": {
        "series": {"type": "string", "enum": ["F1", "F2", "MOTOGP", "MOTO2", "WSBK", "WRC", "DAKAR", "WEC",
                                              "GT", "DTM", "FORMULA E", "INDYCAR", "NASCAR", "F3", "JUNIOR",
                                              "ROMANIA", "OTHER"],
                   "description": "ROMANIA for any story about a Romanian driver or rider (in any series) or a "
                                  "Romanian event; JUNIOR for F4 / Formula Regional / karting"},
        "tag": {"type": "string",
                "enum": ["BREAKING", "OFFICIAL", "RESULT", "ANALYSIS", "TECH", "RUMOUR", "QUOTE", "NEWS"],
                "description": "RUMOUR whenever the main claim comes from media reports, sources or talks and is "
                               "not officially confirmed (contracts, salaries, transfers, sackings 'set to', "
                               "'in talks'). Then the headline and text must say 'reportedly' / 'report' and name "
                               "the outlet or journalist. OFFICIAL only for confirmed announcements."},
        "team": {"type": "string", "description": "Main team/manufacturer in the story, lowercase, or ''"},
        "headline": {"type": "string", "description": "Cover headline, max 9 words, punchy, factual"},
        "highlight": {"type": "array", "items": {"type": "string"},
                      "description": "1-2 words from the headline to colour as accent (names, numbers)"},
        "dek": {"type": "string", "description": "One short line under the headline, max 16 words"},
        "hook": {"type": "string",
                 "description": "Small kicker label shown above the video headline, 2-4 words, e.g. "
                                "'FERRARI SHAKE-UP', 'TITLE DECIDER', 'NEW SIGNING'. Factual, no clickbait."},
        "video_points": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string"},
                         "description": "The story for the short video in exactly 3 full sentences, 70-95 "
                                        "characters each (viewers watch ~16 seconds on average, so be tight), "
                                        "each understandable on its own with names and numbers. Sentence 1 MUST "
                                        "be the most surprising fact or quote of the story (the payoff of the "
                                        "tease), 2) the key context, 3) why it matters / what happens next."},
        "point_big": {"type": "array", "minItems": 3, "maxItems": 3,
                      "items": {"type": "object", "properties": {
                          "label": {"type": "string", "description": "1-3 words, e.g. 'Sensors', 'Every second', 'Contract'"},
                          "big": {"type": "string", "description": "The key NUMBER for that video point (it must "
                                                                   "contain digits), max 8 characters, e.g. '240+', '1.1M', "
                                                                   "'2028', 'P3', '10'. Never a name or an ordinary word. "
                                                                   "Empty string if the point has no number."}},
                          "required": ["label", "big"]},
                      "description": "For each of the 3 video_points (same order): the giant keyword/number shown "
                                     "above it, with a small label. Must be a fact from that point."},
        "facts": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string"},
                  "description": "3 ultra-short key facts for a strip like '3 ROUNDS · 6 WEEKS · POINTS CARRY OVER', "
                                 "each max 22 characters, concrete (numbers, names, dates)."},
        "place": {"type": "string",
                  "description": "Where the story happens, 1-3 words (city, circuit or country), e.g. 'MARANELLO', "
                                 "'ABU DHABI', 'SILVERSTONE'. Empty string if unknown."},
        "circuit": {"type": "string",
                    "description": "ONLY if the story is about a specific race track or a race weekend at it, the "
                                   "track's location name (e.g. 'Monza', 'Spa', 'Silverstone', 'Suzuka'). Empty "
                                   "string for anything else (transfers, contracts, team news, interviews)."},
        "tease": {"type": "string",
                  "description": "2-5 words shown ALONE, huge, in the first second of the video to stop people "
                                 "scrolling; it must point at the most surprising fact (sentence 1 answers it) "
                                 "scrolling: a sharp question or teaser naming the person, true to the story. "
                                 "Max 24 characters. E.g. 'Verstappen said NO?', 'Horner to Ferrari?', "
                                 "'Hamilton's new boss'."},
        "tiktok": {"type": "string",
                   "description": "TikTok caption written for TikTok, max 220 characters, 2-3 complete sentences "
                                  "(never cut off mid-sentence): first a punchy hook with the key name, then the one "
                                  "fact that makes it interesting, then a short question to the viewer. Facts from "
                                  "the story only. 1-2 emojis max, no hashtags, no links."},
        "yt_title": {"type": "string",
                     "description": "YouTube Shorts title, max 60 characters, written as a story with curiosity but "
                                    "strictly factual, names the person and carries tension (a near-miss, a warning, a "
                                    "conflict, a surprising opinion). Our best Shorts (Dec 2026, most viewers kept "
                                    "watching): 'How Verstappen almost rejected his legendary race engineer', "
                                    "'Marc Marquez's warning to MotoGP after retirement', 'Why Martin Brundle thinks "
                                    "Lewis Hamilton is isolated at Ferrari'. Purely technical or history-only "
                                    "titles with no tension kept far fewer viewers: 'The History Behind Max Verstappen's DTM Mercedes' "
                                    "got clicks but only 15% kept watching. Never open with 'The history behind', "
                                    "'Everything about', 'Here is' or 'All you need to know'. Patterns: 'How X almost …', "
                                    "'X's warning to …', 'Why X thinks …', 'The real reason …'. "
                                    "No hashtags, no ALL CAPS, no clickbait that the video does not answer."},
        "slides": {"type": "array", "minItems": 2, "maxItems": 4,
                   "items": {"type": "object", "properties": {
                       "title": {"type": "string", "description": "Max 5 words"},
                       "body": {"type": "string", "description": "Max 200 characters"}},
                       "required": ["title", "body"]}},
        "stat": {"type": "object", "description": "Optional key number; empty strings if none",
                 "properties": {"value": {"type": "string", "description": "e.g. '0.087s', 'P3', '7'"},
                                "label": {"type": "string", "description": "Max 8 words"}},
                 "required": ["value", "label"]},
        "question": {"type": "string", "description": "Debate question for comments, max 10 words"},
        "poll": {"type": "object",
                 "description": "A binary either/or question people can answer in one tap or one letter. It must be "
                                "a real opinion split about THIS story, never a fact quiz, and never about something "
                                "already decided (no 'Can Ducati find a replacement?' if the replacement is signed; "
                                "ask about what is still open, e.g. 'Will Acosta beat Marquez's record?'). E.g. {question: 'Right "
                                "call by Yamaha?', a: 'Yes', b: 'No'} or {question: 'Who wins the 2027 title?', "
                                "a: 'Verstappen', b: 'Norris'}.",
                 "properties": {
                     "question": {"type": "string", "description": "Max 45 characters, ends with '?'"},
                     "a": {"type": "string", "description": "Option A, max 16 characters"},
                     "b": {"type": "string", "description": "Option B, max 16 characters"},
                     "pick": {"type": "string", "enum": ["A", "B"],
                              "description": "Which option the page itself backs in its pinned comment"},
                     "why": {"type": "string",
                             "description": "Max 90 characters: a short, confident pundit's reason for the pick, "
                                            "based ONLY on facts in this story (no outside facts, no insults). "
                                            "Written so people want to disagree. E.g. 'He's 41 and still the "
                                            "best racer on the grid on Sundays.'"}},
                 "required": ["question", "a", "b", "pick", "why"]},
        "caption": {"type": "string",
                    "description": "Instagram caption, 400-900 chars, structured so it can be scanned in 3 seconds: "
                                   "(1) a hook line that starts with ONE fitting emoji (🚨 only for real breaking news); "
                                   "(2) an empty line; (3) 3-4 short lines (max 90 characters each), each one fact (who / when / what changes / "
                                   "why it matters), each line STARTING with one fitting emoji used as a bullet, e.g. "
                                   "'📅 Decision expected in January', '👤 Vasseur's future now in doubt', "
                                   "'🔁 First team-boss change since 2023', '📍 Silverstone, 4-6 July'; "
                                   "Do NOT add a question at the end: the poll question is added automatically above the "
                                   "caption. Emoji ONLY at the start "
                                   "of a line, never inside a sentence and never replacing words. Max 5 emoji in total, "
                                   "no two lines with the same emoji. No hashtags."},
        "hashtags": {"type": "array", "items": {"type": "string"}, "minItems": 4, "maxItems": 5,
                     "description": "Exactly the 4-5 most relevant hashtags (Instagram allows max 5), ordered: "
                                    "(1) the series tag, e.g. #F1 / #MotoGP / #WEC; (2) the main driver/rider, e.g. "
                                    "#MaxVerstappen; (3) the team, e.g. #RedBullRacing; (4) the event or topic, e.g. "
                                    "#DakarRally, #F1Launch, #SilverstoneGP; (5) optional second series tag, e.g. "
                                    "#Formula1. Skip a slot if it does not apply. No generic tags like #racing, "
                                    "#news, #viral, #fyp."},
        "image_queries": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 3,
                          "description": "Searches for a free photo library (Wikimedia Commons), from specific to "
                                         "general, 2-5 English words each. Use real names: driver + team, then team "
                                         "+ series car, then series. E.g. ['Max Verstappen Red Bull', "
                                         "'Red Bull Racing Formula One car', 'Formula One race']"},
        "summary_ro": {"type": "string",
                       "description": "Short summary of the story in natural Romanian (with diacritics), "
                                      "2-3 sentences, max 350 characters, same facts as the caption."},
        "image_prompt": {"type": "string",
                         "description": "Scene for an AI background photo. Generic vehicles only: NO real "
                                        "people, NO faces, NO text, NO logos, NO real team liveries."},
        "alt_text": {"type": "string", "description": "Accessibility description of the cover, max 25 words"},
        "format_hint": {"type": "string", "enum": ["video", "carousel"],
                        "description": "'video' for punchy, fast-to-grasp stories (breaking news, results, "
                                       "transfers, quotes); 'carousel' for detail-heavy stories worth reading "
                                       "slowly (analysis, technical, regulations)."},
    },
    "required": ["series", "tag", "team", "headline", "highlight", "dek", "hook", "tease", "video_points", "point_big", "facts", "place", "circuit", "tiktok", "yt_title", "slides", "stat",
                 "question", "poll", "caption", "hashtags", "image_queries", "summary_ro", "image_prompt", "alt_text", "format_hint"],
}

def _clean_tease(t, n=40):
    """Teaserul apare uriaș în prima secundă: niciodată tăiat în mijlocul unui cuvânt. Prea lung -> fără teaser."""
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else ""


def _clean_big(x):
    """Cifra uriașă de deasupra unei idei: doar numere (cu cifre). Cuvintele simple ('SMALL', un nume) nu spun nimic
    singure pe ecran, așa că le scoatem și ideea rămâne doar cu textul ei."""
    big = str(x.get("big", "") or "").strip()[:10]
    lab = str(x.get("label", "") or "").strip()[:24]
    if not any(ch.isdigit() for ch in big):
        return {"label": "", "big": ""}
    return {"label": lab, "big": big}


WRITE_SYSTEM = """You write Instagram carousel posts for an international motorsport news account.
Rules:
- Write ORIGINAL text in your own words. Never copy sentences from the sources.
- Only state facts that are in the source material. If something is a rumour, say so.
- Never add people's current roles, teams or records from memory: your memory may be out of date
  (e.g. someone may have left a team). Describe a person's role only as the sources describe it.
- Background you may rely on (never contradict it, never add it unless relevant): from 2027 MotoGP uses 850cc
  engines and Pirelli tyres and a new weekend format – Sprint Qualifying on Friday sets the Sprint grid,
  Grand Prix qualifying (Q1 + Q2) on Saturday sets the Grand Prix grid (two separate grids), no Sunday warm-up.
- Clear, energetic, modern English. Short sentences. No hype words like "shocking" unless true.
- Slides tell the story in order: what happened -> key details -> why it matters / what's next.
- Each slide body is self-contained and under 200 characters.
- Hashtags: specific and relevant (series, team, driver surname), 4-8 total.
- summary_ro: a natural Romanian summary (correct diacritics: ă, â, î, ș, ț), not a word-by-word translation.
  Write it like a Romanian sports journalist. Beware of false friends: humility = modestie/smerenie
  (NEVER "umilință", which means humiliation); eventually = în cele din urmă (not "eventual");
  actually = de fapt (not "actual"); sensible = rezonabil/înțelept; to pretend = a se preface;
  to realise = a-și da seama; consistent = constant; team principal = șef de echipă / director de echipă;
  pole position = pole position; race engineer = inginer de cursă; pit wall = zidul boxelor.
  If a phrase has no natural Romanian equivalent, rephrase the idea instead of translating literally.
- video_points must make sense to a viewer who has never heard of the story: name who, what and why.
  Most viewers NEVER read the description, so headline + dek + the 3 video_points together must carry
  the whole story on their own: every essential fact (who, what, when, key number or quote, why it
  matters, what happens next) has to be on screen. Nothing important may exist only in the caption."""

SERIES_TAGS = {"F1": "#F1", "F2": "#F2", "MOTOGP": "#MotoGP", "MOTO2": "#Moto2", "WSBK": "#WorldSBK",
               "WRC": "#WRC", "DAKAR": "#Dakar", "WEC": "#WEC", "GT": "#GTRacing", "DTM": "#DTM",
               "FORMULA E": "#FormulaE", "INDYCAR": "#IndyCar", "NASCAR": "#NASCAR", "F3": "#F3", "JUNIOR": "#RoadToF1",
               "ROMANIA": "#RomanianMotorsport", "OTHER": "#Racing"}
SERIES_WORDS = {"F1": "Formula One", "F2": "Formula 2", "MOTOGP": "MotoGP", "MOTO2": "Moto2",
                "WSBK": "Superbike World Championship", "WRC": "World Rally Championship", "DAKAR": "Dakar Rally",
                "WEC": "World Endurance Championship", "GT": "GT3 race", "DTM": "DTM", "FORMULA E": "Formula E",
                "INDYCAR": "IndyCar", "NASCAR": "NASCAR Cup Series", "F3": "Formula 3",
                "JUNIOR": "Formula 4 race car", "ROMANIA": "motor racing", "OTHER": "motor racing"}


def _normalize(data, story):
    data.setdefault("series", story.main.series if story.main.series in config.SERIES_STYLE else "OTHER")
    if data["series"] not in config.SERIES_STYLE:
        data["series"] = "OTHER"
    data.setdefault("tag", "NEWS")
    data.setdefault("team", "")
    data.setdefault("highlight", [])
    data.setdefault("dek", "")
    data["slides"] = [s for s in data.get("slides", []) if s.get("title") and s.get("body")][:4]
    data.setdefault("stat", {"value": "", "label": ""})
    data["hook"] = str(data.get("hook") or "").strip()
    pts = [str(x).strip() for x in (data.get("video_points") or []) if str(x).strip()]
    data["video_points"] = [x if len(x) <= 150 else x[:147].rsplit(" ", 1)[0] + "…" for x in pts][:3]
    data["yt_title"] = str(data.get("yt_title") or "").strip()
    data["tiktok"] = re.sub(r"#\S+", "", str(data.get("tiktok") or "")).strip()
    data["tease"] = _clean_tease(data.get("tease"))
    data["facts"] = [str(x).strip() for x in (data.get("facts") or []) if str(x).strip()][:3]
    data["point_big"] = [_clean_big(x) for x in (data.get("point_big") or []) if isinstance(x, dict)][:3]
    data["place"] = str(data.get("place") or "").strip()
    data["circuit"] = str(data.get("circuit") or "").strip()
    if not isinstance(data["stat"], dict):
        data["stat"] = {"value": "", "label": ""}
    data["stat"] = {"value": str(data["stat"].get("value", "") or ""), "label": str(data["stat"].get("label", "") or "")}
    data.setdefault("question", "What do you think?")
    p = data.get("poll") if isinstance(data.get("poll"), dict) else {}
    q = str(p.get("question") or data["question"]).strip()[:60]
    a, b = str(p.get("a") or "Yes").strip()[:20], str(p.get("b") or "No").strip()[:20]
    if not q.endswith("?"):
        q = q.rstrip(".!") + "?"
    pick = str(p.get("pick") or "").strip().upper()[:1]
    why = re.sub(r"\s+", " ", str(p.get("why") or "")).strip()[:110]
    data["poll"] = {"question": q, "a": a, "b": b, "pick": pick if pick in ("A", "B") else "", "why": why}
    data.setdefault("caption", data.get("dek", ""))
    data["hashtags"] = ["#" + str(h).lstrip("#").replace(" ", "") for h in data.get("hashtags", [])][:5]
    qs = [str(q) for q in (data.get("image_queries") or []) if str(q).strip()]
    general = SERIES_WORDS.get(data["series"], "motor racing")
    if general not in qs:
        qs.append(general)
    data["image_queries"] = qs[:4]
    data.setdefault("summary_ro", "")
    if data.get("format_hint") not in ("video", "carousel"):
        data["format_hint"] = "video" if data.get("tag") in ("BREAKING", "RESULT", "OFFICIAL", "QUOTE") else "carousel"
    data.setdefault("image_prompt", "race cars at speed on a racetrack at dusk")
    data.setdefault("alt_text", data.get("headline", ""))
    return data


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if 25 <= len(s.strip()) <= 230]


def basic_post(story, full_texts):
    """Fără AI: construiește postarea din titlu și primele propoziții ale articolului."""
    a = story.main
    texts = [(full_texts.get(x.link) or x.summary or "") for x in story.articles]
    text = max(texts, key=len) if texts else ""
    sents = _sentences(text) or [a.summary[:200] or a.title]
    titles = ["What happened", "Key details", "What's next"]
    slides = [{"title": titles[i], "body": s} for i, s in enumerate(sents[1:4] if len(sents) > 2 else sents[:2])]
    if len(slides) < 2:
        slides = [{"title": "What happened", "body": sents[0]}]
    words = a.title.split()
    head = re.sub(r"\s+[-|–]\s+[^-|–]+$", "", a.title).strip()       # fără „ - Sursa”
    if len(head) > 80:                                                # tăiat la cuvânt, niciodată pe „of/the”
        cut = head[:80].rsplit(" ", 1)[0].split()
        while cut and re.sub(r"\W", "", cut[-1].lower()) in ("of", "the", "a", "an", "and", "to", "in", "for", "with", "on"):
            cut.pop()
        head = " ".join(cut)
    caps = [w for w in words if w[:1].isupper() and len(w) > 3][:1]
    series = a.series if a.series in config.SERIES_STYLE else "OTHER"
    team = next((t for t in config.TEAM_COLORS if t in a.title.lower()), "")
    return {
        "series": series, "tag": "NEWS", "team": team, "headline": head, "highlight": caps,
        "dek": sents[0] if len(sents) > 2 and len(sents[0]) <= 140 else "",
        "slides": slides, "stat": {"value": "", "label": ""},
        "question": "Big news or overhyped?",
        "poll": {"question": "Big news or overhyped?", "a": "Big news", "b": "Overhyped"},
        "caption": _fallback_caption(a.title, sents),
        "hashtags": [SERIES_TAGS.get(series, "#Racing"), "#Motorsport"],
        "image_queries": [q for q in [f"{team} {SERIES_WORDS.get(series, '')}".strip() if team else "",
                                      SERIES_WORDS.get(series, "motor racing")] if q],
        "summary_ro": "", "image_prompt": "race cars on track", "format_hint": "",
        "alt_text": a.title,
    }


def write_post(story, full_texts, extra=""):
    if config.TEXT_AI != "none":
        src_blocks = []
        for a in story.articles[:3]:
            body = full_texts.get(a.link) or a.summary
            src_blocks.append(f"SOURCE: {a.source}\nTITLE: {a.title}\nTEXT:\n{body}")
        user = "Write the post for this story (in English; if a source is in Romanian or another language, " \
               "translate its facts faithfully).\n\n" + (extra + "\n\n" if extra else "") + \
               "\n\n---\n\n".join(src_blocks)
        try:
            data = _normalize(structured(WRITE_SYSTEM, user, WRITE_SCHEMA, "post_content"), story)
            if data.get("headline") and len(data["slides"]) >= 1:
                return data
        except Exception as e:
            print(f"  [AI] scriere fără AI: {e}")
    return basic_post(story, full_texts)


def first_comment(content):
    """Primul comentariu, pus imediat după postare: oamenii răspund mai ușor la un comentariu decât la descriere."""
    p = content.get("poll") or {}
    if not p.get("question"):
        return ""
    head = f"{p['question']}\n\n🅰️ {p['a']}\n🅱️ {p['b']}"
    if p.get("pick") in ("A", "B") and p.get("why"):
        side = "🅰️ " + p["a"] if p["pick"] == "A" else "🅱️ " + p["b"]
        return f"{head}\n\nWe're going {side}: {p['why'].rstrip('.')}.\nAgree or not? Reply A or B 👇"
    return f"{head}\n\nReply A or B 👇"


def cap_hashtags(text, n=5):
    """Plasă de siguranță: păstrează doar primele n hashtag-uri dintr-o descriere (limita Instagram)."""
    count = 0

    def keep(m):
        nonlocal count
        count += 1
        return m.group(0) if count <= n else ""
    out = re.sub(r"(?<![\w/])#\w+", keep, text)
    return re.sub(r"[ \t]{2,}", " ", out).replace(" \n", "\n").strip()


def _fallback_caption(title, sents):
    """Descriere de rezervă (când Gemini nu răspunde), în același stil: titlu + 2-3 rânduri marcate."""
    t = title.strip().strip('"“”')
    norm = lambda x: re.sub(r"\W+", " ", x.lower()).strip()
    facts = [x.strip() for x in sents if norm(x)[:40] != norm(t)[:40] and len(x.strip()) > 25][:3]
    marks = ["📌", "🔎", "➡️"]
    body = "\n".join(f"{m} {f}" for m, f in zip(marks, facts))
    return f"🏁 {t}\n\n{body}" if body else f"🏁 {t}"


def build_caption(content, story):
    from .sources import display_source
    sources = sorted({display_source(a) for a in story.articles} - {""}) or ["News"]
    cap = content["caption"].strip()
    poll = content.get("poll") or {}
    if poll.get("question"):
        # Dezbaterea, primul lucru citit (apare și în previzualizarea din feed); la final, chemarea la vot.
        lines = cap.splitlines()
        while lines and lines[-1].strip().endswith(("?", "👇", "? 👇")):
            lines.pop()                       # dacă Gemini a pus totuși o întrebare la final, o scoatem
        cap = (f"🗳️ {poll['question']}\n🅰️ {poll['a']}   🅱️ {poll['b']}\n\n" + "\n".join(lines).strip() +
               "\n\n👇 Comment A or B")
    if content.get("summary_ro"):
        cap += f"\n\n🇷🇴 {content['summary_ro'].strip()}"
    cap += f"\n\n📰 Source: {', '.join(sources)}"
    # Instagram permite max. 5 hashtag-uri: întâi cel al campionatului, apoi cele specifice; #motorsport doar dacă e loc.
    series_tag = SERIES_TAGS.get(content.get("series", "OTHER"), "")
    tags, seen = [], set()
    for h in [series_tag] + list(content.get("hashtags", [])) + ["#motorsport"]:
        t = "#" + str(h).lstrip("#").replace(" ", "")
        if len(t) > 1 and t.lower() not in seen and len(tags) < 5:
            seen.add(t.lower())
            tags.append(t)
    cap += "\n\n" + " ".join(tags)
    if content.get("photo_credit"):
        cap += f"\n\n📷 {content['photo_credit']}"
    return cap[:2200]
