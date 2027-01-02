"""Motorsport News Bot – punctul de pornire.

Comenzi:
  python main.py run            caută știri, generează și publică (dacă e configurat Instagram)
  python main.py run --dry-run  generează postarea în output/, fără să publice
  python main.py check          verifică cheile și contul de Instagram
  python main.py insights       colectează statisticile postărilor (+ raport săptămânal)
  python main.py refresh-token  reînnoiește tokenul Instagram (îl afișează pe stdout)
  python main.py import-legacy motorsport_history.db
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

from bot import backgrounds, config, render, sources, storage, writer


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def make_videos(content, story, bg, accent, folder, seed, variants, conn=None):
    """Generează videoclipul (sau variantele) și întoarce [(cale, info, etichetă)]."""
    from bot import music, video
    last = storage.kv_get(conn, "last_music_style") if conn else None
    style = music.style_for(content, last, seed)
    if conn:
        storage.kv_set(conn, "last_music_style", style)
    out = []
    for k, (label, voice, fmt, fx) in enumerate(variants):
        p = folder / f"short_{fmt or config.VIDEO_STYLE}{'_voce' if voice else ''}{'_' + str(k) if k else ''}.mp4"
        c = content
        if fx and "notease" in fx:                       # doar în probă: varianta fără întrebarea de început
            c = {**content, "tease": ""}
            fx = [x for x in fx if x != "notease"]
        try:
            if fmt == "lb":
                from bot import letterbox
                info = letterbox.make(c, bg, accent, p, seed=seed, music_style=style)
                log(f"Video {label}: {info}")
                out.append((p, info, label))
                continue
            info = video.make_video(c, bg, accent, p, with_voice=voice, seed=seed, music_style=style, fmt=fmt,
                                    fx=fx)
            log(f"Video {label}: {info}")
            out.append((p, info, label))
        except Exception as e:
            log(f"Video {label} eșuat: {e}")
    return out


def choose_format(conn, hint):
    """Video sau carusel, ca să iasă pe zi DAILY_VIDEOS videoclipuri + DAILY_CAROUSELS carusele."""
    if config.PUBLISHER != "telegram":
        return "carousel"               # publicarea automată suportă doar caruselul
    done = storage.format_counts_today(conn)
    v_left = config.DAILY_VIDEOS - done.get("video", 0)
    c_left = config.DAILY_CAROUSELS - done.get("carousel", 0)
    if v_left > 0 and c_left <= 0:
        return "video"
    if c_left > 0 and v_left <= 0:
        return "carousel"
    if hint in ("video", "carousel"):
        return hint
    return "video" if v_left >= c_left else "carousel"


def load_stories(conn):
    log("Colectez știrile...")
    articles = [a for a in sources.fetch_all() if not storage.is_seen(conn, a.link)]
    stories = sources.cluster(articles)[:40] if articles else []
    log(f"{len(articles)} articole noi, {len(stories)} subiecte distincte.")
    return stories


def make_post(conn, dry_run, video_sample=False, stories=None, breaking_story=None, extra=False):
    if breaking_story is not None:
        try:
            return produce_post(conn, breaking_story, dry_run, breaking=True)
        except (StaleStory, Rejected) as e:
            log(f"Breaking anulat: {e}")
            return None
    stories = stories if stories is not None else load_stories(conn)
    if not stories:
        log("Nicio știre nouă.")
        return None

    feedback = {"instagram_stats": storage.performance_summary(conn),
                "editor_choices": storage.feedback_summary(conn)}
    choice, reason = writer.pick_story(stories, storage.recent_headlines(conn), feedback,
                                      topics=storage.recent_topics(conn),
                                      recent_24h=storage.headlines_since(conn, 24))
    import time as _time
    t_start = _time.time()
    for attempt in range(config.MAX_STORY_TRIES):
        if attempt and _time.time() - t_start > config.MAX_TRY_MINUTES * 60:
            log("Timpul pentru încercări s-a terminat.")
            break
        log(f"Alegere ({config.TEXT_AI}): {choice} – {reason}")
        if choice < 0 or choice >= len(stories):
            global LAST_SKIP_REASON
            LAST_SKIP_REASON = reason
            return None
        story = stories[choice]
        try:
            return produce_post(conn, story, dry_run, video_sample=video_sample, extra=extra)
        except (StaleStory, Rejected) as e:
            log(f"Sar peste știre: {e}")
            if isinstance(e, Rejected):
                _day_stat(conn, "rejected")
                if not dry_run:
                    storage.mark_seen(conn, story.articles)
            stories = stories[:choice] + stories[choice + 1:]
            if not stories:
                return None
            choice, reason = writer.pick_story(stories, storage.recent_headlines(conn), feedback,
                                              topics=storage.recent_topics(conn),
                                      recent_24h=storage.headlines_since(conn, 24))
    log("Nicio știre n-a trecut verificarea.")
    if not dry_run:
        from bot import reserve, telegram
        today = _now_local().date()
        clip = None
        try:
            clip = reserve.next_clip(conn, today) if config.RESERVE_ENABLED else None
            if clip:
                reserve.send(conn, clip, today)
                _day_stat(conn, "reserve")
                log(f"Rezervă folosită: {clip['id']}")
                left = reserve.stock(conn, today)
                if left < 3:
                    telegram.notify(f"🛟 Mai sunt doar {left} clipuri de rezervă nefolosite. Spune-i lui Claude să mai facă.")
                return "reserve"
        except Exception as e:
            log(f"Rezerva a eșuat: {e}")
        _day_stat(conn, "empty")
        telegram.notify("⚠️ Postarea programată acum n-a ieșit: nicio știre de azi n-a trecut verificarea"
                        + (" și nici rezerva n-a mers" if clip else "") + ". Restul zilei merge normal.")
    return None


FX_ROTATION = [("ACTUAL", []), ("A", ["build"]), ("B", ["facts"]), ("C", ["count", "dateplace"])]
FX_NAMES = {"ACTUAL": "formatul actual", "A": "A – textul apare rând cu rând", "B": "B – rând de fapte",
            "C": "C – cifra numără + data și locul", "E": "E – traseul circuitului",
            "LB": "LB – bandă fixă (titlul sus, poza la mijloc)"}


def pick_layout(conn, content, dry_run):
    """Test A/B: un videoclip obișnuit din două iese în formatul letterbox."""
    if not config.LETTERBOX_AB or not conn:
        return None
    i = int(storage.kv_get(conn, "lb_rotation", 0) or 0)
    if not dry_run:
        storage.kv_set(conn, "lb_rotation", i + 1)
    if i % 2 == 1:
        content["_fx_variant"] = "LB"
        return "lb"
    return None


def pick_fx(conn, content, dry_run):
    """Săptămâna de test: fiecare video primește alt efect, prin rotație; E doar la știrile despre un circuit."""
    if not config.FX_TEST:
        return None
    from bot import video
    if video.find_circuit(content)[1]:
        content["_fx_variant"] = "E"
        return ["trace"]
    i = int(storage.kv_get(conn, "fx_rotation", 0) or 0) if conn else 0
    name, fx = FX_ROTATION[i % len(FX_ROTATION)]
    if conn and not dry_run:
        storage.kv_set(conn, "fx_rotation", i + 1)
    content["_fx_variant"] = name
    return fx


class StaleStory(Exception):
    pass


from bot.verify import Rejected  # noqa: E402


def _day_stat(conn, key, n=1):
    """Contoare pe zi pentru raportul de seară: postate, corectate, prudente, respinse, rezerve."""
    k = f"daystat:{_now_local():%Y-%m-%d}"
    d = _kv_json(conn, k)
    d[key] = d.get(key, 0) + n
    storage.kv_set(conn, k, json.dumps(d))


def _kv_json(conn, k):
    raw = storage.kv_get(conn, k)
    try:
        v = json.loads(raw) if raw else {}
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def send_engagement_extras(conn, content, bg, accent, folder, test=False):
    """După postare: primul comentariu (de copiat) și, o dată pe zi, Story-ul cu întrebarea zilei."""
    from pathlib import Path
    from bot import story as story_mod, telegram
    fc = writer.first_comment(content)
    if fc:
        telegram.notify("💬 Primul comentariu (pune-l imediat după ce publici):")
        telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": fc})
    today = _now_local().date().isoformat()
    if not config.STORY_POLL and not test:
        return
    if not test and storage.kv_get(conn, "story_day") == today:
        return
    p = content.get("poll") or {}
    if not p.get("question"):
        return
    path = Path(folder) / "story.jpg"
    story_mod.story_image(content, bg, accent).save(path, quality=92)
    telegram.notify("📲 Story-ul zilei: pune poza în Story, adaugă sticker-ul POLL peste caseta punctată "
                    "și scrie variantele de mai jos.")
    with open(path, "rb") as fh:
        telegram._api("sendPhoto", data={"chat_id": config.TELEGRAM_CHAT_ID,
                                         "caption": f"{p['question']}\nA: {p['a']}\nB: {p['b']}"},
                      files={"photo": ("story.jpg", fh, "image/jpeg")})
    if not test:
        storage.kv_set(conn, "story_day", today)


def produce_post(conn, story, dry_run, video_sample=False, breaking=False, force_fmt=None, extra=False):
    import datetime as _dt
    full, dates = {}, []
    for a in story.articles[:3]:
        txt, date, real = sources.fetch_article(a.link)
        if txt:
            full[a.link] = txt
        if date:
            dates.append(date)
            log(f"  Articol {real[:90]} – publicat {date}")
    # Google News scoate uneori articole vechi (actualizate) ca fiind „noi”: verificăm data reală.
    if dates:
        newest = max(_dt.date.fromisoformat(d) for d in dates)
        age = (_dt.date.today() - newest).days
        if age > config.MAX_STORY_AGE_DAYS:
            if not dry_run:
                storage.mark_seen(conn, story.articles)
            raise StaleStory(f"„{story.main.title[:80]}” e din {newest} ({age} zile)")
    elif all("news.google.com" in a.link for a in story.articles):
        log("  Atenție: nu am putut verifica data articolului (doar Google News).")
    from bot import verify
    content, vrep = verify.write_verified(story, full, log=log)
    content["_verify"] = vrep
    if breaking:
        content["tag"] = "BREAKING"
    log(f"Titlu: {content['headline']}")

    accent = render.accent_for(content)
    seed = random.randint(0, 10**9)
    used = storage.recent_bg_ids(conn)
    # stilul de fundal generat se rotește: niciodată același ca la ultimele 3 postări
    recent_styles = [x.split(":", 1)[1] for x in storage.recent_bg_list(conn, 3) if str(x).startswith("gen:")]
    free = [s for s in backgrounds.GEN_STYLES if s not in recent_styles] or backgrounds.GEN_STYLES
    content["_bg_style"] = random.choice(free)
    bg, bg_type, credit, bg_id = backgrounds.pick_background(content["series"], accent, content, seed, used)
    content["photo_credit"] = credit

    if video_sample:
        fmt = "both"
    elif breaking:
        fmt = "video" if config.PUBLISHER == "telegram" else "carousel"
    else:
        fmt = force_fmt or choose_format(conn, content.get("format_hint"))
    log(f"Format: {fmt} (sugestie AI: {content.get('format_hint')})")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = config.OUTPUT_DIR / f"{stamp}_{content['series'].replace(' ', '')}_{seed % 1000:03d}"
    folder.mkdir(parents=True, exist_ok=True)
    caption = writer.build_caption(content, story)
    (folder / "caption.txt").write_text(caption, encoding="utf-8")
    (folder / "content.json").write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")

    files = []
    if fmt in ("carousel", "both"):
        for i, im in enumerate(render.render_post(content, bg, accent)):
            p = folder / f"{stamp}_{i + 1:02d}.jpg"
            im.convert("RGB").save(p, "JPEG", quality=92, subsampling=0)
            files.append(p)
        log(f"Generat {len(files)} slide-uri în {folder} (fundal: {bg_type})")

    videos = []
    if fmt in ("video", "both"):
        lay = None if video_sample else pick_layout(conn, content, dry_run)
        variants = ([("FORMATUL ACTUAL", False, "v2", list(config.VIDEO_FX)),
                     ("NOU – LETTERBOX (titlul fix sus)", False, "lb", [])]
                    if video_sample
                    else [("", False, "lb", [])] if lay == "lb"
                    else [("", config.VIDEO_VOICE, None, pick_fx(conn, content, dry_run))])
        videos = make_videos(content, story, bg, accent, folder, seed, variants, conn=None if dry_run else conn)
        if fmt == "video" and not videos:
            raise RuntimeError("Videoclipul nu a putut fi generat")

    if video_sample:
        from bot import telegram, video
        yt_title, yt_desc = video.youtube_texts(content, story)
        telegram.notify("🧪 TEST – aceeași știre în formatul actual și în formatul nou cu bandă fixă:")
        for p, info, label in videos:
            _send_video_only(p, f"{label} ({info['duration']}s)", info)
        telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": yt_title})
        telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": yt_desc[:4096],
                                           "disable_web_page_preview": True})
        log("Mostre video trimise pe Telegram.")
        return folder

    if dry_run:
        return folder

    post_id = storage.add_post(conn, series=content["series"], headline=content["headline"],
                               topic_key=story.main.title, links=[a.link for a in story.articles],
                               bg_type=bg_type, n_slides=len(files), status="generated",
                               bg_id=bg_id, format=fmt, kind="breaking" if breaking else ("extra" if extra else "regular"),
                               summary=((content.get("dek") or "").rstrip(".") + ". " if content.get("dek") else "") +
                               content.get("caption", "")[:200],
                               variant=content.get("_fx_variant"))
    # Știrile din grupul ales (și duplicatele lor) nu mai sunt luate în calcul
    storage.mark_seen(conn, story.articles)

    if config.PUBLISHER == "none":
        log("Nicio metodă de publicare configurată: postarea rămâne doar generată.")
        return folder

    try:
        if config.PUBLISHER == "telegram":
            from bot import channel, telegram
            vrep = content.get("_verify", "")
            _day_stat(conn, "posted")
            if vrep and not vrep.startswith("✅"):
                _day_stat(conn, "fixed" if vrep.startswith("🔧") else "safe")
                telegram.notify(f"🔎 Verificare: {vrep}. Aruncă o privire pe text înainte să postezi.")
            if fmt == "video" and config.BUFFER_PUBLISH and not breaking_needs_manual(breaking):
                from bot import video
                yt_title, yt_desc = video.youtube_texts(content, story)
                p, info, _ = videos[0]
                tk = None
                if config.TIKTOK_CUT:          # tăietură separată, mai scurtă, doar pentru TikTok
                    try:
                        tk = p.with_name(p.stem + "_tiktok.mp4")
                        tinfo = video.make_video(content, bg, accent, tk, with_voice=False, seed=seed, fmt="v2", fx=(),
                                                 tiktok=True)
                        log(f"Video TikTok: {tinfo}")
                    except Exception as e:
                        log(f"Tăietura TikTok a eșuat, pleacă videoclipul comun: {e}")
                        tk = None
                send_via_buffer(conn, post_id, p, info, content, story, caption, yt_title, yt_desc, vrep,
                                breaking=breaking, tiktok_path=tk)
                channel.publish_video(p, caption, info, story.main.link)
            elif fmt == "video":
                from bot import video
                yt_title, yt_desc = video.youtube_texts(content, story)
                p, info, _ = videos[0]
                fid = telegram.send_video_post(p, info, yt_title, yt_desc, caption, post_id,
                                               content["headline"], story.main.link, breaking=breaking,
                                               variant=FX_NAMES.get(content.get("_fx_variant")),
                                               tiktok=video.tiktok_text(content), xtext=video.x_post_text(content))
                queue_bluesky(conn, post_id, fid, content)
                channel.publish_video(p, caption, info, story.main.link)
            else:
                telegram.send_post(files, caption, post_id, content["headline"], story.main.link)
                channel.publish_album(files, caption, story.main.link)
            storage.update_post(conn, post_id, status="sent")
            log(f"Trimis pe Telegram ({fmt}).")
            try:
                send_engagement_extras(conn, content, bg, accent, folder)
            except Exception as e:
                log(f"  Extra (comentariu/story) nereușit: {e}")
            return folder
        if config.PUBLISHER == "uploadpost":
            from bot import uploadpost
            req_id, pid, link = uploadpost.publish(files, caption, content["headline"],
                                                   content.get("alt_text", ""), ai_generated=(bg_type == "ai"))
            media_ref = f"up:{req_id}"
        else:
            from bot import instagram
            urls = instagram.host_images(files)
            media_ref, link = instagram.publish_carousel(urls, caption, content.get("alt_text", ""),
                                                         ai_generated=(bg_type == "ai"))
        storage.update_post(conn, post_id, status="published", ig_media_id=media_ref, permalink=link)
        log(f"PUBLICAT: {link or media_ref}")
    except Exception as e:
        storage.update_post(conn, post_id, status="failed", error=str(e)[:500])
        raise
    return folder


def send_static_reel(files, caption, series, title, test=False, cta="SAVE IT FOR LATER"):
    """Reel din imaginile unei postări statice (Instagram aproape nu le arată pe cele statice)."""
    import random
    from bot import channel, slideshow
    try:
        accent = config.SERIES_STYLE.get(series, config.SERIES_STYLE["OTHER"])["accent"]
        p = Path(files[0]).parent / "reel.mp4"
        info = slideshow.make_slideshow(files, p, accent, cta=cta, seed=random.randint(0, 10**6))
        if config.BUFFER_PUBLISH and not test:
            head = caption.strip().split("\n")[0][:95]
            yt_title = (head if len(head) <= 88 else head[:85].rsplit(" ", 1)[0] + "…") + " #Shorts"
            tags_line = " ".join(w for w in caption.split() if w.startswith("#"))[:150]
            tiktok = head + "\n\n" + tags_line
            buffer_generic(None, p, info, title, writer.cap_hashtags(caption), yt_title, caption, tiktok,
                           tags=[series if series != "OTHER" else "NEWS"])
            return p
        _send_video_only(p, ("🧪 TEST – " if test else "") + f"🎬 REEL – {title} ({info['duration']}s), "
                         "pentru Instagram Reels + YouTube Shorts. Descrierea e cea de la imagini.", info)
        # Canalul de Telegram primește o singură postare: caruselul (publicat de cel care cheamă funcția).
        # Reel-ul e doar pentru Instagram Reels + YouTube Shorts.
        return p
    except Exception as e:
        log(f"  Reel din imagini nereușit: {e}")
        return None


def _send_video_only(path, caption, info):
    from bot import telegram
    with open(path, "rb") as fh:
        telegram._api("sendVideo", data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": caption,
                                         "supports_streaming": "true", "width": 1080, "height": 1920,
                                         "duration": int(info.get("duration", 0))},
                      files={"video": ("short.mp4", fh, "video/mp4")})


CURRENT_SLOT = None
LAST_SKIP_REASON = ""


def buffer_time():
    """Ora din Buffer: ora fixă a postării, dacă mai sunt cel puțin BUFFER_MIN_VETO minute până la ea;
    altfel acum + BUFFER_MIN_VETO (știri de ultimă oră sau o postare care a durat mai mult)."""
    from datetime import timedelta, timezone
    now = _now_local()
    soon = now + timedelta(minutes=config.BUFFER_MIN_VETO)
    if CURRENT_SLOT:
        hh, mm = (int(x) for x in CURRENT_SLOT.split(":"))
        at = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if at >= soon:
            return at.astimezone(timezone.utc)
    return soon.astimezone(timezone.utc)


def breaking_needs_manual(breaking):
    return False                      # și știrile de ultimă oră merg prin Buffer (tot cu ora de veto)


def send_via_buffer(conn, post_id, p, info, content, story, caption, yt_title, yt_desc, vrep="", breaking=False,
                    tiktok_path=None):
    """Programează în Buffer (Instagram + TikTok automat, YouTube cu notificare) și trimite lui George o fișă."""
    from zoneinfo import ZoneInfo
    from bot import buffer, telegram, video, writer
    first = writer.first_comment(content)
    texts = {"yt_title": yt_title, "yt_desc": yt_desc, "ig_caption": caption, "tiktok": video.tiktok_text(content),
             "first_comment": first}
    tags = [content.get("series") if content.get("series") not in (None, "OTHER") else "NEWS"]
    if breaking:
        tags.append("BREAKING")
    if vrep and not vrep.startswith("✅"):
        tags.append("CORECTAT")
    approval = config.BUFFER_APPROVAL
    ids, errors, when = buffer.schedule(p, texts, when=buffer_time(), tags=tags, draft=approval,
                                        paths={"tiktok": tiktok_path} if tiktok_path else None)
    local = when.astimezone(ZoneInfo(config.TIMEZONE)).strftime("%H:%M")
    yt_note = "notificare pe telefon (publici tu din aplicația YouTube)" if config.BUFFER_YT_MODE == "notification" \
        else "automat"
    head = (f"🟡 DE APROBAT ÎN BUFFER – pentru {local}" if approval else f"📅 PROGRAMAT ÎN BUFFER pentru {local}")
    if breaking:
        head = "🚨 BREAKING – " + head + " (aprobă repede: știrea e fierbinte)"
    lines = [head, f"📰 {content['headline']}", ""]
    for s, label in (("instagram", "Instagram Reels: automat"), ("instagram_story", "Instagram Story: automat"),
                     ("tiktok", "TikTok: automat (Story-ul TikTok îl faci tu)"),
                     ("youtube", f"YouTube Shorts: {yt_note}")):
        lines.append(("✅ " if s in ids else "❌ ") + label + (f" – eroare: {errors[s][:150]}" if s in errors else ""))
    lines += ["", f"🔎 {vrep or 'verificare: -'}", f"🔗 Sursa: {story.main.link}", ""]
    blob = " ".join([content.get("headline", ""), content.get("dek", ""),
                     " ".join(sl.get("body", "") for sl in content.get("slides", []))]).lower()
    for name, handle in config.RO_DRIVERS.items():       # pilot român în știre -> sugestie de Collab pe Instagram
        if name.lower() in blob:
            who = f"@{handle}" if handle else "caută-i contul pe Instagram"
            lines += [f"🤝 Pilot român: {name} – invită-l la Collab pe Instagram ({who}): postarea apare și la "
                      "urmăritorii lui. În Instagram: postarea → ⋯ → Edit → Tag people → Invite collaborator.", ""]
    if approval:
        lines.append(f"✅ Ca să plece: în aplicația Buffer → Drafts (Ciorne), deschide fiecare ciornă (Reel, Story, "
                     f"TikTok, YouTube) și "
                     f"apasă „Schedule Post” (ora {local} e deja setată). Dacă nu aprobi, nu pleacă nimic "
                     "(nici pe Bluesky).")
    else:
        lines.append(f"Dacă e ceva greșit, șterge postarea din aplicația Buffer până la {local}. "
                     "Dacă nu faci nimic, pleacă singură (și pe Bluesky).")
    with open(p, "rb") as fh:
        sent = telegram._api("sendVideo", data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": "\n".join(lines)[:1024],
                                                "supports_streaming": "true", "width": 1080, "height": 1920,
                                                "duration": int(info.get("duration", 0))},
                             files={"video": ("short.mp4", fh, "video/mp4")})
    if first:
        telegram.notify("💬 Primul comentariu – " + ("pe Instagram îl pune Buffer automat; fixează-l cu pin. Pe "
                        "TikTok și YouTube pune-l tu și fixează-l:" if config.BUFFER_FIRST_COMMENT else
                        "pune-l și fixează-l după ce apare:"))
        telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": first})
    file_id = ((sent or {}).get("video") or (sent or {}).get("document") or {}).get("file_id")
    queue_bluesky(conn, post_id, file_id, content)
    due = json.loads(storage.kv_get(conn, "buffer_due", "[]"))
    due.append({"pid": post_id, "at": when.timestamp(), "ids": ids, "first": first or ""})
    storage.kv_set(conn, "buffer_due", json.dumps(due))
    hist = json.loads(storage.kv_get(conn, "buffer_log", "[]"))[-30:]
    hist.append({"pid": post_id, "at": when.timestamp(), "ids": ids, "errors": errors})
    storage.kv_set(conn, "buffer_log", json.dumps(hist))
    log(f"Buffer: programat {ids} pentru {when.isoformat()} · erori {errors}")
    if errors and not ids:
        raise RuntimeError(f"Buffer n-a programat nimic: {errors}")


def buffer_generic(conn, p, info, headline, caption, yt_title, yt_desc, tiktok, first="", tags=(), post_id=None,
                   bsky_content=None, source_link="", when=None):
    """Orice videoclip (briefing, tracker, calendar, săptămâna cursei…) -> ciorne în Buffer + fișă în Telegram."""
    from zoneinfo import ZoneInfo
    from bot import buffer, telegram
    texts = {"yt_title": yt_title, "yt_desc": yt_desc, "ig_caption": caption, "tiktok": tiktok, "first_comment": first}
    approval = config.BUFFER_APPROVAL
    ids, errors, when = buffer.schedule(p, texts, when=when or buffer_time(), tags=list(tags), draft=approval)
    local = when.astimezone(ZoneInfo(config.TIMEZONE)).strftime("%H:%M")
    lines = [(f"🟡 DE APROBAT ÎN BUFFER – pentru {local}" if approval else f"📅 PROGRAMAT ÎN BUFFER pentru {local}"),
             f"📰 {headline}", ""]
    for s, label in (("instagram", "Instagram Reels"), ("instagram_story", "Instagram Story"),
                     ("tiktok", "TikTok (Story-ul TikTok îl faci tu)"), ("youtube", "YouTube Shorts")):
        lines.append(("✅ " if s in ids else "❌ ") + label + (f" – eroare: {errors[s][:150]}" if s in errors else ""))
    if source_link:
        lines += ["", f"🔗 {source_link}"]
    lines += ["", ("✅ Ca să plece: Buffer → Drafts, deschide fiecare ciornă și apasă „Schedule Post”." if approval
                   else f"Dacă e ceva greșit, șterge din Buffer până la {local}.")]
    with open(p, "rb") as fh:
        sent = telegram._api("sendVideo", data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": "\n".join(lines)[:1024],
                                                "supports_streaming": "true", "width": 1080, "height": 1920,
                                                "duration": int(info.get("duration", 0))},
                             files={"video": ("short.mp4", fh, "video/mp4")})
    if first:
        telegram.notify("💬 Primul comentariu – pe Instagram îl pune Buffer; pe TikTok pune-l tu. Fixează-l cu pin:")
        telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": first})
    file_id = ((sent or {}).get("video") or {}).get("file_id")
    if conn is not None and post_id and bsky_content is not None:
        queue_bluesky(conn, post_id, file_id, bsky_content)
    if conn is not None:
        due = json.loads(storage.kv_get(conn, "buffer_due", "[]"))
        due.append({"pid": post_id or 0, "at": when.timestamp(), "ids": ids, "first": first or ""})
        storage.kv_set(conn, "buffer_due", json.dumps(due))
    log(f"Buffer (special): {headline} → {ids} · erori {errors}")
    return ids


def process_buffer_due(conn):
    """După ora programată: dacă postarea mai e în Buffer (George n-a șters-o), pleacă și pe Bluesky."""
    import time as _t
    from bot import buffer
    if not buffer.enabled():
        return
    due = json.loads(storage.kv_get(conn, "buffer_due", "[]"))
    left = []
    for d in due:
        if _t.time() < d["at"] + 600:
            left.append(d)
            continue
        pid = d["pid"]
        try:
            st = {s: buffer.post_status(i) for s, i in d["ids"].items()}
        except Exception as e:
            log(f"Buffer: nu pot verifica postarea {pid}: {e}")
            if _t.time() < d["at"] + 6 * 3600:
                left.append(d)
            continue
        alive = [s for s, v in st.items() if v in ("sent", "sending")]
        waiting = [s for s, v in st.items() if v in ("draft", "scheduled")]
        if st.get("youtube") == "sent" and d.get("first") and not d.get("yt_commented"):
            if yt_first_comment(d):
                d["yt_commented"] = True
            elif _t.time() < d["at"] + 3 * 3600:
                waiting.append("youtube-comment")
        if not alive and waiting and _t.time() < d["at"] + 3 * 3600:
            left.append(d)                    # încă neaprobată / neplecată: mai verificăm până la 3 ore
            continue
        if alive and not pid:
            pass                                   # postare specială fără rând în istoric: doar comentariul YouTube
        elif alive:
            storage.update_post(conn, pid, status="posted")
            publish_bluesky(conn, pid)             # o singură dată (bsky_done)
            if "youtube-comment" in waiting or (st.get("youtube") in ("draft", "scheduled")
                                                and _t.time() < d["at"] + 3 * 3600):
                left.append(d)                     # mai așteptăm comentariul YouTube / aprobarea YouTube
        elif pid:
            storage.update_post(conn, pid, status="rejected")
            log(f"Buffer: postarea {pid} a fost ștearsă de George – nu pleacă pe Bluesky.")
    storage.kv_set(conn, "buffer_due", json.dumps(left))


def yt_first_comment(d):
    """Pune primul comentariu sub Short-ul publicat de Buffer. True dacă a reușit (sau nu e configurat)."""
    from bot import buffer, telegram, ytcomment
    if not ytcomment.enabled():
        return True
    try:
        link = buffer.gql("query($i: PostId!) { post(input: {id: $i}) { externalLink } }",
                          {"i": d["ids"]["youtube"]})["post"].get("externalLink")
        vid = ytcomment.video_id(link)
        if not vid:
            log(f"YouTube: încă nu am linkul videoclipului ({link})")
            return False
        ytcomment.comment(vid, d["first"])
        telegram.notify(f"💬 Comentariul a fost pus pe YouTube (youtube.com/shorts/{vid}). Fixează-l cu pin.")
        log(f"YouTube: comentariu pus la {vid}")
        return True
    except Exception as e:
        log(f"YouTube: comentariul a eșuat: {e}")
        return False


def queue_bluesky(conn, post_id, file_id, content):
    """Pregătește postarea pentru Bluesky; pleacă doar după „✅ Am postat” pe Telegram."""
    from bot import bluesky
    if not (bluesky.enabled() and file_id):
        return
    from bot.writer import SERIES_TAGS
    text = bluesky.compose(content.get("tease") or content["headline"], content.get("dek", ""),
                           content.get("hashtags", []), SERIES_TAGS.get(content.get("series"), "#Racing"))
    storage.kv_set(conn, f"bsky:{post_id}", json.dumps({"file_id": file_id, "text": text,
                                                        "alt": content.get("alt_text", "")[:900]}))


def publish_bluesky(conn, pid):
    from bot import bluesky, telegram
    raw = storage.kv_get(conn, f"bsky:{pid}")
    if not raw or storage.kv_get(conn, f"bsky_done:{pid}") or not bluesky.enabled():
        return
    try:
        job = json.loads(raw)
        url = bluesky.post_video(telegram.download_file(job["file_id"]), job["text"], job.get("alt", ""))
        storage.kv_set(conn, f"bsky_done:{pid}", url)
        retry = [x for x in json.loads(storage.kv_get(conn, "bsky_retry", "[]")) if x != pid]
        storage.kv_set(conn, "bsky_retry", json.dumps(retry))
        telegram.notify(f"🦋 Publicat pe Bluesky: {url}")
        log(f"Bluesky: {url}")
    except Exception as e:
        log(f"Bluesky nereușit: {e}")
        retry = json.loads(storage.kv_get(conn, "bsky_retry", "[]"))
        tries = int(storage.kv_get(conn, f"bsky_try:{pid}", 0)) + 1
        storage.kv_set(conn, f"bsky_try:{pid}", tries)
        if tries < 3 and pid not in retry:
            retry.append(pid)
        elif tries >= 3:
            retry = [x for x in retry if x != pid]
        storage.kv_set(conn, "bsky_retry", json.dumps(retry))
        telegram.notify(f"⚠️ Bluesky: postarea nu a putut fi publicată ({str(e)[:200]}). Reîncerc la rularea următoare.")


def process_feedback(conn):
    if not config.TELEGRAM_BOT_TOKEN:
        return
    from bot import telegram
    try:
        offset = int(storage.kv_get(conn, "tg_offset", 0))
        events, new_offset = telegram.fetch_feedback(offset)
        log(f"Telegram: offset {offset} → {new_offset}, butoane: {events or 'niciunul'}")
        for action, pid in events:
            storage.update_post(conn, pid, status="posted" if action == "ok" else "rejected")
            if action == "ok":
                publish_bluesky(conn, pid)
        for pid in json.loads(storage.kv_get(conn, "bsky_retry", "[]")):
            publish_bluesky(conn, pid)
        storage.kv_set(conn, "tg_offset", new_offset)
        if events:
            log(f"Feedback Telegram: {len(events)} răspunsuri.")
    except Exception as e:
        log(f"Feedback Telegram indisponibil: {e}")


def _hour():
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo(config.TIMEZONE)).hour


def due_slot(conn, now=None):
    """Ora fixă de postare pentru care e momentul acum (sau None). Botul o pregătește cu câteva minute înainte."""
    now = now or _now_local()
    slots = config.POST_SLOTS_WEEKEND if now.weekday() >= 5 else config.POST_SLOTS_WEEKDAY
    for s in slots:
        hh, mm = (int(x) for x in s.strip().split(":"))
        at = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        mins = (now - at).total_seconds() / 60
        key = f"slot:{now.date().isoformat()}:{hh:02d}{mm:02d}"
        if f"{now.date().isoformat()} {hh:02d}:{mm:02d}" in config.SKIP_SLOTS:
            continue
        if -config.SLOT_LEAD_MIN <= mins <= config.SLOT_LATE_MIN and storage.kv_get(conn, key) is None:
            return f"{hh:02d}:{mm:02d}", key
    return None, None


def should_post_now(conn):
    """Decide dacă rularea programată de acum trebuie să facă o postare normală (doar la orele fixe)."""
    done = storage.posts_today(conn)
    if done >= config.MAX_POSTS_PER_DAY:
        return False, f"limita zilnică atinsă ({done}/{config.MAX_POSTS_PER_DAY})"
    slot, _ = due_slot(conn)
    if not slot:
        return False, "nu e ora unei postări programate"
    since_b = (time.time() - storage.last_post_time(conn, "breaking")) / 60
    if since_b < config.BREAKING_GAP_MIN:
        return False, f"breaking postat acum {since_b:.0f} min"
    return True, "ok"


def breaking_allowed(conn):
    if not config.BREAKING_ENABLED or config.PUBLISHER != "telegram":
        return False
    h = _hour()
    if not (config.BREAKING_HOURS[0] <= h < config.BREAKING_HOURS[1]):
        return False
    return storage.posts_today(conn, "breaking") < config.BREAKING_MAX_PER_DAY


def run_post(conn, args, **kw):
    if getattr(args, "force", False) and not args.dry_run:
        kw.setdefault("extra", True)      # postările cerute în plus nu ocupă orele programate
    try:
        return make_post(conn, args.dry_run, video_sample=args.video_sample, **kw)
    except Exception as e:
        if config.PUBLISHER == "telegram" and not args.dry_run:
            from bot import telegram
            telegram.notify(f"⚠️ Botul a dat eroare: {e}")
        raise


# ------------------------------------------------------------------ postări speciale programate
CALENDAR_DATE = "2026-12-22"          # calendarul 2027 (F1 + MotoGP), o singură dată


def _now_local():
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo(config.TIMEZONE))


def _special_sent(conn, key):
    return storage.kv_get(conn, f"special:{key}") is not None


def _special_done(conn, key):
    storage.kv_set(conn, f"special:{key}", int(time.time()))


def run_specials(conn):
    """Calendarul (o dată), „Săptămâna cursei” (luni, înaintea fiecărei etape), „Cum funcționează” (duminica).
    Sunt în plus față de cele 5 postări zilnice. Cel mult una pe rulare."""
    from pathlib import Path
    from bot import telegram
    now = _now_local()
    today = now.date()
    # 00) Raportul de seară al verificării (un rând), după 21:30
    if (now.hour, now.minute) >= (21, 30) and not _special_sent(conn, f"daystat-sent:{today}"):
        _special_done(conn, f"daystat-sent:{today}")
        d = _kv_json(conn, f"daystat:{today}")
        if d:
            telegram.notify(f"📊 Azi: {d.get('posted', 0)} postări trimise · {d.get('fixed', 0)} corectate automat · "
                            f"{d.get('safe', 0)} în varianta prudentă · {d.get('rejected', 0)} știri respinse · "
                            f"{d.get('reserve', 0)} rezerve folosite · {d.get('empty', 0)} locuri goale")
    # 0) Briefing-ul de dimineață, între 08:00 și 11:00
    if config.BRIEFING_ENABLED and config.BRIEFING_FROM <= now.hour < 11 \
            and not _special_sent(conn, f"briefing:{today}"):
        _special_done(conn, f"briefing:{today}")
        try:
            if send_briefing(conn):
                return True
        except Exception as e:
            log(f"Briefing nereușit: {e}")
            telegram.notify(f"⚠️ Briefing-ul de dimineață nu a putut fi făcut: {str(e)[:200]}")
    # 1) Calendarul 2027
    if today.isoformat() >= CALENDAR_DATE and now.hour >= 9 and not _special_sent(conn, "calendar2027"):
        from bot import calendar_post, calendar_video
        out = Path("output") / "calendar"
        for series in ("F1", "MOTOGP"):
            files, cap = calendar_post.calendar_post(series, out)
            telegram.notify(f"🗓️ CALENDAR {series} 2027 – carusel pentru Instagram:")
            telegram.send_album(files, cap)
            p = out / f"calendar_{series.lower()}.mp4"
            info = calendar_video.make_calendar_video(series, p, seed=random.randint(0, 10**6))
            _send_video_only(p, f"🎬 REEL – calendarul {series} 2027 (YouTube Shorts + Instagram Reels)", info)
            telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": writer.cap_hashtags(cap)})
            from bot import channel
            channel.publish_album(files, cap)
            storage.add_post(conn, series=series, headline=f"{series} 2027 calendar", topic_key="calendar 2027",
                             links=[], bg_type="none", n_slides=len(files), status="sent", format="both",
                             kind="special")
        _special_done(conn, "calendar2027")
        log("Calendarul 2027 trimis.")
        return True
    # 2) Săptămâna cursei: luni (de la 10:00), pentru etapele din săptămâna respectivă
    if now.weekday() == 0 and now.hour >= 10:
        from bot import raceweek
        for series in ("F1", "MOTOGP"):
            r = raceweek.find_round(series, today)
            key = f"raceweek:{series}:{r['start']}" if r else None
            if r and not _special_sent(conn, key):
                files, cap = raceweek.raceweek_post(series, r, Path("output") / "raceweek",
                                                    seed=random.randint(0, 10**6))
                telegram.notify(f"🏁 SĂPTĂMÂNA CURSEI – {series} {r['gp']} – carusel pentru Instagram:")
                telegram.send_album(files, cap)
                send_static_reel(files, cap, series, f"săptămâna cursei {r['gp']}", cta="SAVE THE START TIMES")
                from bot import channel
                channel.publish_album(files, cap)
                storage.add_post(conn, series=series, headline=f"Race week {r['gp']}", topic_key=key, links=[],
                                 bg_type="photo", n_slides=len(files), status="sent", format="carousel",
                                 kind="special")
                _special_done(conn, key)
                log(f"Săptămâna cursei trimisă: {series} {r['gp']}.")
                return True
    # 3) „Cum funcționează”: duminica, de la 11:00
    week = now.strftime("%G-W%V")
    if now.weekday() == 6 and now.hour >= 11 and not _special_sent(conn, f"explainer:{week}"):
        i = int(storage.kv_get(conn, "explainer_next", 0) or 0)
        _special_done(conn, f"explainer:{week}")
        for k in range(3):                               # un subiect depășit sau o eroare: încearcă următorul
            try:
                produce_explainer(conn, i + k, test=False)
                storage.kv_set(conn, "explainer_next", i + k + 1)
                return True
            except Exception as e:
                log(f"Explainer {i + k} sărit: {e}")
        storage.kv_set(conn, "explainer_next", i + 3)
        return False
    import json as _json
    # 3a) Postări programate pe canalul de Telegram (data/channel_posts/*.json), de ex. linkul unui episod YouTube
    from bot import channel as _ch
    for f in sorted((config.ROOT / "data" / "channel_posts").glob("*.json")):
        cp = _json.load(open(f))
        key = f"channelpost:{cp['id']}"
        if now.replace(tzinfo=None).isoformat(timespec="minutes") >= cp["publish_at"] and not _special_sent(conn, key):
            _special_done(conn, key)
            if _ch.enabled():
                telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHANNEL_ID, "text": cp["text"]})
                if cp.get("notify"):
                    telegram.notify(cp["notify"])
                log(f"Postare programată pe canal: {cp['id']}")
            return True
    # 3a2) Amintiri programate pentru George (data/reminders/*.json): video + texte în chatul de postări
    for f in sorted((config.ROOT / "data" / "reminders").glob("*.json")):
        rm = _json.load(open(f))
        key = f"reminder:{rm['id']}"
        if now.replace(tzinfo=None).isoformat(timespec="minutes") >= rm["publish_at"] and not _special_sent(conn, key):
            _special_done(conn, key)
            import requests as _rq
            telegram.notify(rm["notify"])
            if rm.get("video_url"):
                try:
                    vb = _rq.get(rm["video_url"], timeout=180).content
                    telegram._api("sendVideo", data={"chat_id": config.TELEGRAM_CHAT_ID, "supports_streaming": "true",
                                                     "width": 1080, "height": 1920,
                                                     "caption": rm.get("video_caption", "")},
                                  files={"video": ("trailer.mp4", vb, "video/mp4")}, timeout=(60, 600))
                except Exception as e:
                    telegram.notify(f"⚠️ Videoclipul nu a putut fi trimis ({e}). Link: {rm['video_url']}")
            for tx in rm.get("texts", []):
                telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": tx,
                                                   "disable_web_page_preview": True})
            log(f"Amintire trimisă: {rm['id']}")
            return True
    # 3b) Seria EXPLAINED: fiecare episod la data și ora din fișierul lui (data/explained/*.json)
    for f in sorted((config.ROOT / "data" / "explained").glob("*.json")):
        ep = _json.load(open(f))
        at = ep.get("publish_at")
        key = f"explained:{ep['id']}"
        if at and now.replace(tzinfo=None).isoformat(timespec="minutes") >= at and not _special_sent(conn, key):
            _special_done(conn, key)
            if send_explained(conn, ep["id"]):
                return True
    # 4) Rezumatul săptămânii („5 stories you missed”): duminica, de la 18:00
    if now.weekday() == 6 and now.hour >= 18 and not _special_sent(conn, f"recap:{week}"):
        _special_done(conn, f"recap:{week}")
        if send_recap(conn):
            return True
    return False


def send_briefing(conn, test=False):
    """Briefing-ul de dimineață (08:00): Reel cu 4 știri de peste noapte. În plus față de cele 3 postări."""
    from bot import briefing, channel, telegram
    now = _now_local()
    since = (now - __import__("datetime").timedelta(days=1)).replace(hour=20, minute=0, second=0, microsecond=0)
    stories = briefing.pick(load_stories(conn), since.timestamp(), n=config.BRIEFING_STORIES + 4)
    items = briefing.write(stories, n=config.BRIEFING_STORIES) if len(stories) >= 3 else []
    if len(items) < 3:
        log(f"Briefing: doar {len(items)} știri adevărate peste noapte, sar peste.")
        return False
    out = Path("output") / f"briefing_{now:%Y%m%d}"
    files, p, info = briefing.build(items, out, now, seed=random.randint(0, 10**6))
    caption, yt_title, yt_desc, tiktok, sky = briefing.texts(items, now)
    from bot import video
    xtext = video.x_text(f"☕ Morning Briefing – {now:%d %b}", "\n".join(f"{briefing.NUM[i]} {it['title']}" for i, it in enumerate(items)),
                         sky["hashtags"] + ["#Motorsport"])
    post_id = None
    if not test:
        post_id = storage.add_post(conn, series="OTHER", headline=sky["headline"], topic_key=f"briefing {now:%Y-%m-%d}",
                                   links=[it["link"] for it in items], bg_type="generated", n_slides=len(files),
                                   status="draft", format="video", kind="briefing")
    if config.BUFFER_PUBLISH and not test:
        buffer_generic(conn, p, info, "☕ " + sky["headline"], caption, yt_title, yt_desc, tiktok,
                       first=sky["first_comment"], tags=["BRIEFING"], post_id=post_id, bsky_content=sky)
        channel.publish_video(p, caption, info)
        storage.update_post(conn, post_id, status="sent")
        log(f"Briefing trimis prin Buffer: {len(items)} știri.")
        return True
    telegram.notify(("🧪 TEST – " if test else "") + "☕ MORNING BRIEFING – postează-l acum, e cel de dimineață.")
    fid = telegram.send_video_post(p, info, yt_title, yt_desc, caption, post_id or 0, sky["headline"],
                                   items[0]["link"], tiktok=tiktok, xtext=xtext)
    telegram.notify("💬 Primul comentariu (pune-l și fixează-l cu pin imediat după ce publici):")
    telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": sky["first_comment"]})
    if not test:
        queue_bluesky(conn, post_id, fid, sky)
        channel.publish_video(p, caption, info)
        storage.update_post(conn, post_id, status="sent")
    log(f"Briefing trimis: {len(items)} știri.")
    return True


def send_recap(conn, test=False):
    import random
    from pathlib import Path
    from bot import channel, recap, telegram
    files, cap = recap.recap_post(conn, Path("output") / "recap", seed=random.randint(0, 10**6))
    if not files:
        log("Rezumat: prea puține știri săptămâna asta.")
        return False
    telegram.notify(("🧪 TEST – " if test else "") + "📋 REZUMATUL SĂPTĂMÂNII – carusel pentru Instagram (bun de salvat):")
    telegram.send_album(files, cap)
    send_static_reel(files, cap, "OTHER", "rezumatul săptămânii", test=test, cta="WHICH ONE WAS THE BIGGEST?")
    if not test:
        channel.publish_album(files, cap)
        storage.add_post(conn, series="OTHER", headline="Weekly recap", topic_key="recap", links=[],
                         bg_type="none", n_slides=len(files), status="sent", format="carousel", kind="special")
    log("Rezumatul săptămânii trimis.")
    return True


def cmd_bluesky_check(args):
    """Verifică doar autentificarea pe Bluesky (nu publică nimic)."""
    from bot import bluesky, telegram
    if not bluesky.enabled():
        telegram.notify("🦋 Bluesky: lipsește secretul BLUESKY_APP_PASSWORD în GitHub.")
        return
    try:
        _, did = bluesky._session()
        telegram.notify(f"🦋 Bluesky conectat: @{config.BLUESKY_HANDLE} ✅ Postările aprobate cu „✅ Am postat” "
                        f"vor pleca automat și acolo.")
        log(f"Bluesky OK: {did}")
    except Exception as e:
        telegram.notify(f"⚠️ Bluesky: autentificarea a eșuat ({str(e)[:200]}).")
        raise


def cmd_tg_debug(args):
    """Diagnostic butoane: webhook, offset, ce actualizări așteaptă la Telegram (fără să le confirme)."""
    from bot import telegram
    conn = storage.connect()
    wh = telegram._api("getWebhookInfo")
    log(f"Webhook: url={'DA' if wh.get('url') else 'nu'} pending={wh.get('pending_update_count')} "
        f"allowed={wh.get('allowed_updates')} last_error={wh.get('last_error_message')}")
    off = int(storage.kv_get(conn, "tg_offset", 0))
    log(f"tg_offset salvat: {off}")
    ups = telegram._api("getUpdates", data={"offset": -20, "timeout": 0})
    for u in ups:
        cq = u.get("callback_query") or {}
        kind = [k for k in u if k != "update_id"]
        log(f"  update {u['update_id']} {kind} data={cq.get('data')} chat={(cq.get('message') or u.get('message') or {}).get('chat', {}).get('title')}")
    log(f"Total văzute: {len(ups)}")
    import time
    end = time.time() + 300
    telegram.notify("🔧 Test butoane: apasă acum „✅ Am postat” sub postarea cu Marquez (ascult 5 minute).")
    while time.time() < end:
        ups = telegram._api("getUpdates", data={"timeout": 40, "allowed_updates": json.dumps(["callback_query", "message"])},
                            timeout=(15, 60))
        for u in ups:
            cq = u.get("callback_query") or {}
            log(f"  NOU {u['update_id']} {[k for k in u if k != 'update_id']} data={cq.get('data')}")
        if any(u.get("callback_query") for u in ups):
            telegram.notify("🔧 Apăsarea a ajuns la bot ✅")
            break


def cmd_bluesky_bio(args):
    from bot import bluesky, telegram
    desc = bluesky.add_bio_line("𝕏 X: @MSportNewsIntl")
    telegram.notify("🦋 Descrierea Bluesky actualizată:\n\n" + desc)
    try:   # și descrierea canalului de Telegram (botul e admin)
        cur = telegram._api("getChat", data={"chat_id": config.TELEGRAM_CHANNEL_ID}).get("description", "")
        if "MSportNewsIntl" not in cur:
            new = (cur.rstrip() + "\n𝕏 X: @MSportNewsIntl").strip()
            if len(new) <= 255:
                telegram._api("setChatDescription", data={"chat_id": config.TELEGRAM_CHANNEL_ID, "description": new})
                telegram.notify("📣 Descrierea canalului Telegram actualizată:\n\n" + new)
            else:
                telegram.notify(f"📣 Descrierea canalului ar depăși 255 de caractere ({len(new)}).")
    except Exception as e:
        telegram.notify(f"📣 Descrierea canalului nu s-a putut schimba: {e}")


def cmd_bluesky_banner(args):
    from bot import bluesky, telegram
    name = bluesky.set_banner("assets/branding/banner_bluesky.jpg")
    telegram.notify(f"🦋 Coperta Bluesky a fost pusă pe profilul {name or config.BLUESKY_HANDLE}.")


def cmd_run(args):
    conn = storage.connect()
    if not args.dry_run and not args.video_sample:     # testele nu ating butoanele/istoricul
        process_feedback(conn)
        process_buffer_due(conn)
    if args.dry_run or args.force or args.video_sample:
        res = run_post(conn, args)
        if res and args.force and not args.dry_run and not args.video_sample:
            slot, key = due_slot(conn)
            if key:                                   # postarea forțată ține locul orei fixe apropiate:
                storage.kv_set(conn, key, 1)          # altfel ar ieși două postări la 10 minute (31 dec)
                log(f"Postarea forțată ține locul orei {slot}.")
        return
    stories = None
    # 0) Postări speciale programate (calendar, săptămâna cursei, „Cum funcționează”)
    try:
        if run_specials(conn):
            return
    except Exception as e:
        log(f"Postare specială eșuată: {e}")
    # 1) Radar breaking news (la fiecare rulare)
    if breaking_allowed(conn):
        from bot import breaking
        stories = load_stories(conn)
        story, why = breaking.detect(conn, stories)
        log(f"Breaking: {why if story is None else 'DA – ' + story.main.title + ' (' + why[:100] + ')'}")
        if story is not None:
            run_post(conn, args, breaking_story=story)
            return
    # 1b) Launch tracker 2027: o echipă și-a anunțat oficial data lansării? (până la sfârșitul lui februarie)
    if config.LAUNCH_TRACKER and _now_local().date().isoformat() <= "2027-02-28":
        try:
            from bot import launches
            stories = stories if stories is not None else load_stories(conn)
            for st in stories:
                hit = launches.check_story(conn, st)
                if hit:
                    send_launch_tracker(conn, hit[0], hit[1])
                    return
        except Exception as e:
            log(f"Launch tracker: {e}")
    # 1c) Grila 2027: s-a confirmat oficial un pilot nou la o echipă? → grila actualizată
    if config.LINEUP_TRACKER and _now_local().date().isoformat() <= "2027-11-30":
        try:
            from bot import lineups
            stories = stories if stories is not None else load_stories(conn)
            for st in stories:
                hit = lineups.check_story(conn, st)
                if hit:
                    series, team, rin, rout = hit
                    send_lineup(conn, series, change=(team, rin, rout))
                    return
        except Exception as e:
            log(f"Grila 2027: {e}")
    # 2) Postarea normală, dacă e momentul
    ok, why = should_post_now(conn)
    if not ok:
        log(f"Nu postez acum: {why}.")
        return
    slot, key = due_slot(conn)
    global CURRENT_SLOT
    CURRENT_SLOT = slot                               # Buffer programează postarea exact la ora fixă
    storage.kv_set(conn, key, 1)                      # o singură postare pentru fiecare oră fixă
    try:
        folder = run_post(conn, args, stories=stories)
    except Exception:
        conn.execute("DELETE FROM kv WHERE k=?", (key,))   # a eșuat: ora rămâne liberă, reîncearcă la rularea următoare
        conn.commit()
        raise
    if not folder and not args.dry_run:
        # nicio știre bună acum: ora rămâne liberă, botul mai încearcă la fiecare rulare până la ora fixă
        hh, mm = (int(x) for x in slot.split(":"))
        now = _now_local()
        if (now.hour * 60 + now.minute) < hh * 60 + mm + config.SLOT_LATE_MIN - 10:
            conn.execute("DELETE FROM kv WHERE k=?", (key,))
            conn.commit()
        if not storage.kv_get(conn, f"skipnote:{key}"):
            storage.kv_set(conn, f"skipnote:{key}", 1)
            from bot import telegram
            telegram.notify(f"ℹ️ Pentru postarea de {slot} încă n-am găsit o știre reală și nouă (doar recapitulări "
                            f"sau subiecte deja postate). Mai caut până la ora fixă. Motiv: {LAST_SKIP_REASON[:180]}")
    if folder and not args.dry_run and config.PUBLISHER == "telegram" and not config.BUFFER_PUBLISH:
        from bot import telegram
        telegram.notify(f"🕒 Publică postarea de mai sus la {slot} (ora recomandată pentru Reels).")


def cmd_calendar(args):
    """Calendarul sezonului (F1 / MotoGP): carusel + Reel, trimise pe Telegram."""
    from pathlib import Path
    from bot import calendar_post, calendar_video, telegram
    out = Path("output") / "calendar"
    for series in args.series:
        files, cap = calendar_post.calendar_post(series, out)
        telegram.notify(f"🗓️ CARUSEL – calendarul {series} 2027 (doar pentru Instagram):")
        telegram.send_album(files, cap)
        log(f"Calendar {series} (carusel) trimis.")
        if args.reel:
            p = out / f"calendar_{series.lower()}.mp4"
            info = calendar_video.make_calendar_video(series, p, seed=random.randint(0, 10**6))
            _send_video_only(p, f"🎬 REEL – calendarul {series} 2027 ({info['duration']}s)", info)
            telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": writer.cap_hashtags(cap)})
            log(f"Calendar {series} (Reel) trimis.")


def send_explained(conn, eid, test=False):
    """Episod din seria video EXPLAINED: Reel + descriere + titlu YouTube + primul comentariu."""
    import random
    from pathlib import Path
    from bot import channel, explained_video as ev, telegram
    ep = ev.load(eid)
    out = Path("output") / "explained"
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"{eid}.mp4"
    info = ev.make_video(eid, p, seed=random.randint(0, 10**6))
    cap, yt_title, yt_desc = ev.texts(ep)
    cap = writer.cap_hashtags(cap)
    _send_video_only(p, ("🧪 TEST – " if test else "") + f"🎬 EXPLAINED – {ep['title']} ({info['duration']}s) "
                     "– YouTube Shorts + Instagram Reels", info)
    telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": yt_title})
    telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": yt_desc})
    telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": cap})
    fc = writer.first_comment({"poll": ep["poll"]})
    telegram.notify("💬 Primul comentariu (pune-l imediat după ce publici):")
    telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": fc})
    if not test:
        channel.publish_video(p, cap, info)
        storage.add_post(conn, series=ep["series"], headline=f"{ep['title']} explained", topic_key=f"explained {eid}",
                         links=[], bg_type="none", n_slides=0, status="sent", format="video", kind="special")
    log(f"Explained {eid} trimis.")
    return True


def cmd_explained(args):
    conn = storage.connect()
    send_explained(conn, args.id, test=args.test)


def cmd_buffer_check(args):
    """Verifică legătura cu Buffer: organizația, canalele conectate și câmpurile acceptate de API."""
    import json as _json
    from bot import buffer
    if not buffer.enabled():
        log("BUFFER_API_KEY lipsește (GitHub → Settings → Secrets → Actions).")
        return
    org = buffer.organization_id()
    log(f"Organizație: {org}")
    from bot import ytcomment
    if ytcomment.enabled():
        try:
            log(f"YouTube (comentarii): conectat la canalul „{ytcomment.my_channel()}”")
        except Exception as e:
            log(f"YouTube (comentarii): EROARE {e}")
    else:
        log("YouTube (comentarii): lipsesc secretele YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN")
    for c in buffer.channels(org):
        log(f"Canal: {c}")
    log("Introspecție:\n" + buffer.introspect())
    ids = ["6b3789937dc5efb2732cc98b", "6b37899457624d7ef7b13b24", "6b37899485d68a419c277656", "6b378994bb0f54f22d618a8c"]
    ids += [i for d in json.loads(storage.kv_get(storage.connect(), "buffer_log", "[]")) for i in d.get("ids", {}).values()]
    for i in ids[-12:]:
        try:
            p = buffer.gql("query($i: PostId!) { post(input: {id: $i}) { id status channelService dueAt sentAt "
                           "schedulingType notificationStatus externalLink error { message } } }", {"i": i})
            log(f"POST {i}: {p}")
        except Exception as e:
            log(f"POST {i}: EROARE {e}")


def cmd_buffer_test(args):
    """Ciornă de test în Buffer pe cele 3 canale, cu un clip Spa: nu se publică nimic."""
    import requests as _rq
    from bot import buffer
    import tempfile as _tf
    p = Path(_tf.mkdtemp()) / "spa_1966_test.mp4"
    p.write_bytes(_rq.get("https://github.com/RedBullG/motorsport-bot/releases/download/reserve-clips/spa_1966.mp4",
                          timeout=120).content)
    texts = {"yt_title": "TEST – Spa 1966 (ciornă, ștergeți)", "yt_desc": "TEST – ciornă creată de bot, nu se publică.",
             "ig_caption": "TEST – ciornă creată de bot, nu se publică.", "tiktok": "TEST – ciornă, nu se publică."}
    import datetime as _d
    ids, errors, when = buffer.schedule(p, texts, when=_d.datetime(2027, 1, 20, 12, 0, tzinfo=_d.timezone.utc),
                                        draft=True)
    log(f"Buffer test: create {ids} · erori {errors}")


def cmd_reserve_test(args):
    """Trimite în grupul de test următorul clip de rezervă, exact cum ar pleca la nevoie."""
    from bot import reserve
    conn = storage.connect()
    today = _now_local().date()
    clip = reserve.next_clip(conn, today)
    log(f"Rezervă: {clip and clip['id']} · în stoc: {reserve.stock(conn, today)}")
    if clip:
        reserve.send(conn, clip, today, test=True)


def cmd_yearend(args):
    """Reel de final de an („The best moments of 2026 weren't about trophies”)."""
    from bot import telegram, yearend
    out = Path("output") / "yearend"
    out.mkdir(parents=True, exist_ok=True)
    p = out / "best_moments_2026.mp4"
    info = yearend.make(p)
    if args.render_only:
        log(f"Randat: {p} {info}")
        return
    caption, yt_title, yt_desc, tiktok, xtext, first = yearend.texts(info)
    info.update({"width": 1080, "height": 1920})
    telegram.notify(("🧪 TEST – " if args.test else "") + "🎆 REEL DE FINAL DE AN – „The best moments of 2026 "
                    "weren't about trophies” (format nou, cu titlul fix sus). Propunere: 31 decembrie, 18:30.")
    telegram.send_video_post(p, info, yt_title, yt_desc, caption, 0, "Best moments of 2026", "", tiktok=tiktok,
                             xtext=xtext)
    telegram.notify("💬 Primul comentariu (pune-l și fixează-l cu pin):")
    telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": first})


def cmd_newyear(args):
    """Reel de început de an („Happy New Year! 2027 starts now”) -> ciorne în Buffer pentru aprobare."""
    from datetime import timedelta, timezone
    from bot import newyear
    out = Path("output") / "newyear"
    out.mkdir(parents=True, exist_ok=True)
    p = out / "happy_new_year_2027.mp4"
    info = newyear.make(p)
    info.update({"width": 1080, "height": 1920})
    caption, yt_title, yt_desc, tiktok, xtext, first = newyear.texts(info)
    now = _now_local()
    hh, mm = (int(x) for x in (args.at or "17:00").split(":"))
    at = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    at = max(at, now + timedelta(minutes=config.BUFFER_MIN_VETO))
    buffer_generic(storage.connect(), p, info, "🎆 Happy New Year! 2027 starts now (special de început de an)",
                   caption, yt_title, yt_desc, tiktok, first=first, tags=("SPECIAL",), when=at.astimezone(timezone.utc))


def cmd_briefing(args):
    send_briefing(storage.connect(), test=args.test)


def cmd_raceweek(args):
    """Postarea „Săptămâna cursei”. Cu --test: prima etapă din fiecare campionat, ca exemplu."""
    from pathlib import Path
    from bot import calendar_post, raceweek, telegram
    for series in ("F1", "MOTOGP"):
        r = calendar_post.load(series)["rounds"][0] if args.test else raceweek.find_round(series)
        if not r:
            continue
        files, cap = raceweek.raceweek_post(series, r, Path("output") / "raceweek")
        telegram.notify(f"🏁 CARUSEL – săptămâna cursei: {series} {r['gp']}:")
        telegram.send_album(files, cap)
        log(f"Race week {series} {r['gp']} trimis.")


def produce_explainer(conn, topic=None, test=True):
    """„Cum funcționează”: video scris doar din Wikipedia. test=True -> grupul de teste, fără istoric."""
    from bot import explainer, telegram, video
    story, full, extra = explainer.make_story(topic)
    content = writer.write_post(story, full, extra=extra)
    if content.get("headline", "").strip().upper() == "SKIP":
        raise RuntimeError("subiect depășit (nu mai e valabil azi) – trec la următorul")
    content["tag"] = "EXPLAINED"
    log(f"Explainer: {content['headline']}")
    accent = render.accent_for(content)
    seed = random.randint(0, 10**9)
    bg, bg_type, credit, bg_id = backgrounds.pick_background(content["series"], accent, content, seed, [])
    content["photo_credit"] = credit
    folder = config.OUTPUT_DIR / f"explainer_{seed % 1000:03d}"
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / "explainer.mp4"
    info = video.make_video(content, bg, accent, p, with_voice=False, seed=seed, fmt="v2",
                            fx=["build", "count", "bigword", "focus"])
    yt_title, yt_desc = video.youtube_texts(content, story)
    caption = writer.build_caption(content, story)
    if test:
        telegram.notify("🧪 TEST G – „Cum funcționează” (doar din Wikipedia):")
        _send_video_only(p, f"G – {content['headline']} ({info['duration']}s)", info)
        telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": yt_title})
        telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": writer.cap_hashtags(caption)})
        return
    post_id = storage.add_post(conn, series=content["series"], headline=content["headline"],
                               topic_key=story.main.title, links=[story.main.link], bg_type=bg_type, n_slides=0,
                               status="generated", format="video", kind="special")
    telegram.notify("📚 CUM FUNCȚIONEAZĂ – postarea de duminică:")
    fid = telegram.send_video_post(p, info, yt_title, yt_desc, caption, post_id, content["headline"],
                                   story.main.link, tiktok=video.tiktok_text(content), xtext=video.x_post_text(content))
    queue_bluesky(conn, post_id, fid, content)
    from bot import channel
    channel.publish_video(p, caption, info)
    storage.update_post(conn, post_id, status="sent")
    log("Explainer trimis.")


def cmd_explainer(args):
    """Test G: un videoclip „Cum funcționează”, în grupul de teste."""
    produce_explainer(None, args.topic, test=True)


def send_launch_tracker(conn, series, new_team=None, test=False):
    from pathlib import Path
    from bot import launches, telegram
    files, cap = launches.tracker_post(series, Path("output") / "launches", conn, new_team)
    telegram.notify(("🧪 TEST – " if test else "") + f"🗓️ LAUNCH TRACKER {series} 2027" +
                    (f" – NOU: {new_team}" if new_team else "") + " (postare pentru Instagram):")
    telegram.send_album(files, cap)
    send_static_reel(files, cap, series, f"trackerul de lansări {series}", test=test)
    if not test:
        from bot import channel
        channel.publish_album(files, cap)
    if not test and conn is not None:
        storage.add_post(conn, series=series, headline=f"{series} launch tracker" + (f" – {new_team}" if new_team else ""),
                         topic_key="launch tracker 2027", links=[], bg_type="none", n_slides=1, status="sent",
                         format="carousel", kind="special")
    log(f"Launch tracker {series} trimis" + (f" (nou: {new_team})" if new_team else "") + ".")


def cmd_launches(args):
    """Test: trackerul de lansări (F1 + MotoGP) în grupul de teste. Cu --live SERIE --team ECHIPA: postare reală."""
    if getattr(args, "live", None):
        send_launch_tracker(storage.connect(), args.live, args.team or None)
        return
    send_launch_tracker(None, "F1", "Ferrari", test=True)
    send_launch_tracker(None, "MOTOGP", None, test=True)


def send_lineup(conn, series, test=False, change=None):
    from pathlib import Path
    from bot import lineups, telegram
    files, cap = lineups.lineup_post(series, Path("output") / "grid", conn, change)
    telegram.notify(("🧪 TEST – " if test else "") + f"🏁 GRILA {series} 2027" +
                    (f" – OFICIAL: {change[1]} → {change[0]}" if change else "") + " (postare pentru Instagram):")
    telegram.send_album(files, cap)
    send_static_reel(files, cap, series, f"grila {series} 2027", test=test)
    if not test:
        from bot import channel
        channel.publish_album(files, cap)
    if not test and conn is not None:
        storage.add_post(conn, series=series, headline=f"{series} 2027 grid", topic_key="grid 2027", links=[],
                         bg_type="none", n_slides=1, status="sent", format="carousel", kind="special")
    log(f"Grila {series} 2027 trimisă.")


def cmd_longform_sample(args):
    """Test: exemplu din videoclipul LUNG (16:9, cu voce) + 3 variante de voce + coperta, în grupul de teste."""
    from pathlib import Path
    from bot import longform, telegram
    out = Path("output") / "longform"
    out.mkdir(parents=True, exist_ok=True)
    telegram.notify("🧪 TEST – VIDEO LUNG pentru YouTube (16:9, cu voce). Mai jos: 3 voci de ales, coperta și un "
                    "exemplu de ~70 s din episodul Dakar 2027 (episodul întreg ar avea ~5 minute).")
    names = {"en_US-ryan-high": "Vocea 1 – bărbat, engleză americană", "en_GB-alan-medium":
             "Vocea 2 – bărbat, engleză britanică", "en_US-lessac-high": "Vocea 3 – femeie, engleză americană"}
    for v, mp3 in longform.voice_samples(out / "voices"):
        with open(mp3, "rb") as fh:
            telegram._api("sendAudio", data={"chat_id": config.TELEGRAM_CHAT_ID, "title": names.get(v, v),
                                             "performer": "Motorsport News", "caption": names.get(v, v)},
                          files={"audio": (mp3.name, fh, "audio/mpeg")})
    th = longform.thumbnail(longform.json.load(open(config.ROOT / "data" / "explained" / "dakar_2027.json")),
                            out / "thumb.jpg")
    with open(th, "rb") as fh:
        telegram._api("sendPhoto", data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": "Coperta (thumbnail) YouTube"},
                      files={"photo": ("thumb.jpg", fh, "image/jpeg")})
    p = out / "sample.mp4"
    info = longform.make_sample(p, voice="en_US-ryan-high")
    with open(p, "rb") as fh:
        telegram._api("sendVideo", data={"chat_id": config.TELEGRAM_CHAT_ID, "supports_streaming": "true",
                                         "width": 1920, "height": 1080, "duration": int(info["duration"]),
                                         "caption": f"Exemplu video lung ({info['duration']}s), cu Vocea 1."},
                      files={"video": ("sample.mp4", fh, "video/mp4")})


def cmd_wow_sample(args):
    """Test: exemplul „WOW” pentru videoclipul lung (16:9, ~100 s), în grupul de teste."""
    from pathlib import Path
    from bot import telegram, wow_video
    out = Path("output") / "longform"
    out.mkdir(parents=True, exist_ok=True)
    p = out / "wow_sample.mp4"
    info = wow_video.make(p)
    mb = p.stat().st_size / 1e6
    log(f"WOW sample: {info['duration']}s, {mb:.1f} MB")
    telegram.notify("🧪 TEST – EXEMPLU „WOW” pentru videoclipul lung de pe YouTube (16:9): intro cu poveste, hartă 3D "
                    "cu relief, cifre animate, profilul etapelor, comparația 2026 și sunet lucrat. Vocea 1.")
    with open(p, "rb") as fh:
        telegram._api("sendVideo", data={"chat_id": config.TELEGRAM_CHAT_ID, "supports_streaming": "true",
                                         "width": 1920, "height": 1080, "duration": int(info["duration"]),
                                         "caption": f"Dakar 2027 – exemplu ({info['duration']:.0f} s, {mb:.0f} MB)"},
                      files={"video": ("dakar_2027_sample.mp4", fh, "video/mp4")})


def cmd_episode(args):
    """Episodul lung (YouTube 16:9): video întreg + previzualizare pentru Telegram + copertă + descriere."""
    import os
    from pathlib import Path
    from bot import episode, telegram
    show = os.environ.get("SHOW", "dakar")
    if show == "mc":
        from bot import episode_mc as episode
    elif show == "spa":
        from bot import episode_spa as episode
    elif show == "monza":
        from bot import episode_monza as episode
    out = Path("output") / "episode"
    out.mkdir(parents=True, exist_ok=True)
    fname = {"mc": "monte_carlo_2027_explained.mp4", "spa": "spa_circuit_stories.mp4",
             "monza": "monza_circuit_stories.mp4"}.get(show, "dakar_2027_explained.mp4")
    full, prev = out / fname, out / "preview_720p.mp4"
    import json as _json
    if args.cmd_part in ("all", "render"):
        info = episode.make(full, prev)
        th = episode.thumbnail(out / "thumbnail.jpg")
        desc = episode.description(info if show in ("mc", "spa", "monza") else
                                   info | {"credits": episode.json.load(open(episode.PH / "credits.json"))})
        info.pop("credits", None)
        (out / "description.txt").write_text(desc)
        _json.dump(info, open(out / "info.json", "w"))
        log(f"Episod: {info['duration']}s, {full.stat().st_size / 1e6:.0f} MB, preview {prev.stat().st_size / 1e6:.0f} MB")
        if args.cmd_part == "render":
            return
    if (out / "info.json").exists():
        info = _json.load(open(out / "info.json"))
    else:                                              # trimitere separată: durata din fișier
        import subprocess as _sp
        d = float(_sp.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(full)],
                          capture_output=True, text=True).stdout.strip())
        info = {"duration": d}
    if not prev.exists():
        kbps = int(38e6 * 8 / info["duration"] / 1000) - 130
        import subprocess as _sp
        _sp.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(full), "-vf", "scale=1280:720", "-c:v", "libx264",
                 "-preset", "veryfast", "-b:v", f"{kbps}k", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                 str(prev)], check=True)
    th = out / "thumbnail.jpg"
    desc = (out / "description.txt").read_text()
    url = os.environ.get("EPISODE_URL", "")
    if show in ("mc", "spa", "monza"):
        nm = {"spa": "Circuit Stories #1: Spa-Francorchamps", "monza": "Circuit Stories #2: Monza"}.get(
            show, "Monte Carlo 2027 Explained")
        telegram.notify(f"🎬 EPISOD COMPLET pentru YouTube – {nm} "
                        f"({int(info['duration']) // 60}:{int(info['duration']) % 60:02d}). Mai jos: previzualizare 720p, "
                        "coperta, titlul și descrierea." + (f"\n\n⬇️ Varianta 1080p (pentru YouTube): {url}" if url else ""))
        for part in _chunks("TITLU:\n" + episode.TITLE + "\n\nDESCRIERE:\n" + desc):
            telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "disable_web_page_preview": True,
                                               "text": part})
    else:
      telegram.notify("🎬 EPISOD COMPLET pentru YouTube – Dakar 2027 Explained "
                    f"({int(info['duration']) // 60}:{int(info['duration']) % 60:02d}). Mai jos: previzualizare 720p, "
                    "coperta și descrierea cu capitole." + (f"\n\n⬇️ Varianta întreagă 1080p (pentru YouTube): {url}" if url else ""))
    with open(prev, "rb") as fh:
        telegram._api("sendVideo", data={"chat_id": config.TELEGRAM_CHAT_ID, "supports_streaming": "true",
                                         "width": 1280, "height": 720, "duration": int(info["duration"]),
                                         "caption": "Previzualizare 720p (pentru YouTube folosește varianta 1080p)"},
                      files={"video": ("preview_720p.mp4", fh, "video/mp4")}, timeout=(600, 900))
    with open(th, "rb") as fh:
        telegram._api("sendPhoto", data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": "Coperta YouTube (1280x720)"},
                      files={"photo": ("thumbnail.jpg", fh, "image/jpeg")})



