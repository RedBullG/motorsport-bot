"""Baza de date SQLite: articole văzute, postări, statistici Instagram."""
import json
import sqlite3
import time
from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS seen (
    link TEXT PRIMARY KEY,
    title TEXT,
    source TEXT,
    first_seen INTEGER
);
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created INTEGER,
    series TEXT,
    headline TEXT,
    topic_key TEXT,
    links TEXT,
    bg_type TEXT,
    n_slides INTEGER,
    status TEXT,            -- generated / sent / posted / rejected / published / failed
    bg_id TEXT,
    ig_media_id TEXT,
    permalink TEXT,
    error TEXT
);
CREATE TABLE IF NOT EXISTS insights (
    post_id INTEGER,
    fetched INTEGER,
    reach INTEGER, likes INTEGER, comments INTEGER,
    saved INTEGER, shares INTEGER, views INTEGER,
    PRIMARY KEY (post_id, fetched)
);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS checked (link TEXT PRIMARY KEY, ts INTEGER);
"""


def connect():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(posts)")}
    if "bg_id" not in cols:
        conn.execute("ALTER TABLE posts ADD COLUMN bg_id TEXT")
    if "format" not in cols:
        conn.execute("ALTER TABLE posts ADD COLUMN format TEXT")
    if "kind" not in cols:
        conn.execute("ALTER TABLE posts ADD COLUMN kind TEXT DEFAULT 'regular'")
    if "summary" not in cols:
        conn.execute("ALTER TABLE posts ADD COLUMN summary TEXT")
    if "variant" not in cols:
        conn.execute("ALTER TABLE posts ADD COLUMN variant TEXT")
    return conn


def import_legacy(conn, legacy_db_path):
    """Importă linkurile din vechiul motorsport_history.db ca să nu fie repostate."""
    try:
        old = sqlite3.connect(legacy_db_path)
        rows = old.execute("SELECT link FROM postari").fetchall()
        old.close()
    except Exception as e:
        print(f"[legacy] nu am putut citi {legacy_db_path}: {e}")
        return 0
    now = int(time.time())
    conn.executemany("INSERT OR IGNORE INTO seen(link,title,source,first_seen) VALUES (?,?,?,?)",
                     [(r[0], "", "legacy", now) for r in rows])
    conn.commit()
    return len(rows)


def mark_seen(conn, articles):
    now = int(time.time())
    conn.executemany("INSERT OR IGNORE INTO seen(link,title,source,first_seen) VALUES (?,?,?,?)",
                     [(a.link, a.title, a.source, now) for a in articles])
    conn.commit()


def is_seen(conn, link):
    return conn.execute("SELECT 1 FROM seen WHERE link=?", (link,)).fetchone() is not None


def day_start(tz=None):
    """Începutul zilei de azi (ora României), ca timestamp."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo(tz or config.TIMEZONE))
    return int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


SENT = "('published','sent','posted','rejected')"


REGULAR = "COALESCE(kind,'regular')='regular'"


def posts_today(conn, kind="regular"):
    cond = REGULAR if kind == "regular" else "kind='breaking'"
    return conn.execute(f"SELECT COUNT(*) FROM posts WHERE created>=? AND status IN {SENT} AND {cond}",
                        (day_start(),)).fetchone()[0]


def format_counts_today(conn):
    rows = conn.execute(f"SELECT COALESCE(format,'carousel') f, COUNT(*) n FROM posts "
                        f"WHERE created>=? AND status IN {SENT} AND {REGULAR} GROUP BY f",
                        (day_start(),)).fetchall()
    return {r["f"]: r["n"] for r in rows}


def was_checked(conn, link, hours=24):
    r = conn.execute("SELECT ts FROM checked WHERE link=?", (link,)).fetchone()
    return bool(r) and r[0] > time.time() - hours * 3600


def mark_checked(conn, link):
    conn.execute("INSERT OR REPLACE INTO checked(link, ts) VALUES (?,?)", (link, int(time.time())))
    conn.execute("DELETE FROM checked WHERE ts < ?", (int(time.time()) - 3 * 86400,))
    conn.commit()


def last_post_time(conn, kind=None):
    cond = "" if kind is None else (f" AND {REGULAR}" if kind == "regular" else " AND kind='breaking'")
    r = conn.execute(f"SELECT MAX(created) FROM posts WHERE status IN {SENT}{cond}").fetchone()
    return r[0] or 0


