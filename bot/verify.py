"""Verificarea postărilor înainte să plece (30 dec 2026, după greșelile din briefing și din textele TikTok/X).

Nivelul 1 – verificări mecanice, fără AI: text tăiat, română amestecată cu engleza, propoziții care doar
repetă titlul, câmpuri goale sau prea lungi.
Nivelul 2 – un al doilea AI primește DOAR sursa și textul nostru și caută fiecare afirmație în sursă.
Apoi: corectare automată (de cel mult 2 ori) -> varianta prudentă (fraze copiate din sursă) -> respinsă.
"""
import re
from difflib import SequenceMatcher

STOP_END = {"of", "the", "a", "an", "and", "or", "to", "in", "on", "at", "for", "with", "by", "from", "he", "she",
            "his", "her", "their", "its", "is", "was", "but", "as", "that", "this", "than", "into", "over", "after",
            "before", "who", "which", "will", "has", "have", "be", "been", "are", "were"}
RO_WORDS = re.compile(r"\b(și|în|că|pentru|este|sunt|care|după|până|dar|mai|foarte|acest|această|despre|"
                      r"sezonul|cursa|echipa|pilotul|campion|a fost|au fost)\b", re.I)
RO_CHARS = re.compile(r"[ăâîșşțţ]", re.I)

# câmpurile în engleză care ajung la public, cu lungimea maximă și dacă sunt propoziții întregi
FIELDS = {"headline": (90, False), "dek": (140, True), "hook": (120, False), "tiktok": (300, True),
          "yt_title": (100, False)}


class Rejected(Exception):
    """Știrea nu poate fi postată (nu e știre sau nu trece verificarea nici în varianta prudentă)."""


def _similar(a, b):
    a, b = re.sub(r"\W+", " ", a.lower()).strip(), re.sub(r"\W+", " ", b.lower()).strip()
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def _truncated(text, sentence):
    t = text.strip().rstrip("👇🏁🔥👀🗳️ ").strip()
    if not t:
        return False
    if t.endswith(("…", "...")):
        return True
    last = re.sub(r"[^\w']", "", t.split()[-1].lower())
    if last in STOP_END:
        return True
    if not t[-1].isalnum():                       # se termină în punctuație sau emoji: e întreagă
        return False
    return sentence


def _english_fields(c):
    out = []
    for k, (limit, sentence) in FIELDS.items():
        v = str(c.get(k) or "").strip()
        if v:
            out.append((k, v, limit, sentence))
    for i, p in enumerate(c.get("video_points") or []):
        out.append((f"video_points[{i}]", str(p), 160, True))
    for i, s in enumerate(c.get("slides") or []):
        out.append((f"slides[{i}].body", str(s.get("body", "")), 260, True))
    poll = c.get("poll") or {}
    for k in ("question", "a", "b", "why"):
        if poll.get(k):
            out.append((f"poll.{k}", str(poll[k]), 120, k in ("why",)))
    cap = re.sub(r"#\S+", "", str(c.get("caption") or "")).strip()
    if cap:
        out.append(("caption", cap, 2200, False))
    return out


def repair(c, issues):
    """Repară local ce se poate fără AI: un text tăiat se scurtează la ultima propoziție întreagă."""
    left = []
    for field, prob in issues:
        if prob != "cut off mid-sentence" or field not in ("tiktok", "dek"):
            left.append((field, prob))
            continue
        text = str(c.get(field) or "")
        m = list(re.finditer(r"[.!?](?=\s|$)", text))
        if m and m[-1].end() >= len(text) * 0.4:
            c[field] = text[:m[-1].end()].strip()
        else:
            c[field] = ""                               # mai bine lipsă decât tăiat
    return left


def mechanical(c):
    """Nivelul 1: probleme pe care le vede orice cititor, fără să știe subiectul."""
    issues = []
    title = str(c.get("headline") or "")
    for field, text, limit, sentence in _english_fields(c):
        if len(text) > limit:
            issues.append((field, f"too long ({len(text)} > {limit} characters)"))
        if field not in ("caption", "poll.a", "poll.b") and _truncated(text, sentence):
            issues.append((field, "cut off mid-sentence"))
        eng = text.split("🇷🇴")[0]                 # rândul 🇷🇴 e voit în română
        if RO_CHARS.search(eng) or RO_WORDS.search(eng):
            issues.append((field, "mixes Romanian into English text"))
        if field != "headline" and len(text) < 160 and _similar(text, title) > 0.82:
            issues.append((field, "only repeats the headline, says nothing new"))
    if not title:
        issues.append(("headline", "empty"))
    return issues


VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "is_news": {"type": "boolean", "description": "true if the source reports something concrete and NEW "
                    "(event, announcement, decision, result, signing, death, notable quote) that happened in the "
                    "last day or two. false for season reviews, best-of lists, opinion pieces, nostalgia, pop-culture "
                    "tie-ins, and for farewell/tribute/look-back features about something announced or decided "
                    "days or weeks earlier (if the post presents an old event as if it just happened, false)"},
        "claims": {"type": "array", "items": {"type": "object", "properties": {
            "field": {"type": "string"},
            "claim": {"type": "string", "description": "One factual claim from our post (name, number, team, "
                                                       "date, result, who said what)"},
            "supported": {"type": "boolean", "description": "true only if the SOURCE states it"},
            "note": {"type": "string", "description": "If not supported: what the source actually says, max 20 words"}},
            "required": ["field", "claim", "supported", "note"]}},
        "problems": {"type": "array", "items": {"type": "string"},
                     "description": "Other real problems a fan would notice: wrong person or team, misleading "
                                    "headline, an old event presented as today's news, a poll asking about "
                                    "something the source shows is already decided (e.g. 'Can X find a "
                                    "replacement?' when the replacement is already signed), a sentence that says "
                                    "nothing, mixed languages. Empty if none. Do not list style preferences."}},
    "required": ["is_news", "claims", "problems"]}

VERIFY_SYSTEM = ("You are a strict fact-checker for a motorsport news account. You get the SOURCE articles (they may "
                 "be in Romanian or another language: compare meaning, not wording) and our "
                 "POST. List every factual claim in the post and check it against the SOURCE only, never against "
                 "your own memory: a claim that is true in real life but not in the source is NOT supported. "
                 "Opinions in the poll ('Big news or overhyped?') are not claims. Be precise and do not invent "
                 "problems.")


def _post_for_check(c):
    lines = [f"{f}: {t}" for f, t, _, _ in _english_fields(c)]
    st = c.get("stat") or {}
    if st.get("value"):
        lines.append(f"stat: {st['value']} {st.get('label', '')}")
    for i, b in enumerate(c.get("point_big") or []):
        if isinstance(b, dict) and b.get("value"):
            lines.append(f"point_big[{i}]: {b.get('value')} {b.get('label', '')}")
    return "\n".join(lines)


def ai_check(c, source_text):
    from .writer import structured
    user = f"SOURCE:\n{source_text[:9000]}\n\n=====\nPOST:\n{_post_for_check(c)}"
    res = structured(VERIFY_SYSTEM, user, VERIFY_SCHEMA, "verify", heavy=False, max_tokens=3000,
                     lite_first=True)
    bad = [(x.get("field", "?"), f"not in source: “{x.get('claim', '')}”" + (f" (source: {x['note']})" if x.get("note") else ""))
           for x in res.get("claims", []) if x.get("supported") is False]
    bad += [("post", p) for p in res.get("problems", []) if str(p).strip()]
    return bool(res.get("is_news", True)), bad


def source_text(story, full):
    blocks = []
    for a in story.articles[:3]:
        body = full.get(a.link) or a.summary or ""
        blocks.append(f"SOURCE: {a.source}\nTITLE: {a.title}\n{body}")
    return "\n\n---\n\n".join(blocks)


def write_verified(story, full, log=print, extra=""):
    """Scrie postarea și o verifică. Întoarce (content, raport). Ridică Rejected dacă nu merge postată."""
    from . import config, writer
    src = source_text(story, full)
    use_ai = config.TEXT_AI != "none" and config.VERIFY_AI
    note = extra
    for attempt in range(3):                       # prima scriere + cel mult 2 corecturi
        c = writer.write_post(story, full, extra=note)
        issues = repair(c, mechanical(c))
        is_news = True
        if use_ai:
            try:
                is_news, ai_issues = ai_check(c, src)
                issues += ai_issues
            except Exception as e:
                log(f"  [verificare] AI indisponibil ({e}); rămân doar verificările mecanice")
        if not is_news:
            raise Rejected("nu e o știre (recapitulare, opinie, divertisment)")
        if not issues:
            rep = "✅ verificat" if attempt == 0 else f"🔧 corectat automat ({attempt}x)"
            log(f"  [verificare] {rep}")
            return c, rep
        log(f"  [verificare] încercarea {attempt + 1}: {len(issues)} probleme: " +
            "; ".join(f"{f}: {p}" for f, p in issues[:8]))
        note = (extra + "\n\n" if extra else "") + ("A fact-checker rejected your previous draft. Fix EXACTLY these "
                "problems, keep everything else, use ONLY facts from the sources, and finish every sentence:\n- " +
                "\n- ".join(f"{f}: {p}" for f, p in issues[:12]))
    # varianta prudentă: titlul sursei + fraze luate din articol
    c = writer.basic_post(story, full)
    issues = [i for i in mechanical(c) if "too long" not in i[1]]
    if issues:
        raise Rejected("nici varianta prudentă nu trece: " + "; ".join(f"{f}: {p}" for f, p in issues[:4]))
    log("  [verificare] 🛟 varianta prudentă (fraze din sursă)")
    return c, "🛟 variantă prudentă (textul AI n-a trecut verificarea)"