def _package_mc(out):
    """Pachetul Monte Carlo: trailer vertical + texte + subtitrări .srt (Monte Carlo și Dakar)."""
    import json as _json
    import os
    from bot import episode, episode_mc, telegram as T, trailer
    info = _json.load(open(out / "info.json"))
    full = out / "monte_carlo_2027_explained.mp4"
    tr = out / "trailer_vertical.mp4"
    ti = trailer.make(full, info, tr, cuts=[("o1", "title_end"), ("n4", "n4"), ("u1", "u2"), ("t3", "t3"),
                                           ("t6", "t6"), ("w1", "w1")],
                      title="MONTE CARLO 2027", topics="NEW ERA · ROUTE · TURINI · TEAMS")
    log(f"Trailer MC: {ti['duration']}s")
    texts = {k: t for _, k, t, _ in episode_mc.SCRIPT if k}
    srt_mc = trailer.srt(info, texts, out / "monte_carlo_2027_subtitles_en.srt")
    files = [srt_mc]
    dk = Path("output") / "dakar" / "info.json"
    if dk.exists():
        files.append(trailer.srt(_json.load(open(dk)), {k: t for _, k, t, _ in episode.SCRIPT if k},
                                 out / "dakar_2027_subtitles_en.srt"))
    url = os.environ.get("EPISODE_URL", "")
    chat = config.TELEGRAM_CHAT_ID

    def msg(text):
        T._api("sendMessage", data={"chat_id": chat, "disable_web_page_preview": True, "text": text})
    T.notify("📦 PACHETUL PENTRU 19 IANUARIE – Monte Carlo 2027 Explained (versiunea nouă: subtitrări, început "
             "la Col de Turini, zoom 3D la Power Stage, Hyundai, ecran final de 15 s).")
    msg("1️⃣ YOUTUBE – VIDEOCLIPUL LUNG (draft programat: marți 19 ianuarie)\n\n"
        f"⬇️ Fișierul 1080p: {url}\n\nSubtitrările sunt deja în imagine. Fișierul .srt de mai jos îl poți încărca "
        "și la Subtitles în YouTube Studio (ajută la căutare). Setări: Sports · engleză · Not made for kids · "
        "ecran final în ultimele 15 s · playlist „Explained”.")
    msg("TITLU:\n" + episode_mc.TITLE)
    msg("DESCRIERE:\n" + (out / "description.txt").read_text())
    msg("TAGURI:\nMonte Carlo Rally 2027, Rallye Monte-Carlo, WRC 2027, WRC new rules, Col de Turini, Power Stage, "
        "Toyota GR Celica, GR Yaris Rally1, Lancia Ypsilon Rally1, Elfyn Evans, Oliver Solberg, Kalle Rovanpera, "
        "Ott Tanak, Skoda Fabia RS Rally1, Project Rally One, Thierry Neuville, rally, WRC")
    msg("COMENTARIU FIXAT:\n\n🏆 Who wins Monte Carlo 2027?\n🔴 Evans · ⚪ Solberg · 🔵 Rovanperä · 🟢 Tänak · "
        "or a Lancia surprise?\n\n👇 Drop your pick!")
    for f in files:
        with open(f, "rb") as fh:
            T._api("sendDocument", data={"chat_id": chat, "caption": f"Subtitrări YouTube: {Path(f).name}"},
                   files={"document": (Path(f).name, fh, "application/x-subrip")})
    with open(tr, "rb") as fh:
        T._api("sendVideo", data={"chat_id": chat, "supports_streaming": "true", "width": 1080, "height": 1920,
                                  "duration": int(ti["duration"]),
                                  "caption": f"2️⃣ TRAILER VERTICAL ({ti['duration']:.0f} s) – Reels + Shorts, 19 ianuarie"},
               files={"video": ("monte_carlo_2027_trailer.mp4", fh, "video/mp4")}, timeout=(600, 900))
    msg("DESCRIERE INSTAGRAM:\n\n❄️ Monte Carlo opens a new era for the WRC\n\n🏔️ Col de Turini, 1,607 m: dry, wet, "
        "ice and snow in one stage\n🛣️ 18 stages, 345 km against the clock\n🔁 Lancia is back fighting for wins\n"
        "🏆 Evans, Solberg, Rovanperä, Tänak: who wins?\n\n▶️ Full episode on YouTube, link in bio\n\n"
        "#WRC #MonteCarlo #WRC2027 #RallyeMonteCarlo #rally")
    msg("TITLU YOUTUBE SHORT:\nMonte Carlo 2027: WRC's new era starts here ❄️ #shorts\n\nLeagă Shortul de "
        "videoclipul lung (Related video).")
    msg("3️⃣ CANAL TELEGRAM: trimite-mi linkul videoclipului programat și programez postarea automat, ca la Dakar.")


