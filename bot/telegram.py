"""Livrare gratuită pe Telegram: caruselul gata făcut + descrierea, ca să le postezi
pe Instagram de pe telefon (merge și cu cont personal de Instagram).

Fiecare postare are două butoane: „✅ Am postat” și „👎 Nu e bun”. La rularea
următoare botul citește ce ai apăsat și îl folosește ca să aleagă mai bine.
"""
import json

import requests

from . import config


class TGError(RuntimeError):
    pass


def _api(method, **kw):
    if not config.TELEGRAM_BOT_TOKEN:
        raise TGError("Lipsește TELEGRAM_BOT_TOKEN")
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/{method}"
    timeout = kw.pop("timeout", (15, 180))
    for attempt in range(3):          # conexiunea la Telegram mai pică uneori la încărcarea video
        try:
            r = requests.post(url, timeout=timeout, **kw)
            break
        except (requests.ConnectionError, requests.Timeout) as e:
            if attempt == 2:
                raise
            print(f"  [Telegram] {method}: {e.__class__.__name__}, reîncerc…")
            import time
            time.sleep(5 * (attempt + 1))
            for v in (kw.get("files") or {}).values():      # fișierele trebuie citite iar de la început
                fh = v[1] if isinstance(v, tuple) else v
                if hasattr(fh, "seek"):
                    fh.seek(0)
    data = r.json()
    if not data.get("ok"):
        raise TGError(f"{method}: {data.get('description', data)}")
    return data["result"]


def send_post(files, caption, post_id, headline, link):
    from .writer import cap_hashtags
    caption = cap_hashtags(caption)
    chat = config.TELEGRAM_CHAT_ID
    if not chat:
        raise TGError("Lipsește TELEGRAM_CHAT_ID (vezi README, pasul Telegram)")
    _api("sendMessage", data={"chat_id": chat, "text": "📸 CARUSEL – doar pentru Instagram\n"
                              "Mai jos: pozele, apoi descrierea (gata de copiat)."})
    # 1) Albumul (max 10 imagini)
    media, handles = [], {}
    try:
        for i, f in enumerate(files[:10]):
            key = f"img{i}"
            handles[key] = open(f, "rb")
            media.append({"type": "photo", "media": f"attach://{key}"})
        _api("sendMediaGroup", data={"chat_id": chat, "media": json.dumps(media)},
             files={k: (f"{k}.jpg", h, "image/jpeg") for k, h in handles.items()})
    finally:
        for h in handles.values():
            h.close()
    # 2) Descrierea, separat, ca s-o poți copia ușor (ține apăsat → Copiază)
    _api("sendMessage", data={"chat_id": chat, "text": caption[:4096], "disable_web_page_preview": True})
    # 3) Butoanele de feedback
    kb = {"inline_keyboard": [[
        {"text": "✅ Am postat", "callback_data": f"ok:{post_id}"},
        {"text": "👎 Nu e bun", "callback_data": f"no:{post_id}"},
    ]] + ([[{"text": "🔗 Articolul original", "url": link}]] if link.startswith("http") else [])}
    _api("sendMessage", data={"chat_id": chat,
                              "text": f"👆 Postare nouă: {headline}\n"
                                      "Salvează pozele în galerie (în ordine), apoi postează-le ca un carusel pe Instagram.",
                              "reply_markup": json.dumps(kb)})


def send_album(files, caption):
    """Album + descriere, fără butoane (pentru teste)."""
    from .writer import cap_hashtags
    caption = cap_hashtags(caption)
    chat = config.TELEGRAM_CHAT_ID
    media, handles = [], {}
    try:
        for i, f in enumerate(files[:10]):
            handles[f"img{i}"] = open(f, "rb")
            media.append({"type": "photo", "media": f"attach://img{i}"})
        _api("sendMediaGroup", data={"chat_id": chat, "media": json.dumps(media)},
             files={k: (f"{k}.jpg", h, "image/jpeg") for k, h in handles.items()})
    finally:
        for h in handles.values():
            h.close()
    _api("sendMessage", data={"chat_id": chat, "text": caption[:4096], "disable_web_page_preview": True})


def send_video(path, caption, yt_title, yt_desc, info=None):
    """Videoclipul (Shorts/Reels/TikTok), apoi titlul și descrierea YouTube, fiecare
    în mesajul lui, fără etichete: pe telefon ții apăsat pe mesaj -> Copiază."""
    chat = config.TELEGRAM_CHAT_ID
    info = info or {}
    with open(path, "rb") as fh:
        _api("sendVideo", data={"chat_id": chat, "caption": caption[:1024], "supports_streaming": "true",
                                "width": 1080, "height": 1920, "duration": int(info.get("duration", 0))},
             files={"video": ("short.mp4", fh, "video/mp4")})
    _api("sendMessage", data={"chat_id": chat, "text": yt_title, "disable_web_page_preview": True})
    _api("sendMessage", data={"chat_id": chat, "text": yt_desc[:4096], "disable_web_page_preview": True})


def _buttons(chat, post_id, headline, link, hint):
    kb = {"inline_keyboard": [[
        {"text": "✅ Am postat", "callback_data": f"ok:{post_id}"},
        {"text": "👎 Nu e bun", "callback_data": f"no:{post_id}"},
    ]] + ([[{"text": "🔗 Articolul original", "url": link}]] if link.startswith("http") else [])}
    _api("sendMessage", data={"chat_id": chat, "text": f"👆 {headline}\n{hint}", "reply_markup": json.dumps(kb)})


