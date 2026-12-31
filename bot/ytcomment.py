"""Primul comentariu pe YouTube, scris de pe canalul lui George prin YouTube Data API (OAuth, aplicația lui
privată „Motorsport News Bot”). Buffer nu poate pune comentarii pe YouTube; Instagram îl face Buffer."""
import re

import requests

from . import config


def enabled():
    return bool(config.YT_CLIENT_ID and config.YT_CLIENT_SECRET and config.YT_REFRESH_TOKEN)


def _token():
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": config.YT_CLIENT_ID, "client_secret": config.YT_CLIENT_SECRET,
        "refresh_token": config.YT_REFRESH_TOKEN, "grant_type": "refresh_token"})
    if r.status_code != 200:
        raise RuntimeError(f"Google token HTTP {r.status_code}: {r.text[:200]}")
    return r.json()["access_token"]


def video_id(url):
    m = re.search(r"(?:shorts/|v=|youtu\.be/)([\w-]{11})", url or "")
    return m.group(1) if m else None


def comment(vid, text):
    """Publică un comentariu de nivel superior sub videoclip. Întoarce id-ul comentariului."""
    r = requests.post("https://www.googleapis.com/youtube/v3/commentThreads?part=snippet", timeout=30,
                      headers={"Authorization": f"Bearer {_token()}"},
                      json={"snippet": {"videoId": vid, "topLevelComment": {"snippet": {"textOriginal": text[:9000]}}}})
    if r.status_code not in (200, 201):
        raise RuntimeError(f"YouTube comentariu HTTP {r.status_code}: {r.text[:300]}")
    return r.json().get("id")


def my_channel():
    r = requests.get("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", timeout=30,
                     headers={"Authorization": f"Bearer {_token()}"})
    r.raise_for_status()
    items = r.json().get("items", [])
    return items[0]["snippet"]["title"] if items else None