def _chunks(text, n=3900):
    """Împarte un text lung pe rânduri, în bucăți sub limita Telegram (4096)."""
    out, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > n and cur:
            out.append(cur)
            cur = ""
        cur += line + "\n"
    return out + ([cur] if cur.strip() else [])


def _package_spa(out):
    """Pachetul Circuit Stories #1 – Spa: trailer vertical + texte + subtitrări .srt."""
    import json as _json
    import os
    from bot import episode_spa, telegram as T, trailer
    info = _json.load(open(out / "info.json"))
    full = out / "spa_circuit_stories.mp4"
    tr = out / "trailer_vertical.mp4"
    ti = trailer.make(full, info, tr, cuts=[("o1", "title_end"), ("s2", "s2"), ("e3", "e3"), ("e4", "e5"),
                                           ("l4", "l4"), ("x2", "x2"), ("x8", "x8")],
                      title="SPA-FRANCORCHAMPS", topics="100 YEARS · EAU ROUGE · LEGENDS · STORMS")
    log(f"Trailer Spa: {ti['duration']}s")
    texts = {k: t for _, k, t, _ in episode_spa.SCRIPT if k}
    srt = trailer.srt(info, texts, out / "spa_circuit_stories_subtitles_en.srt")
    url = os.environ.get("EPISODE_URL", "")
    chat = config.TELEGRAM_CHAT_ID

    def msg(text):
        for part in _chunks(text):
            T._api("sendMessage", data={"chat_id": chat, "disable_web_page_preview": True, "text": part})
    T.notify("📦 PACHETUL – Circuit Stories #1: Spa-Francorchamps (propunere: marți 12 ianuarie, 07:15).")
    msg("1️⃣ YOUTUBE – VIDEOCLIPUL LUNG\n\n"
        f"⬇️ Fișierul 1080p: {url}\n\nSubtitrările sunt deja în imagine; fișierul .srt de mai jos îl poți încărca "
        "la Subtitles în YouTube Studio. Setări: Sports · engleză · Not made for kids · ecran final în ultimele "
        "15 s · playlist nou „Circuit Stories”.")
    msg("TITLU:\n" + episode_spa.TITLE)
    msg("DESCRIERE:\n" + (out / "description.txt").read_text())
    msg("TAGURI:\nSpa-Francorchamps, Spa history, Eau Rouge, Raidillon, Belgian Grand Prix, F1 history, "
        "Masta Kink, old Spa circuit, Jackie Stewart 1966, Michael Schumacher Spa, Ayrton Senna Spa, "
        "Spa 1998 crash, Belgian GP 2021, Hamilton Verstappen 2021, Jim Clark, Spa 24 Hours, F1 circuits, Circuit Stories, "
        "motorsport history, F1 documentary")
    msg("COMENTARIU FIXAT:\n\n🏁 Which circuit should we tell next?\n🇮🇹 Monza · 🇩🇪 Nordschleife · 🇲🇨 Monaco · "
        "🇬🇧 Silverstone · 🇮🇲 Isle of Man TT\n\n👇 Vote in the replies!")
    with open(srt, "rb") as fh:
        T._api("sendDocument", data={"chat_id": chat, "caption": f"Subtitrări YouTube: {Path(srt).name}"},
               files={"document": (Path(srt).name, fh, "application/x-subrip")})
    with open(tr, "rb") as fh:
        T._api("sendVideo", data={"chat_id": chat, "supports_streaming": "true", "width": 1080, "height": 1920,
                                  "duration": int(ti["duration"]),
                                  "caption": f"2️⃣ TRAILER VERTICAL ({ti['duration']:.0f} s) – Reels + Shorts"},
               files={"video": ("spa_circuit_stories_trailer.mp4", fh, "video/mp4")}, timeout=(600, 900))
    msg("DESCRIERE INSTAGRAM:\n\n🌲 Spa-Francorchamps: from 15 km of public roads to the most famous corner in the "
        "world\n\n🛣️ 1921: a triangle of roads through the Ardennes\n🌧️ 1966: the storm at the Masta Kink\n"
        "⛰️ Eau Rouge & Raidillon: a century of the most famous corner\n🏆 Schumacher 6 · Senna 5 · Hamilton 5\n"
        "⛈️ 1998, 2021 and the half points that stayed in the title fight\n\n"
        "▶️ Full episode on YouTube, link in bio\n\n#F1 #SpaFrancorchamps #EauRouge #BelgianGP #F1history")
    msg("TITLU YOUTUBE SHORT:\n100 years of Spa-Francorchamps in one minute 🌲 #shorts\n\nLeagă Shortul de videoclipul "
        "lung (Related video).")
    msg("3️⃣ CANAL TELEGRAM: trimite-mi linkul videoclipului programat și programez postarea automat.")