def send_video_post(path, info, yt_title, yt_desc, ig_caption, post_id, headline, link, breaking=False,
                    variant=None, tiktok=None, xtext=None):
    """Postare de tip video: pentru YouTube Shorts și Instagram Reels."""
    from .writer import cap_hashtags
    ig_caption = cap_hashtags(ig_caption)
    chat = config.TELEGRAM_CHAT_ID
    head = ("🚨🚨 BREAKING – POSTEAZĂ ACUM! 🚨🚨\n" + headline + "\n\n") if breaking else ""
    if variant:
        head += f"🧪 Test: {variant}\n\n"
    _api("sendMessage", data={"chat_id": chat, "text": head +
         "🎬 VIDEO – YouTube Shorts + Instagram Reels\n"
         "Mai jos, fiecare în mesajul lui (ține apăsat → Copiază):\n"
         "1. videoclipul\n2. titlul pentru YouTube\n3. descrierea pentru YouTube\n4. descrierea pentru Reel (Instagram)" +
         ("\n5. descrierea pentru TikTok" if tiktok else "") + ("\n6. textul pentru X" if xtext and config.X_TEXT else "")})
    with open(path, "rb") as fh:
        sent = _api("sendVideo", data={"chat_id": chat, "supports_streaming": "true", "width": 1080, "height": 1920,
                                       "duration": int(info.get("duration", 0))},
                    files={"video": ("short.mp4", fh, "video/mp4")})
    file_id = ((sent or {}).get("video") or (sent or {}).get("document") or {}).get("file_id")
    _api("sendMessage", data={"chat_id": chat, "text": yt_title, "disable_web_page_preview": True})
    _api("sendMessage", data={"chat_id": chat, "text": yt_desc[:4096], "disable_web_page_preview": True})
    _api("sendMessage", data={"chat_id": chat, "text": ig_caption[:4096], "disable_web_page_preview": True})
    if tiktok:
        _api("sendMessage", data={"chat_id": chat, "text": "🎵 TikTok:\n\n" + tiktok[:4000],
                                  "disable_web_page_preview": True})
    if xtext and config.X_TEXT:
        _api("sendMessage", data={"chat_id": chat, "text": "𝕏 X (încape în limita de 280):\n\n" + xtext,
                                  "disable_web_page_preview": True})
    _buttons(chat, post_id, headline, link, "Salvează videoclipul și urcă-l pe YouTube (Shorts), ca Reel pe Instagram"
             + (" și pe TikTok (tiktok.com → Încarcă)." if tiktok else ".")
             + ("\n🦋 „✅ Am postat” = aprobat: pleacă automat și pe Bluesky (în ~10 minute).\nButoanele se schimbă în „✅ Notat” când botul a primit apăsarea."
                if config.BLUESKY_APP_PASSWORD else ""))
    return file_id


def download_file(file_id):
    """Descarcă un fișier trimis anterior pe Telegram (max. 20 MB prin Bot API)."""
    info = _api("getFile", data={"file_id": file_id})
    url = f"https://api.telegram.org/file/bot{config.TELEGRAM_BOT_TOKEN}/{info['file_path']}"
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    return r.content


def notify(text):
    if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        try:
            _api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": text[:4000]})
        except Exception as e:
            print(f"  [telegram] {e}")


def fetch_feedback(offset):
    """Citește apăsările de butoane de la ultima rulare.
    Întoarce (listă de (acțiune, post_id), offset_nou)."""
    updates = _api("getUpdates", data={"offset": offset, "timeout": 0,
                                       "allowed_updates": json.dumps(["callback_query", "message"])})
    out, new_offset = [], offset
    for u in updates:
        new_offset = max(new_offset, u["update_id"] + 1)
        cq = u.get("callback_query")
        if not cq:
            continue
        try:
            action, pid = cq.get("data", "").split(":")
            if action not in ("ok", "no"):
                continue
            out.append((action, int(pid)))
            # butoanele se înlocuiesc cu confirmarea, ca să se vadă că apăsarea a ajuns
            msg = cq.get("message") or {}
            old = (msg.get("reply_markup") or {}).get("inline_keyboard") or []
            links = [row for row in old if row and row[0].get("url")]
            label = ("✅ Notat: postat" + (" · 🦋 pleacă pe Bluesky" if config.BLUESKY_APP_PASSWORD else "")
                     if action == "ok" else "👎 Notat: respins")
            if msg.get("message_id"):
                _api("editMessageReplyMarkup", data={
                    "chat_id": msg["chat"]["id"], "message_id": msg["message_id"],
                    "reply_markup": json.dumps({"inline_keyboard": [[{"text": label, "callback_data": "done:0"}]] + links})})
        except Exception:
            pass
        try:
            _api("answerCallbackQuery", data={"callback_query_id": cq["id"]})
        except Exception:
            pass
    return out, new_offset


def find_groups():
    """Grupurile în care a fost adăugat botul: {chat_id: titlu}."""
    updates = _api("getUpdates", data={"timeout": 0})
    out = {}
    for u in updates:
        for key in ("message", "my_chat_member"):
            chat = (u.get(key) or {}).get("chat") or {}
            if chat.get("type") in ("group", "supergroup"):
                out[chat["id"]] = chat.get("title", "")
    return out


def find_chat_ids():
    """Pentru configurare: arată chat_id-urile celor care au scris botului."""
    updates = _api("getUpdates", data={"timeout": 0})
    seen = {}
    for u in updates:
        msg = u.get("message") or (u.get("callback_query") or {}).get("message") or {}
        chat = msg.get("chat") or {}
        if chat.get("id"):
            seen[chat["id"]] = chat.get("username") or chat.get("first_name") or ""
    return seen
