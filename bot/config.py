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
INSTAGRAM_USER = env("INSTAGRAM_USER", "motorsport_news_intl")
INSTAGRAM_URL = f"https://www.instagram.com/{INSTAGRAM_USER}/"
BRAND_RED = (225, 6, 0)

# --- Surse RSS: nume -> (url, campionat implicit) ---
# Campionatul e doar o sugestie: AI-ul îl corectează după conținutul știrii.
MS = "https://www.motorsport.com/rss/{}/news/"
AS = "https://www.autosport.com/rss/{}/news/"
GN = "https://news.google.com/rss/search?q={}+when:1d&hl=en-US&gl=US&ceid=US:en"
YT = "https://www.youtube.com/feeds/videos.xml?channel_id={}"   # canale YouTube oficiale
GNRO = "https://news.google.com/rss/search?q={}+when:2d&hl=ro&gl=RO&ceid=RO:ro"   # presa românească
FEEDS = {
    # Formula 1
    "Motorsport.com F1":      (MS.format("f1"), "F1"),
    "Autosport F1":           (AS.format("f1"), "F1"),
    "Formula1.com":           ("https://www.formula1.com/content/fom-website/en/latest/all.xml", "F1"),
    "RaceFans":               ("https://www.racefans.net/feed/", "F1"),
    "The Race":               ("https://www.the-race.com/feed/", "F1"),
    "Crash.net F1":           ("https://www.crash.net/rss/f1", "F1"),
    # zvonuri din surse serioase (BBC = Andrew Benson, Sky Sports F1)
    "BBC Sport F1":           ("https://feeds.bbci.co.uk/sport/formula1/rss.xml", "F1"),
    "Sky Sports F1":          ("https://www.skysports.com/rss/12433", "F1"),
    "Google News F1 reports": (GN.format("F1+%22according+to%22+OR+reportedly+OR+contract+OR+talks"), "F1"),
    "PlanetF1":               ("https://www.planetf1.com/feed", "F1"),
    "GPFans":                 ("https://www.gpfans.com/en/rss.xml", "F1"),
    "F1i":                    ("https://f1i.com/feed", "F1"),
    "Motorsport Week":        ("https://www.motorsportweek.com/feed/", "F1"),
    "RACER":                  ("https://racer.com/feed/", "F1"),
    "FormulaPassion (IT)":    ("https://www.formulapassion.it/feed", "F1"),
    "Google News F1 teams":   (GN.format("Ferrari+OR+%22Red+Bull%22+OR+McLaren+OR+Mercedes+F1"), "F1"),
    "Google News FIA":        (GN.format("FIA+Formula+1"), "F1"),
    # Moto
    "Motorsport.com MotoGP":  (MS.format("motogp"), "MOTOGP"),
    "Autosport MotoGP":       (AS.format("motogp"), "MOTOGP"),
    "Crash.net MotoGP":       ("https://www.crash.net/rss/motogp", "MOTOGP"),
    "Google News FIM":        (GN.format("FIM+MotoGP"), "MOTOGP"),
    "GPOne":                  ("https://www.gpone.com/en/rss.xml", "MOTOGP"),
    "Google News MotoGP":     (GN.format("MotoGP+rider+OR+contract+OR+Ducati+OR+Aprilia"), "MOTOGP"),
    "Motorsport.com Moto2":   (MS.format("moto2"), "MOTO2"),
    "Motorsport.com WSBK":    (MS.format("wsbk"), "WSBK"),
    "Crash.net WSBK":         ("https://www.crash.net/rss/wsbk", "WSBK"),
    "Google News WSBK":       (GN.format("WorldSBK+superbike"), "WSBK"),
    # Raliu / raid
    "Motorsport.com WRC":     (MS.format("wrc"), "WRC"),
    "Autosport WRC":          (AS.format("wrc"), "WRC"),
    "Google News WRC":        (GN.format("WRC+rally"), "WRC"),
    "DirtFish":               ("https://dirtfish.com/feed/", "WRC"),
    "Motorsport.com Dakar":   (MS.format("dakar"), "DAKAR"),
    "Google News Dakar":      (GN.format("Dakar+Rally"), "DAKAR"),
    # Anduranță / GT
    "Motorsport.com WEC":     (MS.format("wec"), "WEC"),
    "Autosport WEC":          (AS.format("wec"), "WEC"),
    "Motorsport.com IMSA":    (MS.format("imsa"), "GT"),
    "Sportscar365":           ("https://sportscar365.com/feed/", "WEC"),
    "Google News GT":         (GN.format("GT+World+Challenge+OR+IMSA+OR+GT3"), "GT"),
    "Motorsport.com DTM":     (MS.format("dtm"), "DTM"),
    "Google News DTM":        (GN.format("DTM+racing"), "DTM"),
    # Monoposturi & America
    "Motorsport.com FE":      (MS.format("formula-e"), "FORMULA E"),
    "Motorsport.com IndyCar": (MS.format("indycar"), "INDYCAR"),
    "Autosport IndyCar":      (AS.format("indycar"), "INDYCAR"),
    "Motorsport.com F2":      (MS.format("fia-f2"), "F2"),
    "Motorsport.com NASCAR":  (MS.format("nascar-cup"), "NASCAR"),
    "Autosport NASCAR":       (AS.format("nascar"), "NASCAR"),
    "Google News NASCAR":     (GN.format("NASCAR+Cup+Series"), "NASCAR"),
    # Surse OFICIALE (1 ian 2027): comunicatele FIA, canalele YouTube oficiale, conturile Bluesky verificate prin
    # domeniu (motogp.com, indycar.com, nascar.com). Instagram/X nu se pot citi gratuit.
    "Official FIA":           ("https://www.fia.com/rss/press-release", "F1"),
    "Official FIA news":      ("https://www.fia.com/rss/news", "F1"),
    # ID-urile verificate pe 1 ian 2027 din linkul canonic al fiecărui canal (@handle -> /channel/UC…)
    "Official F1 YouTube": (YT.format("UCB_qr75-ydFVKSF9Dmo6izg"), "F1"),
    "Official Ferrari YouTube": (YT.format("UCd8iY-kEHtaB8qt8MH--zGw"), "F1"),
    "Official McLaren YouTube": (YT.format("UC8dxVgZl9u5HeCOXnosCtuQ"), "F1"),
    "Official Aston Martin F1 YouTube": (YT.format("UC8pLH6_Dz4QwKYE-dtcaxeg"), "F1"),
    "Official Alpine YouTube": (YT.format("UCzH4Iwlm8kI09wXbgHvFfIg"), "F1"),
    "Official Red Bull Racing YouTube": (YT.format("UCQIyqMWCdx1GBvbw_Yi6lEA"), "F1"),
    "Official Haas F1 YouTube": (YT.format("UCaGImPpcZdJ_8Iu20lCbHHw"), "F1"),
    "Official VCARB YouTube": (YT.format("UCU56G7ZKkB7xkua6EhMz5dg"), "F1"),
    "Official F1 Academy YouTube": (YT.format("UCNtiHO5dvgowvZScesaKUqA"), "JUNIOR"),
    "Official MotoGP YouTube": (YT.format("UC8pYaQzbBBXg9GIOHRvTmDQ"), "MOTOGP"),
    "Official Yamaha MotoGP YouTube": (YT.format("UCAfSlaiwnHOGvbXQLvVmnLw"), "MOTOGP"),
    "Official VR46 MotoGP YouTube": (YT.format("UCaBZ55lMMco8Y17Gl_jo03A"), "MOTOGP"),
    "Official WorldSBK YouTube": (YT.format("UCeQf8mZkzUswAL42uQs84iA"), "WSBK"),
    "Official WRC YouTube": (YT.format("UC5G6kTnHXDz0WIBC2VGBOqg"), "WRC"),
    "Official ERC YouTube": (YT.format("UCmvH9672W7cW6AsmGqjdwig"), "WRC"),
    "Official M-Sport YouTube": (YT.format("UC09rqifyTNif_2HAPLJCvrQ"), "WRC"),
    "Official WEC YouTube": (YT.format("UCwU7U7PiarcJKLjDJTnANjw"), "WEC"),
    "Official IndyCar YouTube": (YT.format("UCy1F61QvUUQXAXi2Voa_fUw"), "INDYCAR"),
    "Official NASCAR YouTube": (YT.format("UCuN9hYw2RpoAW8rZ3VK3isA"), "NASCAR"),
    "Official Formula E YouTube": (YT.format("UC-DuRqsBQOEk_5o1q4Ze-Fg"), "FORMULA E"),
    # Paginile de știri ale echipelor (citite direct; Ferrari, Ducati.com, Aprilia.com, Trackhouse.com blochează
    # roboții, iar echipele MotoGP le luăm de pe paginile lor de pe motogp.com)
    "Official Mercedes F1 site": ("html:https://www.mercedesamgf1.com/|/news/", "F1"),
    "Official Honda F1 site":  ("html:https://honda.racing/f1/|/f1/post/", "F1"),
    "Official Honda MotoGP site": ("html:https://honda.racing/motogp|/motogp/post/", "MOTOGP"),
    "Official Ducati Lenovo (motogp.com)": ("html:https://www.motogp.com/en/teams/motogp/ducati-lenovo-team/892fff2f-7402-4fbd-99fb-5fd567d8a80c?tab=news|/en/news/20", "MOTOGP"),
    "Official Aprilia Racing (motogp.com)": ("html:https://www.motogp.com/en/teams/motogp/aprilia-racing/11d18b37-baba-400a-80c2-f8ddf040f97e?tab=news|/en/news/20", "MOTOGP"),
    "Official Trackhouse (motogp.com)": ("html:https://www.motogp.com/en/teams/motogp/superfile-trackhouse-motogp-team/8532f5e4-c2f3-417b-8c76-09302a826dd4?tab=news|/en/news/20", "MOTOGP"),
    "Official Red Bull KTM (motogp.com)": ("html:https://www.motogp.com/en/teams/motogp/red-bull-ktm-factory-racing/0b6cc118-a286-4343-9020-fb53c6f77c1a?tab=news|/en/news/20", "MOTOGP"),
    "Official Yamaha Factory (motogp.com)": ("html:https://www.motogp.com/en/teams/motogp/yamaha-factory-racing-team/3863560b-e4e2-441a-86a9-f764204e9857?tab=news|/en/news/20", "MOTOGP"),
    "Official Gresini (motogp.com)": ("html:https://www.motogp.com/en/teams/motogp/bk8-gresini-racing-motogp/11729e67-d2cb-41ad-b3a8-4a0ac5768a5f?tab=news|/en/news/20", "MOTOGP"),
    "Official VR46 (motogp.com)": ("html:https://www.motogp.com/en/teams/motogp/pertamina-enduro-vr46-racing-team/4130a48f-fa91-48be-a50c-f8a2e3f863a0?tab=news|/en/news/20", "MOTOGP"),
    "Official MotoGP Bluesky": ("bsky:motogp.com", "MOTOGP"),
    "Official IndyCar Bluesky": ("bsky:indycar.com", "INDYCAR"),
    "Official NASCAR Bluesky": ("bsky:nascar.com", "NASCAR"),
    # Juniori (F3, FRECA, F4) – drumul spre F1
    "Motorsport.com F3":      (MS.format("fia-f3"), "F3"),
    "Google News F4/FRECA":   (GN.format("%22Formula+4%22+OR+%22F4%22+championship+OR+%22Formula+Regional%22"), "JUNIOR"),
    # Piloții români, acasă și în afară (31 dec 2026, cerut de George)
    "Google News RO piloți":  (GNRO.format("(%22pilotul+rom%C3%A2n%22+OR+%22pilot+rom%C3%A2n%22)+(Formula+OR+raliu+OR+automobilism+OR+karting+OR+motorsport+OR+circuit)"), "ROMANIA"),
    "Google News RO nume":    (GNRO.format("%22Cosma+Cristofor%22+OR+Vii%C8%99oreanu+OR+%22Florescu+Potolea%22+OR+%22Thomas+Gorun%22+OR+%22Norbert+Maior%22+OR+Sc%C3%AErlet"), "ROMANIA"),
    "Google News RO nume 2":  (GNRO.format("Tempestini+OR+%22Filip+Ugran%22+OR+Tudurachi+OR+%22Victor+Ionescu%22+pilot"), "ROMANIA"),
    "Google News RO moto":    (GNRO.format("Hosciuc+OR+%22Patrick+Pascot%C4%83%22+OR+%22Nicolas+Cociu%22"), "ROMANIA"),
    "Google News RO raliuri": (GNRO.format("raliu+OR+raliul+OR+%22viteza+in+coasta%22+automobilism"), "ROMANIA"),
    "Google News Romanian":   (GN.format("%22Romanian+driver%22+OR+%22Romanian+racing%22+OR+%22Romanian+rider%22"), "ROMANIA"),
}