def _package_monza(out):
    """Pachetul Circuit Stories #2 – Monza: trailer vertical + texte + subtitrări .srt."""
    import json as _json
    import os
    from bot import episode_monza, telegram as T, trailer
    info = _json.load(open(out / "info.json"))
    full = out / "monza_circuit_stories.mp4"
    tr = out / "trailer_vertical.mp4"
    ti = trailer.make(full, info, tr, cuts=[("o1", "title_end"), ("b6", "b6"), ("w2", "w2"), ("n5", "n5"),
                                           ("m3", "m3"), ("g3", "g4"), ("t5", "t5")],
                      title="MONZA", topics="110 DAYS · THE BANKING · 0.01 SECONDS · THE TIFOSI")
    log(f"Trailer Monza: {ti['duration']}s")
    texts = {k: t for _, k, t, _ in episode_monza.SCRIPT if k}
    srt = trailer.srt(info, texts, out / "monza_circuit_stories_subtitles_en.srt")
    url = os.environ.get("EPISODE_URL", "")
    chat = config.TELEGRAM_CHAT_ID

    def msg(text):
        for part in _chunks(text):
            T._api("sendMessage", data={"chat_id": chat, "disable_web_page_preview": True, "text": part})
    T.notify("📦 PACHETUL – Circuit Stories #2: Monza (propunere: marți 9 februarie, 07:15).")
    msg("1️⃣ YOUTUBE – VIDEOCLIPUL LUNG\n\n"
        f"⬇️ Fișierul 1080p: {url}\n\nSubtitrările sunt deja în imagine; fișierul .srt de mai jos îl poți încărca "
        "la Subtitles în YouTube Studio. Setări: Sports · engleză · Not made for kids · ecran final în ultimele "
        "15 s · playlist „Circuit Stories”.")
    msg("TITLU:\n" + episode_monza.TITLE)
    msg("DESCRIERE:\n" + (out / "description.txt").read_text())
    msg("TAGURI:\nMonza, Monza history, Autodromo Nazionale Monza, Temple of Speed, Italian Grand Prix, Monza banking, "
        "Parabolica, F1 history, 1971 Italian GP, Peter Gethin, Race of Two Worlds, Monzanapolis, Ferrari Monza, "
        "tifosi, old Monza circuit, F1 circuits, Circuit Stories, motorsport history, F1 documentary")
    msg("COMENTARIU FIXAT:\n\n🏁 Which circuit should we tell next?\n🇩🇪 Nordschleife · 🇲🇨 Monaco · "
        "🇬🇧 Silverstone · 🇯🇵 Suzuka · 🇮🇲 Isle of Man TT\n\n👇 Vote in the replies!")
    with open(srt, "rb") as fh:
        T._api("sendDocument", data={"chat_id": chat, "caption": f"Subtitrări YouTube: {Path(srt).name}"},
               files={"document": (Path(srt).name, fh, "application/x-subrip")})
    with open(tr, "rb") as fh:
        T._api("sendVideo", data={"chat_id": chat, "supports_streaming": "true", "width": 1080, "height": 1920,
                                  "duration": int(ti["duration"]),
                                  "caption": f"2️⃣ TRAILER VERTICAL ({ti['duration']:.0f} s) – Reels + Shorts"},
               files={"video": ("monza_circuit_stories_trailer.mp4", fh, "video/mp4")}, timeout=(600, 900))
    msg("DESCRIERE INSTAGRAM:\n\n🇮🇹 Monza: built in 110 days, still the fastest track in F1\n\n"
        "🏗️ 1922: a road course + a banked oval, crossing on two levels\n🦁 WWII: zoo animals in the autodromo\n"
        "🌀 1955: the banking and the Parabolica\n⏱️ 1971: won by 0.01 seconds\n🔴 The tifosi and the podium over "
        "the track\n\n▶️ Full episode on YouTube, link in bio\n\n#F1 #Monza #ItalianGP #TempleOfSpeed #F1history")
    msg("TITLU YOUTUBE SHORT:\nMonza was built in just 110 days 🇮🇹 #shorts\n\nLeagă Shortul de videoclipul lung "
        "(Related video).")
    msg("3️⃣ CANAL TELEGRAM: trimite-mi linkul videoclipului programat și programez postarea automat.")


