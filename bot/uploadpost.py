"""Publicare pe Instagram prin Upload-Post (upload-post.com).

Nu e nevoie de cont Facebook, de pagină Facebook sau de aplicație Meta:
contul de Instagram (Creator/Business) se conectează o singură dată în
panoul Upload-Post, prin login cu Instagram. Imaginile se trimit direct
ca fișiere, deci nu trebuie găzduite public.
"""
import json
import time
import uuid

import requests

from . import config

BASE = "https://api.upload-post.com/api"


class UPError(RuntimeError):
    pass


def _headers(extra=None):
    if not config.UPLOADPOST_API_KEY:
        raise UPError("Lipsește UPLOADPOST_API_KEY")
    h = {"Authorization": f"Apikey {config.UPLOADPOST_API_KEY}"}
    h.update(extra or {})
    return h


def _json(r):
    try:
        data = r.json()
    except ValueError:
        raise UPError(f"HTTP {r.status_code}: {r.text[:300]}")
    if r.status_code >= 400 or data.get("success") is False:
        raise UPError(f"HTTP {r.status_code}: {json.dumps(data)[:500]}")
    return data


def _find_instagram(obj):
    """Caută rezultatul pentru Instagram oriunde în răspuns (formatul poate varia)."""
    if isinstance(obj, dict):
        if "instagram" in obj and isinstance(obj["instagram"], dict):
            return obj["instagram"]
        if str(obj.get("platform", "")).lower() == "instagram":
            return obj
        for v in obj.values():
            hit = _find_instagram(v)
            if hit is not None:
                return hit
    elif isinstance(obj, list):
        for v in obj:
            hit = _find_instagram(v)
            if hit is not None:
                return hit
    return None


def _result(ig):
    if ig.get("error") or ig.get("success") is False:
        raise UPError(f"Instagram a refuzat postarea: {ig.get('error') or ig}")
    url = ig.get("url") or ig.get("post_url") or ig.get("permalink") or ""
    pid = ig.get("post_id") or (ig.get("post_ids") or [None])[0] or ""
    return str(pid), url


def publish(files, caption, title, alt_text="", ai_generated=False):
    """Publică un carusel. Întoarce (request_id, post_id, url)."""
    request_id = f"mb-{uuid.uuid4().hex[:16]}"
    data = [
        ("user", config.UPLOADPOST_USER),
        ("platform[]", "instagram"),
        ("title", title[:200]),
        ("instagram_description", caption),
        ("request_id", request_id),
        ("async_upload", "true"),
        ("is_ai_generated", "true" if ai_generated else "false"),
    ]
    if alt_text:
        data.append(("instagram_alt_text", alt_text[:1000]))
    handles = [open(f, "rb") for f in files]
    try:
        payload = [("photos[]", (f.name.split("/")[-1].split("\\")[-1], h, "image/jpeg"))
                   for f, h in zip(files, handles)]
        r = requests.post(f"{BASE}/upload_photos", headers=_headers({"Idempotency-Key": request_id}),
                          data=data, files=payload, timeout=180)
    finally:
        for h in handles:
            h.close()
    resp = _json(r)
    request_id = resp.get("request_id", request_id)

    ig = _find_instagram(resp.get("results", {}))
    if ig and (ig.get("url") or ig.get("post_id") or ig.get("error")):
        pid, url = _result(ig)
        return request_id, pid, url

    # Asincron: așteaptă rezultatul (max ~6 minute)
    for _ in range(36):
        time.sleep(10)
        st = _json(requests.get(f"{BASE}/uploadposts/status", headers=_headers(),
                                params={"request_id": request_id}, timeout=30))
        ig = _find_instagram(st)
        if ig and (ig.get("url") or ig.get("post_id") or ig.get("error") or ig.get("success") is False):
            pid, url = _result(ig)
            return request_id, pid, url
        status = str(st.get("status", "")).lower()
        if status in ("failed", "error"):
            raise UPError(f"Upload eșuat: {json.dumps(st)[:500]}")
        if status in ("completed", "done", "finished", "success") and ig:
            return request_id, *_result(ig)
    raise UPError(f"Nu am primit confirmarea publicării pentru {request_id} (verifică în panoul Upload-Post)")


METRIC_ALIASES = {
    "reach": ("reach",),
    "likes": ("likes", "like_count"),
    "comments": ("comments", "comments_count", "comment_count"),
    "saved": ("saved", "saves"),
    "shares": ("shares", "share_count"),
    "views": ("views", "plays", "impressions", "video_views"),
}


def analytics(request_id):
    """Statistici pentru o postare. Caută metricile oriunde în răspuns."""
    r = requests.get(f"{BASE}/uploadposts/post-analytics/{request_id}", headers=_headers(), timeout=30)
    data = _json(r)
    block = _find_instagram(data) or data
    found = {}

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                for name, aliases in METRIC_ALIASES.items():
                    if k.lower() in aliases and isinstance(v, (int, float)) and name not in found:
                        found[name] = int(v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(block)
    return found


def check():
    """Verificare simplă a cheii: încearcă să listeze profilurile."""
    r = requests.get(f"{BASE}/uploadposts/users", headers=_headers(), timeout=30)
    return r.status_code, r.text[:300]
