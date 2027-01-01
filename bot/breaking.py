"""Radar de breaking news: găsește știrile importante imediat ce apar.

Un candidat e o știre:
  - foarte proaspătă (ultimele ~75 de minute) și
  - preluată brusc de mai multe surse diferite, sau cu un semnal clar în titlu
    (confirmed, signs, leaves, sacked, retires, penalty, crash, crowned...).
AI-ul confirmă apoi dacă merită postată imediat, ca să nu apară alarme false.
Candidații respinși sunt ținuți minte, ca să nu fie reverificați la fiecare 10 minute.
"""
import re
import time

from . import config, storage, writer

STRONG = re.compile(
    r"(?i)\b(breaking|confirm(?:s|ed)?|official(?:ly)?|announce[sd]?|sign(?:s|ed)?|join(?:s|ed)?|"
    r"leav(?:e|es|ing)|quit(?:s)?|sack(?:ed)?|fired|axed|replace[sd]?|retire(?:s|d|ment)?|"
    r"dies|died|death|passed away|injur(?:ed|y|ies)|hospital(?:ised|ized)?|crash(?:es|ed)?|"
    r"red flag|disqualif\w*|penalt(?:y|ies)|stripped|banned|suspen(?:ded|sion)|crowned|"
    r"champion(?:ship)? (?:won|clinched|sealed)|clinch(?:es|ed)?|cancel(?:led|ed)|postpone[d]?|"
    r"split|parts? ways|shock)\b")
OFFICIAL_SOURCES = ("Formula1.com",)

CONFIRM_SYSTEM = """You are the breaking-news desk of an international motorsport Instagram/YouTube account.
Decide if ONE of these fresh stories is genuine BREAKING news worth posting within minutes.
Breaking = major and time-sensitive, fans want it NOW: confirmed driver/rider/team-boss moves,
sackings, retirements, serious crashes or injuries, deaths, race or title results, disqualifications,
big penalties, major regulation or calendar changes, team/manufacturer entries or exits.
NOT breaking: features, opinion, interviews without news, previews, TV guides, rumours without
a solid source, minor updates, stories already covered (see recent headlines).
NOT breaking either: tributes, farewells, season reviews and any article looking back at something that
was ANNOUNCED OR HAPPENED DAYS OR WEEKS AGO (e.g. a 'Farewell to Marc Marquez' feature published after
his retirement was already announced). Ask yourself: did this happen in the last few hours?
Be strict: when in doubt, answer -1."""

CONFIRM_SCHEMA = {
    "type": "object",
    "properties": {"choice": {"type": "integer", "description": "Index of the breaking story, or -1"},
                   "reason": {"type": "string"}},
    "required": ["choice", "reason"],
}


def _fresh_minutes(story):
    return (time.time() - story.newest) / 60


def candidates(conn, stories):
    recent = storage.recent_headlines(conn)
    out = []
    for s in stories:
        if _fresh_minutes(s) > config.BREAKING_MAX_AGE_MIN:
            continue
        if storage.was_checked(conn, s.main.link):
            continue
        title = s.main.title
        if writer.JUNK.search(title) or any(writer._similar(title, h) for h in recent):
            continue
        strong = bool(STRONG.search(title))
        official = any(a.source in OFFICIAL_SOURCES for a in s.articles)
        n = s.n_sources
        if n >= 3 or (strong and n >= 2) or (strong and official):
            out.append(s)
    return sorted(out, key=lambda s: (-s.n_sources, s.newest * -1))[:6]


def detect(conn, stories):
    """Întoarce (story, motiv) pentru o știre breaking, sau (None, motiv)."""
    cands = candidates(conn, stories)
    if not cands:
        return None, "niciun candidat"
    for s in cands:
        storage.mark_checked(conn, s.main.link)
    if config.TEXT_AI == "none":
        best = cands[0]
        if best.n_sources >= 3 and STRONG.search(best.main.title):
            return best, "fără AI: 3+ surse și semnal clar în titlu"
        return None, "fără AI: semnal insuficient"
    lines = [f"[{i}] ({s.n_sources} sources, {int(_fresh_minutes(s))} min old) {s.main.title}\n"
             f"    {s.main.summary[:220]}" for i, s in enumerate(cands)]
    user = ("FRESH STORIES:\n" + "\n".join(lines) + "\n\nRECENTLY POSTED HEADLINES:\n" +
            "\n".join(f"- {h}" for h in storage.recent_topics(conn)))
    try:
        out = writer.structured(CONFIRM_SYSTEM, user, CONFIRM_SCHEMA, "confirm_breaking", heavy=False,
                                max_tokens=800)
    except Exception as e:
        return None, f"AI indisponibil: {e}"
    i = int(out.get("choice", -1))
    if 0 <= i < len(cands):
        return cands[i], out.get("reason", "")
    return None, f"AI: nu e breaking ({out.get('reason', '')[:120]})"