def cmd_episode_package(args):
    """Pachetul de postare pentru episod: trailer vertical + toate textele (YouTube, Instagram, Telegram)."""
    import os
    from pathlib import Path
    from bot import episode, telegram, trailer
    out = Path("output") / "episode"
    if os.environ.get("SHOW") == "mc":
        return _package_mc(out)
    if os.environ.get("SHOW") == "spa":
        return _package_spa(out)
    if os.environ.get("SHOW") == "monza":
        return _package_monza(out)
    full = out / "dakar_2027_explained.mp4"
    import json as _json
    if (out / "info.json").exists():                              # cronologia exactă a randării
        info = _json.load(open(out / "info.json"))
    else:
        info = episode.make(out / "unused.mp4", stills=[0.0])
    tr = out / "trailer_vertical.mp4"
    ti = trailer.make(full, info, tr)
    log(f"Trailer: {ti['duration']}s, {tr.stat().st_size / 1e6:.1f} MB")
    url = os.environ.get("EPISODE_URL", "")
    desc = (out / "description.txt").read_text()
    T = telegram
    T.notify("📦 PACHETUL PENTRU 6 IANUARIE – Dakar 2027 Explained. Totul e mai jos, în ordinea publicării. "
             "Pe 6 ianuarie la 12:00 vine separat și reminderul automat „3 DAYS TO GO”.")
    T._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "disable_web_page_preview": True, "text":
        "1️⃣ YOUTUBE – VIDEOCLIPUL LUNG (draft programat: miercuri 6 ianuarie, 18:00)\n\n"
        f"⬇️ Fișierul 1080p: {url}\n🖼️ Coperta: e în mesajul de mai sus din seara asta (sau în același release).\n\n"
        "Setări: Categorie Sports · Limba engleză · Not made for kids · Capitolele se fac singure din descriere · "
        "Ecran final (ultimele 10 s): Subscribe + un Short Dakar · Playlist nou: „Explained”."})
    T._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "disable_web_page_preview": True, "text":
        "TITLU:\nDakar 2027 Explained: Back to Africa | Route, Marathon, Machines & Favourites"})
    T._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "disable_web_page_preview": True,
                                "text": "DESCRIERE:\n" + desc})
    T._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "disable_web_page_preview": True, "text":
        "TAGURI:\nDakar 2027, Dakar Rally, Dakar 2027 explained, Dakar route, Dakar Morocco, Dakar Portugal, "
        "rally raid, Dakar marathon stage, Benavides, Brabec, Al-Attiyah, Fernando Alonso Dakar, Aston Martin "
        "Dreadnought, Sebastien Loeb, KTM, Honda HRC, Ford Raptor, W2RC, motorsport"})
    T._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "disable_web_page_preview": True, "text":
        "COMENTARIU FIXAT (îl pui tu după publicare și îl fixezi):\n\n"
        "🏍️ Bikes: Benavides again, or Brabec's revenge?\n🚗 Cars: Al-Attiyah with Ford, or Alonso with Aston "
        "Martin?\n\n👇 Drop your picks below!"})
    with open(tr, "rb") as fh:
        T._api("sendVideo", data={"chat_id": config.TELEGRAM_CHAT_ID, "supports_streaming": "true", "width": 1080,
                                  "height": 1920, "duration": int(ti["duration"]),
                                  "caption": f"2️⃣ TRAILER VERTICAL ({ti['duration']:.0f} s) – Instagram Reels + "
                                             "YouTube Shorts, tot pe 6 ianuarie, după ce e publicat videoclipul lung"},
               files={"video": ("dakar_2027_trailer.mp4", fh, "video/mp4")}, timeout=(600, 900))
    T._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "disable_web_page_preview": True, "text":
        "DESCRIERE INSTAGRAM (Reel):\n\n🏜️ The Dakar goes back to Africa for the first time in 20 years\n\n"
        "📍 Portugal → Morocco, 9–23 January\n🛣️ 7,824 km, 4,341 km against the clock\n🔧 Marathon stages: "
        "no mechanics at the refuge\n⏱️ Last year's bikes title: decided by 2 seconds\n\n▶️ Full episode on "
        "YouTube, link in bio\n\n#Dakar #Dakar2027 #DakarRally #RallyRaid #motorsport"})
    T._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "disable_web_page_preview": True, "text":
        "TITLU YOUTUBE SHORT (trailerul):\nDakar 2027 goes back to Africa 🏜️ #shorts\n\nÎn descrierea Shortului "
        "pune linkul videoclipului lung, iar în YouTube Studio leagă Shortul de el (Related video)."})
    T._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "disable_web_page_preview": True, "text":
        "3️⃣ CANAL TELEGRAM (după publicare; înlocuiește LINK cu adresa videoclipului de pe YouTube):\n\n"
        "🎬 NEW EPISODE: Dakar 2027 Explained\n\nThe route from Portugal to Morocco on a 3D map, the marathon "
        "stages, the machines, last year's 2-second finish and the favourites, including Fernando Alonso with "
        "Aston Martin.\n\n▶️ LINK\n\n#Dakar #Dakar2027"})


