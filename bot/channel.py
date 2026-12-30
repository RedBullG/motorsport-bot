"""Canalul public de Telegram: botul publică singur fiecare postare trimisă (știri, breaking, speciale).

Se activează doar când TELEGRAM_CHANNEL_ID e setat (ex. „@numele_canalului”). Testele nu îl au, deci nu
ajung niciodată în canal. O eroare aici nu oprește niciodată postarea normală.
"""
import json
import re

from . import config


def enabled():
    return bool(config.TELEGRAM_CHANNEL_ID) and config.TELEGRAM_CHANNEL_ID != "-"


def _clean(caption, link=""):
    """Descrierea pentru canal: fără partea în română dublată, cu hashtag-uri puține și linkuri spre conturi."""
    text = caption.split("🇷🇴")[0].strip() if "🇷🇴" in caption else caption.strip()
    lines = [l for l in text.splitlines() if not re.fullmatch(r"(\s*#\w+)+\s*", l)]
    text = "\n".join(lines).strip()
    tags = " ".join(re.findall(r"#\w+", caption)[:3])
    foot = f"\n\n{tags}" if tags else ""
    foot += f"\n\n📸 Instagram: {config.INSTAGRAM_URL}"
    if config.YOUTUBE_URL:
        foot += f"\n▶️ YouTube: {config.YOUTUBE_URL}"
    foot += f"\n🎵 TikTok: {config.TIKTOK_URL}"
    foot += f"\n🦋 Bluesky: {config.BLUESKY_URL}"
    foot += f"\n𝕏 X: {config.X_URL}"
    if link.startswith("http"):
        foot += f"\n🔗 Source: {link}"
    return text, foot


def _send(media_fn, caption, link):
    from .telegram import _api
    text, foot = _clean(caption, link)
    full = text + foot
    if len(full) <= 1024:
        media_fn(full)
    else:                               # descrierea e prea lungă pentru o poză/un video: o punem separat
        media_fn(None)
        _api("sendMessage", data={"chat_id": config.TELEGRAM_CHANNEL_ID, "text": full[:4096],
                                  "disable_web_page_preview": True})


def publish_album(files, caption, link=""):
    if not enabled():
        return
    from .telegram import _api
    try:
        def go(cap):
            media, handles = [], {}
            try:
                for i, f in enumerate(files[:10]):
                    handles[f"img{i}"] = open(f, "rb")
                    item = {"type": "photo", "media": f"attach://img{i}"}
                    if i == 0 and cap:
                        item["caption"] = cap
                    media.append(item)
                _api("sendMediaGroup", data={"chat_id": config.TELEGRAM_CHANNEL_ID, "media": json.dumps(media)},
                     files={k: (f"{k}.jpg", h, "image/jpeg") for k, h in handles.items()})
            finally:
                for h in handles.values():
                    h.close()
        _send(go, caption, link)
        print("  [Canal] carusel publicat.")
    except Exception as e:
        print(f"  [Canal] nu s-a putut publica: {e}")


def publish_video(path, caption, info=None, link=""):
    if not enabled():
        return
    from .telegram import _api
    info = info or {}
    try:
        def go(cap):
            data = {"chat_id": config.TELEGRAM_CHANNEL_ID, "supports_streaming": "true", "width": 1080,
                    "height": 1920, "duration": int(info.get("duration", 0))}
            if cap:
                data["caption"] = cap
            with open(path, "rb") as fh:
                _api("sendVideo", data=data, files={"video": ("short.mp4", fh, "video/mp4")})
        _send(go, caption, link)
        print("  [Canal] video publicat.")
    except Exception as e:
        print(f"  [Canal] nu s-a putut publica: {e}")