# Doar articole mai noi de atât sunt luate în calcul
MAX_ARTICLE_AGE_HOURS = int(env("MAX_ARTICLE_AGE_HOURS", 12))
MAX_STORY_AGE_DAYS = int(env("MAX_STORY_AGE_DAYS", 3))   # data reală a articolului (verificată pe pagină)
# Câte postări maxim într-o rulare / într-o zi
POSTS_PER_RUN = int(env("POSTS_PER_RUN", 1))
# Pe zi: câte videoclipuri (YouTube Shorts + Instagram Reels) și câte carusele (doar Instagram)
DAILY_VIDEOS = int(env("DAILY_VIDEOS", 3))
DAILY_CAROUSELS = int(env("DAILY_CAROUSELS", 0))   # din 24.12.2026: doar Reels (postările statice nu sunt descoperite)
MAX_POSTS_PER_DAY = DAILY_VIDEOS + DAILY_CAROUSELS
# Botul e pornit în fiecare oră; postează doar dacă a trecut destul timp de la ultima postare
# și doar în intervalul orar de mai jos (ora României).
MIN_HOURS_BETWEEN_POSTS = float(env("MIN_HOURS_BETWEEN_POSTS", 2.5))
ACTIVE_HOURS = (int(env("ACTIVE_FROM", 8)), int(env("ACTIVE_TO", 22)))   # 08:00 – 22:00
TIMEZONE = env("BOT_TIMEZONE", "Europe/Bucharest")
# Ore fixe de postare (ora României), alese după studiile 2026 (Sprout, Metricool, Buffer) pentru un public
# din Germania + România. Botul pregătește postarea cu SLOT_LEAD_MIN minute înainte.
# Din 29.12.2026: ore comune pentru Instagram Reels + YouTube Shorts + TikTok (Buffer/Sprout 2026: prânz și seara
# 18–21 în timpul săptămânii; TikTok și Shorts merg bine și dimineața/după-amiaza în weekend). Toate sunt la :30,
# ca rularea de la :17 + randarea (~5–10 min) să aducă postarea pe Telegram chiar în jurul orei, gata de postat
# pe toate trei deodată.
POST_SLOTS_WEEKDAY = env("POST_SLOTS_WEEKDAY", "13:30,18:30,20:30").split(",")
# Ore sărite manual ("AAAA-LL-ZZ HH:MM"), de ex. după o seară cu prea multe postări
SKIP_SLOTS = set(x.strip() for x in env("SKIP_SLOTS", "2026-12-31 20:30").split(",") if x.strip())
POST_SLOTS_WEEKEND = env("POST_SLOTS_WEEKEND", "10:30,16:30,20:30").split(",")
SLOT_LEAD_MIN = int(env("SLOT_LEAD_MIN", 45))   # timp pentru verificare + rezerve
SLOT_LATE_MIN = int(env("SLOT_LATE_MIN", 90))      # dacă o rulare a fost ratată, mai încearcă până la 90 min după
BRIEFING_ENABLED = env("BRIEFING_ENABLED", "1") == "1"   # briefing-ul de dimineață (Reel cu știrile de peste noapte)
BRIEFING_FROM = int(env("BRIEFING_FROM", 8))
BRIEFING_STORIES = int(env("BRIEFING_STORIES", 4))
STORY_POLL = env("STORY_POLL", "0") == "1"         # Story separat cu sondaj: oprit (George distribuie postarea în Story)

