"""Toată configurarea botului într-un singur loc.

Valorile secrete (chei API, token Instagram) vin din variabile de mediu
(GitHub Secrets în cloud, sau un fișier .env local). Restul se pot
modifica direct aici.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Încarcă un fișier .env local, dacă există (pentru rulare pe PC)
_env = ROOT / ".env"
if _env.exists():
    for line in _env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def env(name, default=None):
    v = os.environ.get(name)
    return v if v not in (None, "") else default


# --- Căi ---
DB_PATH = ROOT / "data" / "bot.db"
OUTPUT_DIR = ROOT / "output"            # postările generate (nu se urcă pe git)
FONTS_DIR = ROOT / "assets" / "fonts"
LOCAL_BG_DIR = ROOT / "fundal"
REPORTS_DIR = ROOT / "reports"

# --- Brand ---
HANDLE = env("BRAND_HANDLE", "@MOTORSPORT_NEWS_INTL")
BRAND_RED = (225, 6, 0)

# --- Surse RSS: nume -> (url, campionat implicit) ---
FEEDS = {
    "Motorsport.com F1":     ("https://www.motorsport.com/rss/f1/news/", "F1"),
    "Motorsport.com MotoGP": ("https://www.motorsport.com/rss/motogp/news/", "MOTOGP"),
    "Motorsport.com WEC":    ("https://www.motorsport.com/rss/wec/news/", "WEC"),
    "Motorsport.com WRC":    ("https://www.motorsport.com/rss/wrc/news/", "WRC"),
    "Motorsport.com FE":     ("https://www.motorsport.com/rss/formula-e/news/", "FORMULA E"),
    "Motorsport.com IndyCar": ("https://www.motorsport.com/rss/indycar/news/", "INDYCAR"),
    "Autosport F1":          ("https://www.autosport.com/rss/f1/news/", "F1"),
    "RaceFans":              ("https://www.racefans.net/feed/", "F1"),
    "The Race":              ("https://www.the-race.com/feed/", "F1"),
    "Formula1.com":          ("https://www.formula1.com/content/fom-website/en/latest/all.xml", "F1"),
    "Crash.net F1":          ("https://www.crash.net/rss/f1", "F1"),
    "Crash.net MotoGP":      ("https://www.crash.net/rss/motogp", "MOTOGP"),
    "Google News FIA":       ("https://news.google.com/rss/search?q=FIA+Formula+1+when:1d&hl=en-US&gl=US&ceid=US:en", "F1"),
    "Google News FIM":       ("https://news.google.com/rss/search?q=FIM+MotoGP+when:1d&hl=en-US&gl=US&ceid=US:en", "MOTOGP"),
    "Google News WRC":       ("https://news.google.com/rss/search?q=WRC+rally+when:1d&hl=en-US&gl=US&ceid=US:en", "WRC"),
}

# Doar articole mai noi de atât sunt luate în calcul
MAX_ARTICLE_AGE_HOURS = int(env("MAX_ARTICLE_AGE_HOURS", 12))
# Câte postări maxim într-o rulare / într-o zi
POSTS_PER_RUN = int(env("POSTS_PER_RUN", 1))
MAX_POSTS_PER_DAY = int(env("MAX_POSTS_PER_DAY", 5))

# --- AI pentru text ---
# Gemini are nivel gratuit (cheie din aistudio.google.com). Claude e opțional, plătit.
GEMINI_API_KEY = env("GEMINI_API_KEY")
GEMINI_MODELS = env("GEMINI_MODELS", "gemini-3.8-flash,gemini-flash-latest,gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(",")
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY")
TEXT_AI = env("TEXT_AI") or ("gemini" if GEMINI_API_KEY else "anthropic" if ANTHROPIC_API_KEY else "none")
MODEL_PICK = env("MODEL_PICK", "claude-haiku-5-5")     # alege știrea (ieftin)
MODEL_WRITE = env("MODEL_WRITE", "claude-sonnet-5-5")  # scrie conținutul

# --- Fundaluri ---
# Ponderi pentru tipul de fundal:
#   "commons"   – poză reală cu licență liberă din Wikimedia Commons (gratuit, autorul e creditat)
#   "local"     – o poză din folderul fundal/
#   "generated" – grafică de curse generată din cod (gratuit, mereu disponibilă)
#   "ai"        – imagine generată cu AI (OpenAI, PLĂTIT; folosit doar dacă există OPENAI_API_KEY)
# Dacă o sursă nu e disponibilă, se trece automat la următoarea.
OPENAI_API_KEY = env("OPENAI_API_KEY")
BG_WEIGHTS = {
    "ai": float(env("BG_WEIGHT_AI", 0.5 if OPENAI_API_KEY else 0)),
    "commons": float(env("BG_WEIGHT_COMMONS", 0.45)),
    "local": float(env("BG_WEIGHT_LOCAL", 0.2)),
    "generated": float(env("BG_WEIGHT_GENERATED", 0.35)),
}
IMAGE_MODEL = env("IMAGE_MODEL", "gpt-image-1-mini")
IMAGE_QUALITY = env("IMAGE_QUALITY", "medium")        # low / medium / high

# --- Livrare / publicare ---
# "telegram"   – GRATUIT: postarea gata făcută îți vine pe Telegram, tu o pui pe Instagram (merge cu cont personal)
# "uploadpost" – publicare automată prin upload-post.com (plătit, cere cont Creator/Business)
# "meta"       – publicare automată prin API-ul Meta (cere cont Facebook de dezvoltator + cont Creator/Business)
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID")
UPLOADPOST_API_KEY = env("UPLOADPOST_API_KEY")
UPLOADPOST_USER = env("UPLOADPOST_USER", "motorsport")
PUBLISHER = env("PUBLISHER") or ("uploadpost" if UPLOADPOST_API_KEY else
                                 "meta" if env("IG_ACCESS_TOKEN") else
                                 "telegram" if TELEGRAM_BOT_TOKEN else "none")

# --- Instagram direct prin Meta (Instagram API with Instagram Login) – variantă alternativă ---
IG_USER_ID = env("IG_USER_ID")
IG_ACCESS_TOKEN = env("IG_ACCESS_TOKEN")
IG_API_VERSION = env("IG_API_VERSION", "v25.0")
IG_HOST = "https://graph.instagram.com"

# --- Găzduirea imaginilor (Instagram le descarcă de la un URL public) ---
# În GitHub Actions folosim branch-ul "media" al aceluiași repo (public).
GITHUB_REPOSITORY = env("GITHUB_REPOSITORY")   # setat automat de GitHub Actions
GITHUB_TOKEN = env("GITHUB_TOKEN")             # setat automat de GitHub Actions
MEDIA_BRANCH = env("MEDIA_BRANCH", "media")

# --- Format ---
W, H = 1080, 1350   # 4:5, formatul care ocupă cel mai mult spațiu în feed

# Culori pe campionat (accent, secundar)
SERIES_STYLE = {
    "F1":        {"accent": (225, 6, 0),    "dark": (18, 6, 8),    "label": "FORMULA 1"},
    "MOTOGP":    {"accent": (255, 92, 0),   "dark": (20, 10, 4),   "label": "MOTOGP"},
    "WRC":       {"accent": (0, 156, 222),  "dark": (4, 14, 22),   "label": "WRC"},
    "WEC":       {"accent": (0, 200, 140),  "dark": (4, 18, 14),   "label": "WEC"},
    "FORMULA E": {"accent": (20, 120, 255), "dark": (4, 8, 24),    "label": "FORMULA E"},
    "INDYCAR":   {"accent": (255, 196, 0),  "dark": (20, 16, 4),   "label": "INDYCAR"},
    "OTHER":     {"accent": (225, 6, 0),    "dark": (14, 14, 18),  "label": "MOTORSPORT"},
}

# Culori pe echipă: suprascriu accentul campionatului când știrea e despre o echipă
TEAM_COLORS = {
    "ferrari": (232, 0, 32), "mclaren": (255, 128, 0), "mercedes": (0, 210, 190),
    "red bull": (54, 113, 198), "aston martin": (0, 140, 105), "alpine": (0, 147, 204),
    "williams": (24, 104, 219), "haas": (182, 186, 189), "sauber": (82, 226, 82),
    "audi": (190, 190, 190), "racing bulls": (102, 146, 255), "cadillac": (200, 170, 90),
    "ducati": (204, 0, 0), "aprilia": (65, 0, 130), "yamaha": (0, 60, 180),
    "ktm": (255, 102, 0), "honda": (204, 0, 0), "toyota": (235, 10, 30),
    "hyundai": (0, 44, 95), "porsche": (213, 0, 28), "peugeot": (40, 40, 40),
}
