"""Format „Cum funcționează”: explicații tehnice fără termen de expirare, scrise DOAR din textul Wikipedia."""
import time

import requests

from . import config
from .sources import Article, Story

# (subiect, pagina Wikipedia, campionat)
TOPICS = [
    ("DRS", "Drag reduction system", "F1"),
    ("The halo", "Halo (safety device)", "F1"),
    ("Pit stops", "Pit stop", "F1"),
    ("The safety car", "Safety car", "F1"),
    ("Parc fermé", "Parc fermé", "F1"),
    ("Racing flags", "Racing flag", "F1"),
    ("Slick tyres", "Racing slick", "F1"),
    ("Ground effect", "Ground effect (cars)", "F1"),
    ("Pole position", "Pole position", "F1"),
    ("KERS / energy recovery", "Kinetic energy recovery system", "F1"),
    ("MotoGP bikes", "MotoGP", "MOTOGP"),
    ("Countersteering", "Countersteering", "MOTOGP"),
]

WIKI = "https://en.wikipedia.org/w/api.php"
UA = {"User-Agent": "motorsport-bot/1.0 (https://github.com/RedBullG/motorsport-bot)"}


def wiki_text(page, max_chars=6000):
    r = requests.get(WIKI, params={"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1,
                                   "format": "json", "titles": page}, headers=UA, timeout=30)
    r.raise_for_status()
    pages = r.json()["query"]["pages"]
    p = next(iter(pages.values()))
    if "missing" in p or not p.get("extract"):
        raise RuntimeError(f"Wikipedia: pagina „{page}” nu există")
    title = p["title"]
    return title, p["extract"][:max_chars], f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"


EXTRA = ("THIS IS NOT NEWS. Write an evergreen explainer titled like 'How {topic} works' (or 'What is {topic}?') "
         "for motorsport fans. Use ONLY facts that appear in the Wikipedia TEXT below – never add numbers, dates or "
         "claims that are not in it. The headline must be the question/explainer title. video_points = 3 steps that "
         "explain it simply (what it is → how it works → why it matters). point_big must be numbers or words taken "
         "from the TEXT. Set tag to 'EXPLAINED'. format_hint = video.")


def make_story(i=None):
    """Alege subiectul i (sau următorul din rotație) și întoarce (story, full_texts, extra)."""
    topic, page, series = TOPICS[(i or 0) % len(TOPICS)]
    title, text, url = wiki_text(page)
    art = Article(title=f"How it works: {topic}", summary=text[:1500], link=url, source="Wikipedia",
                  series=series, published=time.time())
    return Story([art]), {url: text}, EXTRA.format(topic=topic)