# --- Breaking news (peste postările normale) ---
BREAKING_ENABLED = env("BREAKING_ENABLED", "1") == "1"
BREAKING_MAX_PER_DAY = int(env("BREAKING_MAX_PER_DAY", 2))
BREAKING_HOURS = (int(env("BREAKING_FROM", 7)), int(env("BREAKING_TO", 24)))   # 07:00 – 24:00
BREAKING_MAX_AGE_MIN = int(env("BREAKING_MAX_AGE_MIN", 75))     # cât de proaspătă trebuie să fie știrea
BREAKING_GAP_MIN = int(env("BREAKING_GAP_MIN", 45))            # pauză minimă după un breaking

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
# Piloți români -> cont de Instagram (doar conturi verificate de noi; None = botul îți spune să-l cauți).
# Folosit în fișa din Telegram: postările despre ei sunt bune de „Collab” (apar și la urmăritorii pilotului).
RO_DRIVERS = {
    "Victor Ionescu": "victor.ionescu14",
    "Cosma Cristofor": None, "Viișoreanu": None, "Florescu Potolea": None, "Thomas Gorun": None,
    "Norbert Maior": None, "Scîrlet": None, "Tempestini": None, "Filip Ugran": None, "Tudurachi": None,
    "Hosciuc": None, "Patrick Pascotă": None, "Nicolas Cociu": None,
}
TIKTOK_CUT = env("TIKTOK_CUT", "1") == "1"          # TikTok primește o tăietură proprie de 12-15 s
UNSPLASH_ACCESS_KEY = env("UNSPLASH_ACCESS_KEY")     # poze gratuite Unsplash (opțional; fără cheie se sare peste)
BG_WEIGHTS = {
    "ai": float(env("BG_WEIGHT_AI", 0.5 if OPENAI_API_KEY else 0)),
    "commons": float(env("BG_WEIGHT_COMMONS", 0.85)),   # întâi poze reale (Wikimedia)
    "local": float(env("BG_WEIGHT_LOCAL", 0)),           # din 30.12.2026: poze reale aproape mereu,
    "generated": float(env("BG_WEIGHT_GENERATED", 0)),   # fundalul generat rămâne doar rezervă
}
IMAGE_MODEL = env("IMAGE_MODEL", "gpt-image-1-mini")
IMAGE_QUALITY = env("IMAGE_QUALITY", "medium")        # low / medium / high