def cmd_voice_samples(args):
    """Test: aceeași frază cu vocea de acum și cu vocile Kokoro, cu pronunția corectată."""
    from pathlib import Path
    import subprocess as sp
    from bot import telegram, tts
    out = Path("output") / "voices"
    out.mkdir(parents=True, exist_ok=True)
    text = ("There is no GPS route to follow. Competitors navigate with a roadbook, and they must pass hidden "
            "waypoints along the way. In the bikes, Luciano Benavides won by two seconds. Now, Kalle Rovanperä and "
            "Ott Tänak are back, and the Power Stage climbs over the Col de Turini, at sixteen hundred and seven metres.")
    voices = [("en_US-ryan-high", "ACUM – vocea 1 (Piper), cu pronunția corectată"),
              ("kokoro:am_michael", "Kokoro A – bărbat, american (calm)"),
              ("kokoro:am_fenrir", "Kokoro B – bărbat, american (energic)"),
              ("kokoro:bm_george", "Kokoro C – bărbat, britanic"),
              ("kokoro:bm_lewis", "Kokoro D – bărbat, britanic (grav)"),
              ("kokoro:am_puck", "Kokoro E – bărbat, american (tânăr)")]
    telegram.notify("🎙️ TEST VOCI (încercarea 3) – același text, variante diferite. Spune-mi care îți place. "
                    "(Mostrele de la încercarea anterioară au ieșit toate cu vocea veche – le poți ignora.)")
    for v, label in voices:
        wav, mp3 = out / (v.replace(":", "_") + ".wav"), out / (v.replace(":", "_") + ".mp3")
        d = tts.kokoro_speak(text, wav, v.split(":")[1]) if v.startswith("kokoro:") else tts.speak(text, wav, v)
        if not d:
            log(f"Voce indisponibilă: {v}")
            continue
        sp.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "128k", str(mp3)], check=True)
        with open(mp3, "rb") as fh:
            telegram._api("sendAudio", data={"chat_id": config.TELEGRAM_CHAT_ID, "title": label,
                                             "performer": "Motorsport News", "caption": label},
                          files={"audio": (mp3.name, fh, "audio/mpeg")})


