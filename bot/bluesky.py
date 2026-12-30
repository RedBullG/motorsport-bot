"""Postare pe Bluesky (AT Protocol), doar după aprobarea din Telegram ("✅ Am postat").

Cont: config.BLUESKY_HANDLE, cu o parolă de aplicație (secretul BLUESKY_APP_PASSWORD), nu parola principală."""
import re
import time

import requests

from . import config

PDS = "https://bsky.social/xrpc"
MAX_CHARS = 300


def enabled():
    return bool(config.BLUESKY_HANDLE and config.BLUESKY_APP_PASSWORD)


def _session():
    r = requests.post(f"{PDS}/com.atproto.server.createSession", timeout=30,
                      json={"identifier": config.BLUESKY_HANDLE, "password": config.BLUESKY_APP_PASSWORD})
    if r.status_code != 200:
        raise RuntimeError(f"Bluesky login: {r.status_code} {r.text[:200]}")
    j = r.json()
    return j["accessJwt"], j["did"]


def _facets(text):
    """Hashtag-urile și linkurile devin apăsabile (pozițiile se dau în octeți UTF-8)."""
    out = []
    b = text.encode("utf-8")

    def span(m):
        start = len(text[:m.start()].encode("utf-8"))
        return {"byteStart": start, "byteEnd": start + len(m.group(0).encode("utf-8"))}
    for m in re.finditer(r"(?<!\w)#([A-Za-z][A-Za-z0-9_]{0,63})", text):
        out.append({"index": span(m), "features": [{"$type": "app.bsky.richtext.facet#tag", "tag": m.group(1)}]})
    for m in re.finditer(r"https?://[^\s]+", text):
        out.append({"index": span(m), "features": [{"$type": "app.bsky.richtext.facet#link", "uri": m.group(0)}]})
    assert all(f["index"]["byteEnd"] <= len(b) for f in out)
    return out


def compose(headline, dek, hashtags, series_tag="#F1"):
    """Text scurt (≤300 caractere): titlu, o propoziție, 3 hashtag-uri."""
    tags = []
    for h in [series_tag] + list(hashtags or []) + ["#Motorsport"]:
        h = "#" + re.sub(r"[^A-Za-z0-9_]", "", str(h).lstrip("#"))
        if len(h) > 1 and h.lower() not in [t.lower() for t in tags]:
            tags.append(h)
    tag_line = " ".join(tags[:3])
    head = (headline or "").strip()
    body = (dek or "").strip()
    room = MAX_CHARS - len(head) - len(tag_line) - 4
    if body and room > 30:
        if len(body) > room:
            body = body[:room - 1].rsplit(" ", 1)[0] + "…"
        text = f"{head}\n\n{body}\n\n{tag_line}"
    else:
        text = f"{head}\n\n{tag_line}"
    return text[:MAX_CHARS]


def post_video(video_bytes, text, alt="", aspect=(1080, 1920)):
    """Încarcă videoclipul și publică postarea. Întoarce linkul postării."""
    jwt, did = _session()
    h = {"Authorization": f"Bearer {jwt}"}
    r = requests.post(f"{PDS}/com.atproto.repo.uploadBlob", data=video_bytes, timeout=300,
                      headers={**h, "Content-Type": "video/mp4"})
    if r.status_code != 200:
        raise RuntimeError(f"Bluesky upload: {r.status_code} {r.text[:200]}")
    blob = r.json()["blob"]
    record = {
        "$type": "app.bsky.feed.post",
        "text": text,
        "facets": _facets(text),
        "langs": ["en"],
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
        "embed": {"$type": "app.bsky.embed.video", "video": blob, "alt": alt[:1000],
                  "aspectRatio": {"width": aspect[0], "height": aspect[1]}},
    }
    r = requests.post(f"{PDS}/com.atproto.repo.createRecord", timeout=60, headers=h,
                      json={"repo": did, "collection": "app.bsky.feed.post", "record": record})
    if r.status_code != 200:
        raise RuntimeError(f"Bluesky post: {r.status_code} {r.text[:200]}")
    rkey = r.json()["uri"].rsplit("/", 1)[-1]
    return f"https://bsky.app/profile/{config.BLUESKY_HANDLE}/post/{rkey}"


def delete_post(url):
    """Șterge o postare (folosit doar pentru testul de configurare)."""
    jwt, did = _session()
    rkey = url.rstrip("/").rsplit("/", 1)[-1]
    r = requests.post(f"{PDS}/com.atproto.repo.deleteRecord", timeout=30, headers={"Authorization": f"Bearer {jwt}"},
                      json={"repo": did, "collection": "app.bsky.feed.post", "rkey": rkey})
    return r.status_code == 200


def set_banner(path):
    """Pune imaginea de copertă (banner 3:1) pe profil, păstrând restul câmpurilor."""
    jwt, did = _session()
    h = {"Authorization": f"Bearer {jwt}"}
    r = requests.get(f"{PDS}/com.atproto.repo.getRecord", timeout=30, headers=h,
                     params={"repo": did, "collection": "app.bsky.actor.profile", "rkey": "self"})
    rec = r.json().get("value", {"$type": "app.bsky.actor.profile"}) if r.ok else {"$type": "app.bsky.actor.profile"}
    cid = r.json().get("cid") if r.ok else None
    with open(path, "rb") as fh:
        up = requests.post(f"{PDS}/com.atproto.repo.uploadBlob", data=fh.read(), timeout=60,
                           headers={**h, "Content-Type": "image/jpeg"})
    up.raise_for_status()
    rec["banner"] = up.json()["blob"]
    body = {"repo": did, "collection": "app.bsky.actor.profile", "rkey": "self", "record": rec}
    if cid:
        body["swapRecord"] = cid
    r = requests.post(f"{PDS}/com.atproto.repo.putRecord", timeout=30, headers=h, json=body)
    r.raise_for_status()
    return rec.get("displayName")


def add_bio_line(line):
    """Adaugă un rând la descrierea profilului (dacă nu există deja)."""
    jwt, did = _session()
    h = {"Authorization": f"Bearer {jwt}"}
    r = requests.get(f"{PDS}/com.atproto.repo.getRecord", timeout=30, headers=h,
                     params={"repo": did, "collection": "app.bsky.actor.profile", "rkey": "self"})
    r.raise_for_status()
    rec, cid = r.json()["value"], r.json()["cid"]
    desc = rec.get("description", "")
    if line in desc:
        return desc
    rec["description"] = (desc.rstrip() + "\n" + line).strip()
    r = requests.post(f"{PDS}/com.atproto.repo.putRecord", timeout=30, headers=h,
                      json={"repo": did, "collection": "app.bsky.actor.profile", "rkey": "self",
                            "record": rec, "swapRecord": cid})
    r.raise_for_status()
    return rec["description"]