# --- Livrare / publicare ---
# "telegram"   – GRATUIT: postarea gata făcută îți vine pe Telegram, tu o pui pe Instagram (merge cu cont personal)
# "uploadpost" – publicare automată prin upload-post.com (plătit, cere cont Creator/Business)
# "meta"       – publicare automată prin API-ul Meta (cere cont Facebook de dezvoltator + cont Creator/Business)
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID")
TELEGRAM_CHANNEL_ID = env("TELEGRAM_CHANNEL_ID", "@motorsport_news_intl")      # canalul public (ex. „@nume”); gol = nu publicăm în canal
YOUTUBE_URL = env("YOUTUBE_URL", "https://www.youtube.com/@motorsport_news_intl")
TIKTOK_URL = env("TIKTOK_URL", "https://www.tiktok.com/@motorsport_news_intl")
TELEGRAM_URL = env("TELEGRAM_URL", "https://t.me/motorsport_news_intl")
BLUESKY_URL = env("BLUESKY_URL", "https://bsky.app/profile/motorsportnewsintl.bsky.social")
X_URL = env("X_URL", "https://x.com/MSportNewsIntl")
BLUESKY_HANDLE = env("BLUESKY_HANDLE", "motorsportnewsintl.bsky.social")
BLUESKY_APP_PASSWORD = env("BLUESKY_APP_PASSWORD", "")     # parolă de aplicație (secret în GitHub), nu parola contului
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

