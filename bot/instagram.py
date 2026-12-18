"""Publicare pe Instagram prin API-ul oficial (Instagram API with Instagram Login)
+ găzduirea temporară a imaginilor pe branch-ul `media` din GitHub
(Instagram descarcă imaginile de la un URL public)."""
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import requests

from . import config


class IGError(RuntimeError):
    pass


def _url(path):
    return f"{config.IG_HOST}/{config.IG_API_VERSION}/{path.lstrip('/')}"


def _req(method, path, **params):
    params["access_token"] = config.IG_ACCESS_TOKEN
    r = requests.request(method, _url(path), params=params if method == "GET" else None,
                         data=params if method == "POST" else None, timeout=60)
    try:
        data = r.json()
    except ValueError:
        raise IGError(f"{r.status_code}: {r.text[:300]}")
    if r.status_code >= 400 or "error" in data:
        err = data.get("error", {})
        raise IGError(f"{err.get('code')} {err.get('error_subcode', '')}: {err.get('message', data)}")
    return data


# ------------------------------------------------------------------ găzduire
def host_images(files):
    """Urcă imaginile pe branch-ul `media` (un singur commit, istoric șters de fiecare dată,
    ca repo-ul să nu crească) și întoarce URL-urile publice."""
    if not (config.GITHUB_REPOSITORY and config.GITHUB_TOKEN):
        raise IGError("Găzduirea imaginilor merge doar în GitHub Actions (lipsește GITHUB_REPOSITORY/TOKEN)")
    tmp = Path(tempfile.mkdtemp())
    try:
        for f in files:
            shutil.copy(f, tmp / Path(f).name)
        def git(*args):
            subprocess.run(["git", *args], cwd=tmp, check=True, capture_output=True)
        git("init", "-q")
        git("config", "user.name", "motorsport-bot")
        git("config", "user.email", "bot@users.noreply.github.com")
        git("add", ".")
        git("commit", "-q", "-m", "media")
        remote = f"https://x-access-token:{config.GITHUB_TOKEN}@github.com/{config.GITHUB_REPOSITORY}.git"
        git("push", "-q", "--force", remote, f"HEAD:refs/heads/{config.MEDIA_BRANCH}")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp, capture_output=True,
                             text=True, check=True).stdout.strip()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    urls = [f"https://raw.githubusercontent.com/{config.GITHUB_REPOSITORY}/{sha}/{Path(f).name}" for f in files]
    # Așteaptă să fie disponibile public
    for u in urls:
        for _ in range(20):
            if requests.head(u, timeout=15).status_code == 200:
                break
            time.sleep(3)
        else:
            raise IGError(f"Imaginea nu e accesibilă public: {u}")
    return urls


# ------------------------------------------------------------------ publicare
def _wait_ready(container_id, tries=30):
    for _ in range(tries):
        st = _req("GET", container_id, fields="status_code,status").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise IGError(f"Container {container_id}: {st}")
        time.sleep(4)
    raise IGError(f"Container {container_id} nu e gata")


def publish_carousel(image_urls, caption, alt_text="", ai_generated=False):
    uid = config.IG_USER_ID
    children = []
    for i, u in enumerate(image_urls):
        params = {"image_url": u, "is_carousel_item": "true"}
        if i == 0 and alt_text:
            params["alt_text"] = alt_text[:1000]
        if ai_generated:
            params["is_ai_generated"] = "true"
        try:
            cid = _req("POST", f"{uid}/media", **params)["id"]
        except IGError as e:
            # Unele versiuni nu acceptă încă câmpurile opționale: reîncearcă fără ele
            if "alt_text" in str(e) or "is_ai_generated" in str(e):
                cid = _req("POST", f"{uid}/media", image_url=u, is_carousel_item="true")["id"]
            else:
                raise
        children.append(cid)
    for cid in children:
        _wait_ready(cid)
    parent = _req("POST", f"{uid}/media", media_type="CAROUSEL",
                  children=",".join(children), caption=caption)["id"]
    _wait_ready(parent)
    media_id = _req("POST", f"{uid}/media_publish", creation_id=parent)["id"]
    try:
        permalink = _req("GET", media_id, fields="permalink").get("permalink", "")
    except IGError:
        permalink = ""
    return media_id, permalink


def publishing_quota():
    try:
        d = _req("GET", f"{config.IG_USER_ID}/content_publishing_limit", fields="quota_usage,config")
        return d.get("data", [{}])[0]
    except IGError as e:
        return {"error": str(e)}


def whoami():
    return _req("GET", "me", fields="user_id,username,account_type,media_count")


def refresh_token():
    r = requests.get(f"{config.IG_HOST}/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": config.IG_ACCESS_TOKEN},
                     timeout=30)
    data = r.json()
    if "access_token" not in data:
        raise IGError(f"Refresh token eșuat: {data}")
    return data["access_token"], data.get("expires_in")


def media_insights(media_id):
    metrics = "reach,likes,comments,saved,shares,views"
    try:
        d = _req("GET", f"{media_id}/insights", metric=metrics)
    except IGError:
        d = _req("GET", f"{media_id}/insights", metric="reach,likes,comments,saved,shares")
    out = {}
    for m in d.get("data", []):
        vals = m.get("values") or [{}]
        out[m["name"]] = vals[0].get("value", m.get("total_value", {}).get("value", 0))
    return out