def cmd_static_reels(args):
    """Test: Reels din postările statice (tracker, grilă, rezumat) în grupul de teste."""
    conn = storage.connect()
    send_launch_tracker(conn, "F1", test=True)
    send_lineup(conn, "F1", test=True)
    send_recap(conn, test=True)


def cmd_grid(args):
    """Test: grila 2027 (F1 + MotoGP), o actualizare simulată și banda RUMOUR, în grupul de teste."""
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from PIL import Image
    from bot import backgrounds, lineups, render, telegram, video, writer
    send_lineup(None, "F1", test=True)
    send_lineup(None, "MOTOGP", test=True)
    # Simulare: cum arată postarea când o echipă confirmă un pilot (bază de date temporară, nu atinge istoricul)
    config.DB_PATH = Path(tempfile.mkdtemp()) / "sim.db"
    sim = storage.connect()
    real = writer.structured
    writer.structured = lambda *a, **k: {"found": True, "series": "MOTOGP", "team": "Trackhouse",
                                         "rider_in": "Exemplu Pilot", "rider_out": "TBA"}
    try:
        st = SimpleNamespace(main=SimpleNamespace(title="Trackhouse signs rider for 2027", summary="", link="sim"))
        hit = lineups.check_story(sim, st)
    finally:
        writer.structured = real
    if hit:
        telegram.notify("🧪 TEST – SIMULARE: așa vine grila când o echipă confirmă oficial un pilot (nume inventat):")
        send_lineup(sim, hit[0], test=True, change=hit[1:])
    c = {"series": "F1", "tag": "RUMOUR", "team": "ferrari", "headline": "Horner linked to Ferrari team principal role",
         "highlight": ["Horner"], "dek": "Exemplu de test – nu e o știre reală", "slides": [{"title": "x", "body": "y"}],
         "stat": {"value": "", "label": ""}, "question": "?", "hashtags": []}
    acc = render.accent_for(c)
    out = Path("output") / "grid"
    out.mkdir(parents=True, exist_ok=True)
    bg = backgrounds.generated_background("F1", acc, seed=2, size=(1080, 1350))
    render.cover(bg, c, acc, 3).save(out / "rumour_cover.jpg", quality=92)
    ch = video.chrome_layer(c, acc, "FORMULA 1")
    frame = Image.fromarray(ch[:, :, :3])
    base = backgrounds.generated_background("F1", acc, seed=3, size=(frame.width, frame.height)).convert("RGB")
    base.paste(frame, (0, 0), Image.fromarray(ch[:, :, 3]))
    base.save(out / "rumour_video.jpg", quality=92)
    telegram.notify("🧪 TEST – banda RUMOUR (apare automat la știrile marcate ca zvon):")
    telegram.send_album([out / "rumour_cover.jpg", out / "rumour_video.jpg"], "Copertă carusel + ecran din video (exemplu)")


def cmd_channel_hello(args):
    """Primul conținut din canalul public: bun venit + calendarele 2027."""
    from pathlib import Path
    from bot import calendar_post, channel, telegram
    if not channel.enabled():
        log("Canalul nu e configurat.")
        return
    telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHANNEL_ID, "disable_web_page_preview": True, "text":
        "🏁 Welcome to Motorsport News!\n\n"
        "F1, MotoGP, WEC, WRC, Dakar & more: breaking news, videos, carousels, race-week start times "
        "and the 2027 calendars, all in one place.\n\n"
        "🔔 Turn on notifications so you never miss a story.\n\n"
        f"📸 Instagram: {config.INSTAGRAM_URL}\n▶️ YouTube: {config.YOUTUBE_URL}\n🎵 TikTok: {config.TIKTOK_URL}\n\n"
        "🇷🇴 Bine ai venit! Știri F1, MotoGP, WEC, WRC, Dakar și nu numai, imediat ce apar."})
    out = Path("output") / "calendar"
    for series in ("F1", "MOTOGP"):
        files, cap = calendar_post.calendar_post(series, out)
        channel.publish_album(files, cap)
    log("Canal: mesajul de bun venit și calendarele publicate.")