# --- Video (Shorts / Reels / TikTok) ---
VIDEO_STYLE = env("VIDEO_STYLE", "v2")                 # v2 = titlu + 3 idei complete (~25-30 s), final în buclă; v1 = format vechi
# Fusurile orare afișate la orele de start (țările cu cel mai mare public probabil)
VIEWER_ZONES = [("ROMANIA", "Europe/Bucharest"), ("UK", "Europe/London"), ("CENTRAL EUROPE", "Europe/Rome"),
                ("US EAST", "America/New_York"), ("BRAZIL", "America/Sao_Paulo"), ("AUSTRALIA (SYD)", "Australia/Sydney")]
LAUNCH_TRACKER = env("LAUNCH_TRACKER", "1") == "1"
LINEUP_TRACKER = env("LINEUP_TRACKER", "1") == "1"   # grila 2027 se publică când o echipă confirmă oficial un pilot nou   # pornit după aprobarea testului: actualizează trackerul din știri
BUFFER_API_KEY = env("BUFFER_API_KEY")                 # programare automată YouTube + Instagram + TikTok
BUFFER_DELAY_MIN = int(env("BUFFER_DELAY_MIN", 60))   # rezervă, dacă nu se dă ora explicit
BUFFER_MIN_VETO = int(env("BUFFER_MIN_VETO", 15))     # minim de minute între programare și publicare
# Pe planul gratuit Buffer nu mai publică automat Shorts (dec 2026): „notification” = notificare pe telefon,
# George publică din aplicația YouTube. Pe Essentials -> BUFFER_YT_MODE=automatic.
YT_CLIENT_ID = env("YT_CLIENT_ID")                     # comentariul automat pe YouTube (OAuth al lui George)
YT_CLIENT_SECRET = env("YT_CLIENT_SECRET")
YT_REFRESH_TOKEN = env("YT_REFRESH_TOKEN")
BUFFER_PUBLISH = env("BUFFER_PUBLISH", "0") == "1"   # pornit după testul cu ciorne
# Aprobare: botul creează CIORNE la ora fixă; pleacă doar ce aprobă George în Buffer („Schedule Post”).
BUFFER_APPROVAL = env("BUFFER_APPROVAL", "1") == "1"
BUFFER_YT_MODE = env("BUFFER_YT_MODE", "notification")
BUFFER_YT_TYPE = env("BUFFER_YT_TYPE", "short")        # PostType pentru YouTube Shorts
BUFFER_IG_STORY = env("BUFFER_IG_STORY", "1") == "1"   # fiecare postare pleacă și ca Story pe Instagram
BUFFER_FIRST_COMMENT = env("BUFFER_FIRST_COMMENT", "0") == "1"   # doar pe planul plătit Essentials
MAX_STORY_TRIES = int(env("MAX_STORY_TRIES", 6))     # câte știri de azi încearcă botul pentru un loc
MAX_TRY_MINUTES = int(env("MAX_TRY_MINUTES", 32))    # după atât, nu mai începe o știre nouă (postarea are ora ei)
RESERVE_ENABLED = env("RESERVE_ENABLED", "0") == "1"  # clipurile fixe din Circuit Stories: oprite (George vrea știri)
VERIFY_AI = env("VERIFY_AI", "1") == "1"   # al doilea AI verifică fiecare postare față de sursă
X_TEXT = env("X_TEXT", "0") == "1"   # George nu mai postează manual pe X (30 dec 2026)
LETTERBOX_AB = env("LETTERBOX_AB", "0") == "1"   # pornit după ce George aprobă mostra
FX_TEST = env("FX_TEST", "0") == "1"       # rotația de test (oprită: s-au ales A + C + traseul circuitului)
VIDEO_FX = [x for x in env("VIDEO_FX", "build,count,dateplace,trace,bigword").split(",") if x]   # trace apare doar dacă știrea e despre un circuit anume
VIDEO_VOICE = env("VIDEO_VOICE", "0") == "1"          # voce (dezactivată: varianta aleasă e doar muzică)
VOICE_NAME = env("VOICE_NAME", "en_US-ryan-high")      # voce Piper (engleză)
VOICE_SPEED = float(env("VOICE_SPEED", 0.92))          # <1 = mai rapid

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
    "F2":        {"accent": (0, 170, 255),  "dark": (4, 12, 22),   "label": "FORMULA 2"},
    "MOTO2":     {"accent": (255, 120, 40), "dark": (20, 10, 4),   "label": "MOTO2"},
    "WSBK":      {"accent": (200, 0, 60),   "dark": (20, 4, 10),   "label": "WORLDSBK"},
    "DAKAR":     {"accent": (230, 150, 40), "dark": (22, 14, 6),   "label": "DAKAR"},
    "GT":        {"accent": (160, 90, 255), "dark": (12, 6, 22),   "label": "GT RACING"},
    "DTM":       {"accent": (240, 200, 0),  "dark": (18, 16, 4),   "label": "DTM"},
    "NASCAR":    {"accent": (255, 210, 0),  "dark": (18, 16, 6),   "label": "NASCAR"},
    "F3":        {"accent": (230, 60, 140), "dark": (20, 6, 14),   "label": "FORMULA 3"},
    "JUNIOR":    {"accent": (255, 140, 0),  "dark": (20, 12, 4),   "label": "ROAD TO F1"},
    "ROMANIA":   {"accent": (252, 209, 22), "dark": (6, 10, 28),   "label": "ROMANIAN MOTORSPORT"},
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