def recent_headlines(conn, n=30, hours=72):
    """Titlurile postate recent: atât titlul nostru, cât și titlul original al știrii."""
    since = int(time.time()) - hours * 3600
    out = []
    for r in conn.execute("SELECT headline, topic_key FROM posts WHERE status != 'failed' AND created >= ? "
                          "ORDER BY id DESC LIMIT ?", (since, n)):
        out += [t for t in (r["headline"], r["topic_key"]) if t]
    return out


def headlines_since(conn, hours=24):
    """Titlurile (ale noastre + cele originale) postate în ultimele `hours` ore."""
    since = int(time.time()) - hours * 3600
    out = []
    for r in conn.execute("SELECT headline, topic_key FROM posts WHERE status != 'failed' AND created >= ?", (since,)):
        out += [t for t in (r["headline"], r["topic_key"]) if t]
    return out


def recent_topics(conn, n=15, hours=48):
    """Postările recente cu un rezumat scurt, ca AI-ul să recunoască același subiect scris altfel."""
    since = int(time.time()) - hours * 3600
    out = []
    for r in conn.execute("SELECT headline, topic_key, summary FROM posts WHERE status != 'failed' "
                          "AND created >= ? ORDER BY id DESC LIMIT ?", (since, n)):
        line = r["headline"] or ""
        if r["topic_key"] and r["topic_key"] != line:
            line += f" (source title: {r['topic_key']})"
        if r["summary"]:
            line += f" — {r['summary'][:220]}"
        out.append(line)
    return out


def add_post(conn, **kw):
    kw.setdefault("created", int(time.time()))
    if isinstance(kw.get("links"), (list, tuple)):
        kw["links"] = json.dumps(kw["links"])
    cols = ",".join(kw)
    cur = conn.execute(f"INSERT INTO posts({cols}) VALUES ({','.join('?'*len(kw))})", list(kw.values()))
    conn.commit()
    return cur.lastrowid


def update_post(conn, post_id, **kw):
    sets = ",".join(f"{k}=?" for k in kw)
    conn.execute(f"UPDATE posts SET {sets} WHERE id=?", [*kw.values(), post_id])
    conn.commit()


def performance_summary(conn):
    """Rezumat pe campionat și pe tip de fundal: media reach / interacțiuni (30 zile).
    Se trimite AI-ului ca să prefere ce funcționează."""
    out = {}
    for col in ("series", "bg_type"):
        rows = conn.execute(f"""
            SELECT p.{col} AS key, COUNT(*) AS n, AVG(i.reach) AS reach,
                   AVG(i.likes + i.comments + i.saved + i.shares) AS inter
            FROM posts p
            JOIN insights i ON i.post_id = p.id
             AND i.fetched = (SELECT MAX(fetched) FROM insights WHERE post_id = p.id)
            WHERE p.status = 'published' AND p.created > strftime('%s','now') - 30*86400
            GROUP BY p.{col} HAVING n >= 2 ORDER BY inter DESC""").fetchall()
        out[col] = [dict(r) for r in rows]
    return out


def feedback_summary(conn):
    """Ce ai postat vs. ce ai respins (din butoanele Telegram), ultimele 60 de zile."""
    rows = conn.execute("""
        SELECT series, status, COUNT(*) AS n FROM posts
        WHERE status IN ('posted','rejected') AND created > strftime('%s','now') - 60*86400
        GROUP BY series, status""").fetchall()
    out = {}
    for r in rows:
        out.setdefault(r["series"], {"posted": 0, "rejected": 0})[r["status"]] = r["n"]
    rejected = [r["headline"] for r in conn.execute(
        "SELECT headline FROM posts WHERE status='rejected' ORDER BY id DESC LIMIT 10")]
    return {"by_series": out, "recently_rejected_headlines": rejected}


def recent_bg_list(conn, n=3):
    return [r[0] for r in conn.execute(
        "SELECT bg_id FROM posts WHERE bg_id IS NOT NULL AND bg_id != '' ORDER BY id DESC LIMIT ?", (n,))]


def recent_bg_ids(conn, n=60):
    return {r[0] for r in conn.execute(
        "SELECT bg_id FROM posts WHERE bg_id IS NOT NULL AND bg_id != '' ORDER BY id DESC LIMIT ?", (n,))}


def kv_get(conn, k, default=None):
    r = conn.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return r[0] if r else default


def kv_set(conn, k, v):
    conn.execute("INSERT OR REPLACE INTO kv(k,v) VALUES (?,?)", (k, str(v)))
    conn.commit()