def cmd_caption_sample(args):
    """Test: descrierile noi (cu emoji la început de rând) pentru 3 știri reale de azi, în grupul de teste."""
    from bot import telegram
    conn = storage.connect()
    stories = load_stories(conn)
    telegram.notify("🧪 TEST – descrierile noi pentru postări (emoji doar la început de rând):")
    sent = 0
    for st in stories:
        if sent >= 3:
            break
        try:
            full = {}
            for a in st.articles[:2]:
                txt, _, _ = sources.fetch_article(a.link)
                if txt:
                    full[a.link] = txt
            content = writer.write_post(st, full)
        except Exception as e:
            log(f"  sar peste „{st.main.title[:60]}”: {e}")
            continue
        cap = writer.build_caption(content, st)
        print("=== CAPTION ===\n" + cap + "\n=== END ===")
        telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": cap[:4096],
                                           "disable_web_page_preview": True})
        sent += 1


def cmd_engage_test(args):
    """Test: toate noutățile pentru engagement, pe o știre reală (descriere, prim comentariu, Story, finalul
    videoclipului) + rezumatul săptămânii, în grupul de teste."""
    import random, tempfile
    from pathlib import Path
    import numpy as np
    from PIL import Image
    from bot import backgrounds, telegram, video
    conn = storage.connect()
    stories = load_stories(conn)
    content, st = None, None
    for s in stories[:6]:
        try:
            full = {}
            for a in s.articles[:2]:
                txt, _, _ = sources.fetch_article(a.link)
                if txt:
                    full[a.link] = txt
            content, st = writer.write_post(s, full), s
            break
        except Exception as e:
            log(f"  sar peste: {e}")
    if content:
        accent = render.accent_for(content)
        folder = Path(tempfile.mkdtemp())
        bg, *_ = backgrounds.pick_background(content["series"], accent, content, random.randint(0, 10**6), [])
        telegram.notify("🧪 TEST engagement – 1) descrierea nouă (întrebarea primul lucru):")
        cap = writer.build_caption(content, st)
        print("=== CAPTION ===\n" + cap + "\n=== END ===")
        telegram._api("sendMessage", data={"chat_id": config.TELEGRAM_CHAT_ID, "text": writer.cap_hashtags(cap)})
        telegram.notify("🧪 2) primul comentariu + 3) Story-ul zilei:")
        send_engagement_extras(conn, content, bg, accent, folder, test=True)
        sc = video.build_scenes_v2(content)
        end = [x for x in sc if x["kind"] == "end"][0]
        layers = [video.chrome_layer(content, accent, config.SERIES_STYLE[content["series"]]["label"]),
                  video.scene_layer(end, content, accent), video.follow_layer(accent)]
        base = np.asarray(video.render_fit(bg, video.VW, video.VH).convert("RGB")).astype(np.float32) * 0.4
        for L in layers:
            a = L[:, :, 3:4] / 255.0
            base = base * (1 - a) + L[:, :, :3] * a
        p = folder / "end.jpg"
        Image.fromarray(base.astype(np.uint8)).save(p, quality=90)
        telegram.notify("🧪 4) ultimul cadru din videoclip (întrebarea + motivul de follow):")
        with open(p, "rb") as fh:
            telegram._api("sendPhoto", data={"chat_id": config.TELEGRAM_CHAT_ID}, files={"photo": ("end.jpg", fh)})
    send_recap(conn, test=True)


def cmd_redo(args):
    """Refă o postare (aceeași știre, text și video noi) și o trimite în locul celei vechi."""
    import json as _json
    from urllib.parse import urlparse
    from bot.sources import Article, Story
    conn = storage.connect()
    row = conn.execute("SELECT * FROM posts WHERE id=?", (args.post_id,)).fetchone()
    if not row:
        log(f"Nu există postarea {args.post_id}.")
        return
    links = _json.loads(row["links"] or "[]")
    arts = [Article(title=row["topic_key"] or row["headline"], summary=row["topic_key"] or row["headline"], link=l,
                    source=urlparse(l).netloc.replace("www.", ""), series=row["series"], published=time.time())
            for l in links[:3]]
    if not arts:
        log("Postarea nu are linkuri către sursă.")
        return
    from bot import telegram
    telegram.notify(f"🔁 Refăcut: „{row['headline']}” (înlocuiește varianta trimisă mai devreme)")
    res = produce_post(conn, Story(arts), dry_run=False, force_fmt=row["format"] or "video")
    if res is not None:
        storage.update_post(conn, args.post_id, status="failed")      # cea veche nu mai contează
        log(f"Postarea {args.post_id} a fost refăcută.")


def cmd_test_setup(_):
    """Găsește grupul de teste și îi trimite ID-ul direct în grup (nu în logurile publice)."""
    from bot import telegram
    groups = telegram.find_groups()
    if not groups:
        print("  Niciun grup găsit. Adaugă botul în grupul de teste, scrie /start acolo și rulează din nou în câteva minute.")
        return
    for gid, title in groups.items():
        telegram._api("sendMessage", data={"chat_id": gid, "text":
            f"✅ Grupul de teste e conectat.\nID-ul grupului (pentru secretul TELEGRAM_TEST_CHAT_ID):\n{gid}"})
        print(f"  Grup găsit: „{title}” – ID trimis în grup.")


def cmd_check(_):
    ok = True
    print(f"  Livrare/publicare: {config.PUBLISHER}")
    print(f"  AI pentru text:    {config.TEXT_AI}")
    names = {"telegram": ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"],
             "uploadpost": ["UPLOADPOST_API_KEY", "UPLOADPOST_USER"],
             "meta": ["IG_USER_ID", "IG_ACCESS_TOKEN"]}.get(config.PUBLISHER, [])
    for name in names:
        present = bool(getattr(config, name))
        print(f"  {name:20s} {'OK' if present else 'LIPSEȘTE'}")
        ok &= present
    if config.PUBLISHER == "telegram":
        from bot import telegram
        try:
            ids = telegram.find_chat_ids()
            if ids:
                for cid, name in ids.items():
                    if config.TELEGRAM_CHAT_ID and str(cid) == str(config.TELEGRAM_CHAT_ID):
                        print(f"  Chat găsit: {'*' * (len(str(cid)) - 3)}{str(cid)[-3:]} (deja configurat)")
                    else:   # repo public: logurile sunt vizibile, deci arătăm ID-ul doar la prima configurare
                        print(f"  Chat găsit: TELEGRAM_CHAT_ID = {cid}")
            else:
                print("  Niciun mesaj primit de bot. Trimite-i un mesaj pe Telegram și rulează din nou.")
            if config.TELEGRAM_CHAT_ID:
                telegram.notify("✅ Botul Motorsport e conectat. Aici vei primi postările.")
                print("  Mesaj de test trimis.")
        except Exception as e:
            ok = False
            print(f"  Telegram EROARE: {e}")
    elif config.PUBLISHER == "uploadpost":
        from bot import uploadpost
        try:
            code, text = uploadpost.check()
            print(f"  Upload-Post: HTTP {code} {text}")
            ok &= code < 400
        except Exception as e:
            ok = False
            print(f"  Upload-Post EROARE: {e}")
    elif config.PUBLISHER == "meta":
        from bot import instagram
        try:
            me = instagram.whoami()
            print(f"  Cont Instagram: @{me.get('username')} ({me.get('account_type')}), user_id={me.get('user_id')}")
            print(f"  Cotă publicare: {instagram.publishing_quota()}")
        except Exception as e:
            ok = False
            print(f"  Instagram EROARE: {e}")
    sys.exit(0 if ok else 1)


def cmd_insights(_):
    conn = storage.connect()
    now = int(time.time())
    rows = conn.execute("SELECT id, ig_media_id FROM posts WHERE status='published' "
                        "AND ig_media_id IS NOT NULL AND created > ?", (now - 14 * 86400,)).fetchall()
    for r in rows:
        try:
            ref = r["ig_media_id"]
            if ref.startswith("up:"):
                from bot import uploadpost
                m = uploadpost.analytics(ref[3:])
            else:
                from bot import instagram
                m = instagram.media_insights(ref)
            if not m:
                continue
        except Exception as e:
            log(f"insights {r['id']}: {e}")
            continue
        conn.execute("INSERT OR REPLACE INTO insights VALUES (?,?,?,?,?,?,?,?)",
                     (r["id"], now, m.get("reach", 0), m.get("likes", 0), m.get("comments", 0),
                      m.get("saved", 0), m.get("shares", 0), m.get("views", 0)))
    conn.commit()
    log(f"Statistici actualizate pentru {len(rows)} postări.")
    write_report(conn)


def write_report(conn):
    config.REPORTS_DIR.mkdir(exist_ok=True)
    perf = storage.performance_summary(conn)
    top = conn.execute("""
        SELECT p.headline, p.series, p.bg_type, p.permalink, i.reach,
               i.likes+i.comments+i.saved+i.shares AS inter
        FROM posts p JOIN insights i ON i.post_id=p.id
        WHERE i.fetched=(SELECT MAX(fetched) FROM insights WHERE post_id=p.id)
          AND p.created > strftime('%s','now') - 7*86400
        ORDER BY inter DESC LIMIT 10""").fetchall()
    lines = [f"# Raport – {datetime.now(timezone.utc):%Y-%m-%d}", "",
             "## Cele mai bune postări (7 zile)", "",
             "| Titlu | Campionat | Fundal | Reach | Interacțiuni |", "|---|---|---|---|---|"]
    for t in top:
        title = f"[{t['headline']}]({t['permalink']})" if t["permalink"] else t["headline"]
        lines.append(f"| {title} | {t['series']} | {t['bg_type']} | {t['reach']} | {t['inter']} |")
    for key, label in (("series", "Pe campionat"), ("bg_type", "Pe tip de fundal")):
        lines += ["", f"## {label} (30 zile, medii)", "", "| | Postări | Reach | Interacțiuni |", "|---|---|---|---|"]
        for r in perf.get(key, []):
            lines.append(f"| {r['key']} | {r['n']} | {round(r['reach'] or 0)} | {round(r['inter'] or 0, 1)} |")
    (config.REPORTS_DIR / "latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_sources(_):
    print(f"{'SURSĂ':26s} {'STATUS':12s} {'TOTAL':>5s} {'24H':>4s}  ULTIMUL TITLU")
    for name, status, total, recent, title in sources.check_feeds():
        print(f"{name:26s} {status:12s} {total:5d} {recent:4d}  {title}")


def cmd_refresh(_):
    from bot import instagram
    token, exp = instagram.refresh_token()
    print(token)
    print(f"Token valabil încă {int(exp or 0) // 86400} zile", file=sys.stderr)


def cmd_import(args):
    conn = storage.connect()
    n = storage.import_legacy(conn, args.path)
    log(f"Importate {n} linkuri vechi.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Motorsport News Bot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--dry-run", action="store_true")
    r.add_argument("--force", action="store_true", help="postează acum, ignorând programul")
    r.add_argument("--video-sample", action="store_true", help="trimite pe Telegram 2 variante video de probă")
    r.set_defaults(f=cmd_run)
    sub.add_parser("check").set_defaults(f=cmd_check)
    sub.add_parser("bluesky-check").set_defaults(f=cmd_bluesky_check)
    sub.add_parser("bluesky-banner").set_defaults(f=cmd_bluesky_banner)
    sub.add_parser("tg-debug").set_defaults(f=cmd_tg_debug)
    sub.add_parser("bluesky-bio").set_defaults(f=cmd_bluesky_bio)
    sub.add_parser("test-setup").set_defaults(f=cmd_test_setup)
    rd = sub.add_parser("redo"); rd.add_argument("post_id", type=int); rd.set_defaults(f=cmd_redo)
    la = sub.add_parser("launches"); la.add_argument("--live"); la.add_argument("--team"); la.set_defaults(f=cmd_launches)
    sub.add_parser("grid").set_defaults(f=cmd_grid)
    sub.add_parser("static-reels").set_defaults(f=cmd_static_reels)
    sub.add_parser("longform-sample").set_defaults(f=cmd_longform_sample)
    sub.add_parser("wow-sample").set_defaults(f=cmd_wow_sample)
    sub.add_parser("episode").set_defaults(f=cmd_episode, cmd_part="all")
    sub.add_parser("episode-render").set_defaults(f=cmd_episode, cmd_part="render")
    sub.add_parser("episode-send").set_defaults(f=cmd_episode, cmd_part="send")
    sub.add_parser("episode-package").set_defaults(f=cmd_episode_package)
    sub.add_parser("voice-samples").set_defaults(f=cmd_voice_samples)
    sub.add_parser("engage-test").set_defaults(f=cmd_engage_test)
    pe = sub.add_parser("explained")
    pe.add_argument("id")
    pe.add_argument("--test", action="store_true")
    pe.set_defaults(f=cmd_explained)
    sub.add_parser("caption-sample").set_defaults(f=cmd_caption_sample)
    sub.add_parser("channel-hello").set_defaults(f=cmd_channel_hello)
    c = sub.add_parser("calendar"); c.add_argument("series", nargs="*", default=["F1", "MOTOGP"])
    c.add_argument("--reel", action="store_true"); c.set_defaults(f=cmd_calendar)
    bt = sub.add_parser("buffer-test"); bt.set_defaults(f=cmd_buffer_test)
    bc = sub.add_parser("buffer-check"); bc.set_defaults(f=cmd_buffer_check)
    rt = sub.add_parser("reserve-test"); rt.add_argument("--test", action="store_true"); rt.set_defaults(f=cmd_reserve_test)
    ny = sub.add_parser("newyear"); ny.add_argument("--at", default="17:00"); ny.set_defaults(f=cmd_newyear)
    ye = sub.add_parser("yearend"); ye.add_argument("--test", action="store_true"); ye.add_argument("--render-only", action="store_true"); ye.set_defaults(f=cmd_yearend)
    bf = sub.add_parser("briefing"); bf.add_argument("--test", action="store_true"); bf.set_defaults(f=cmd_briefing)
    rw = sub.add_parser("raceweek"); rw.add_argument("--test", action="store_true"); rw.set_defaults(f=cmd_raceweek)
    ex = sub.add_parser("explainer"); ex.add_argument("--topic", type=int, default=None)
    ex.set_defaults(f=cmd_explainer)
    sub.add_parser("insights").set_defaults(f=cmd_insights)
    sub.add_parser("sources").set_defaults(f=cmd_sources)
    sub.add_parser("refresh-token").set_defaults(f=cmd_refresh)
    i = sub.add_parser("import-legacy"); i.add_argument("path"); i.set_defaults(f=cmd_import)
    a = ap.parse_args()
    a.f(a)
