"""Buffer: programează videoclipul pe YouTube Shorts, Instagram Reels și TikTok (planul gratuit, 3 canale).

Fluxul: botul urcă videoclipul în Buffer, îl programează peste BUFFER_DELAY_MIN minute pe cele 3 canale și îi
trimite lui George o fișă în Telegram. Dacă ceva e greșit, George șterge postarea din Buffer înainte de oră.
Nu se mai apasă niciun buton în Telegram.
"""
import base64
import datetime as dt
import json
import time

import requests

from . import config

API = "https://api.buffer.com"
UPLOAD = "https://uploads.buffer.com/uploads"
SERVICES = ("youtube", "instagram", "tiktok")


def enabled():
    return bool(config.BUFFER_API_KEY)


def _h(extra=None):
    h = {"Authorization": f"Bearer {config.BUFFER_API_KEY}"}
    h.update(extra or {})
    return h


def gql(query, variables=None):
    r = requests.post(API, headers=_h({"Content-Type": "application/json"}),
                      json={"query": query, "variables": variables or {}}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"Buffer HTTP {r.status_code}: {r.text[:400]}")
    data = r.json()
    if data.get("errors"):
        raise RuntimeError(f"Buffer: {json.dumps(data['errors'])[:600]}")
    return data["data"]


def organization_id():
    orgs = gql("query { account { organizations { id name } } }")["account"]["organizations"]
    if not orgs:
        raise RuntimeError("Buffer: contul nu are nicio organizație")
    return orgs[0]["id"]


def channels(org=None):
    org = org or organization_id()
    q = "query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name displayName service isQueuePaused } }"
    try:
        return gql(q, {"o": org})["channels"]
    except RuntimeError:
        q = q.replace("OrganizationId!", "String!")
        return gql(q, {"o": org})["channels"]


def channel_map(org=None):
    """{"youtube": id, "instagram": id, "tiktok": id} pentru canalele conectate."""
    out = {}
    for c in channels(org):
        s = str(c.get("service", "")).lower()
        if s in SERVICES and s not in out and not c.get("isQueuePaused"):
            out[s] = c["id"]
    return out


def upload_video(path, org=None):
    """Urcă fișierul (tus, o singură cerere; videoclipurile noastre au sub 100 MB). Întoarce id-ul asset-ului."""
    org = org or organization_id()
    data = open(path, "rb").read()
    meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in
                    (("filename", path.name), ("organizationId", org)))
    r = requests.post(UPLOAD, data=data, timeout=600, headers=_h({
        "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
        "Upload-Length": str(len(data)), "Upload-Metadata": meta}))
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Buffer upload HTTP {r.status_code}: {r.text[:300]}")
    asset = r.json()
    asset = asset.get("asset", asset)
    aid = asset["id"]
    for _ in range(40):                       # așteptăm procesarea (de obicei e gata imediat)
        if str(asset.get("status", "ready")).lower() == "ready":
            return aid
        time.sleep(6)
        q = "query($o: OrganizationId!, $i: [AssetId!]!) { assets(input: {organizationId: $o, ids: $i}) { id status } }"
        try:
            asset = (gql(q, {"o": org, "i": [aid]}).get("assets") or [asset])[0]
        except RuntimeError:
            return aid                        # dacă interogarea nu merge, lăsăm createPost să ne spună
    return aid


YT_CATEGORY_SPORTS = "17"

TAG_COLORS = {"F1": "#E10600", "MOTOGP": "#FF5C00", "WRC": "#009CDE", "WEC": "#00C88C", "ROMANIA": "#FCD116",
              "JUNIOR": "#FF8C00", "NEWS": "#8A8A8A", "BRIEFING": "#7B61FF", "CORECTAT": "#F5A623"}


def tag_ids(names, org):
    """Etichete interne în Buffer (doar pentru filtrare și statistici; nu apar pe rețele). Le creează la nevoie."""
    q = "query($o: OrganizationId!) { tagsV2(first: 100, input: {organizationId: $o}) { edges { node { id name } } } }"
    try:
        have = {e["node"]["name"].lower(): e["node"]["id"] for e in gql(q, {"o": org})["tagsV2"]["edges"]}
    except Exception as e:
        print(f"  [buffer] etichete indisponibile: {e}")
        return []
    out = []
    m = ("mutation($o: OrganizationId!, $t: TagToCreateInput!) { createTag(input: {organizationId: $o, tag: $t}) { "
         "... on TagActionSuccess { tag { id } } ... on InvalidInputError { message } ... on DuplicateError { message } "
         "... on LimitReachedError { message } } }")
    for n in names:
        if not n:
            continue
        if n.lower() in have:
            out.append(have[n.lower()])
            continue
        try:
            res = gql(m, {"o": org, "t": {"name": n, "color": TAG_COLORS.get(n.upper(), "#8A8A8A")}})["createTag"]
            if res.get("tag"):
                out.append(res["tag"]["id"])
                have[n.lower()] = res["tag"]["id"]
            else:
                print(f"  [buffer] eticheta {n}: {res.get('message')}")
        except Exception as e:
            print(f"  [buffer] eticheta {n}: {e}")
    return out


def _metadata(service, texts):
    if service == "youtube":
        m = {"youtube": {"title": texts["yt_title"][:100].replace("<", "").replace(">", ""),
                         "categoryId": YT_CATEGORY_SPORTS, "privacy": "public", "madeForKids": False,
                         "notifySubscribers": True}}
        if config.BUFFER_YT_TYPE:
            m["youtube"]["type"] = config.BUFFER_YT_TYPE
        return m
    if service == "instagram":
        m = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
        if texts.get("first_comment") and config.BUFFER_FIRST_COMMENT:
            m["instagram"]["firstComment"] = texts["first_comment"][:2200]
        return m
    return None


def _text(service, texts):
    if service == "youtube":
        return texts["yt_desc"].replace("<", "").replace(">", "")[:4900]
    if service == "tiktok":
        return texts["tiktok"][:2200]
    return texts["ig_caption"][:2200]


def schedule(path, texts, when=None, draft=False, tags=(), paths=None):
    """Programează videoclipul pe toate canalele conectate. Întoarce {service: post_id} și ora (UTC)."""
    org = organization_id()
    chans = channel_map(org)
    if not chans:
        raise RuntimeError("Buffer: niciun canal YouTube/Instagram/TikTok conectat")
    aid = upload_video(path, org)
    aids = {}
    for svc, pth in (paths or {}).items():      # ex. {"tiktok": tăietura scurtă}; la eroare rămâne videoclipul comun
        if svc in chans and pth:
            try:
                aids[svc] = upload_video(pth, org)
            except Exception as e:
                print(f"  [buffer] încărcare {svc} eșuată, folosesc videoclipul comun: {e}")
    tids = tag_ids(list(tags), org) if tags else []
    when = when or (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=config.BUFFER_DELAY_MIN))
    due = when.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    q = ("mutation($in: CreatePostInput!) { createPost(input: $in) { "
         "... on PostActionSuccess { post { id } } ... on MutationError { message } } }")
    out, errors = {}, {}
    jobs = list(chans.items())
    if config.BUFFER_IG_STORY and "instagram" in chans:
        jobs.append(("instagram_story", chans["instagram"]))      # același videoclip și ca Story
    for service, cid in jobs:
        mode = config.BUFFER_YT_MODE if service == "youtube" else "automatic"
        if service == "instagram_story":
            inp = {"text": "", "channelId": cid, "schedulingType": "automatic", "needsApproval": False,
                   "mode": "customScheduled", "dueAt": due, "assets": [{"video": {"id": aid}}],
                   "metadata": {"instagram": {"type": "story", "shouldShareToFeed": False}}}
            if draft:
                inp["saveToDraft"] = True
            if tids:
                inp["tagIds"] = tids
            try:
                res = gql(q, {"in": inp})["createPost"]
                if res.get("post"):
                    out[service] = res["post"]["id"]
                else:
                    errors[service] = res.get("message", "eroare necunoscută")
            except Exception as e:
                errors[service] = str(e)[:300]
            continue
        inp = {"text": _text(service, texts), "channelId": cid, "schedulingType": mode, "needsApproval": False,
               "mode": "customScheduled", "dueAt": due, "assets": [{"video": {"id": aids.get(service, aid)}}]}
        if draft:
            inp["saveToDraft"] = True
        if tids:
            inp["tagIds"] = tids
        meta = _metadata(service, texts)
        if meta:
            inp["metadata"] = meta
        try:
            res = gql(q, {"in": inp})["createPost"]
            if res.get("post"):
                out[service] = res["post"]["id"]
            else:
                errors[service] = res.get("message", "eroare necunoscută")
        except Exception as e:
            errors[service] = str(e)[:300]
    return out, errors, when


def post_status(post_id):
    """draft / scheduled / sending / sent / error, sau None dacă postarea a fost ștearsă."""
    try:
        d = gql("query($i: PostId!) { post(input: {id: $i}) { id status } }", {"i": post_id})
        return (d.get("post") or {}).get("status")
    except RuntimeError as e:
        if "not found" in str(e).lower() or "notfound" in str(e).lower():
            return None
        raise


def post_exists(post_id):
    """True dacă postarea mai e în Buffer (programată sau publicată); False dacă George a șters-o."""
    try:
        d = gql("query($i: PostId!) { post(input: {id: $i}) { id status } }", {"i": post_id})
        return bool(d.get("post")) and d["post"].get("status") != "draft"
    except RuntimeError as e:
        if "not found" in str(e).lower() or "notfound" in str(e).lower():
            return False
        raise


def introspect():
    """Pentru diagnoză: câmpurile acceptate de API, compact (un rând pe tip)."""
    def tname(t):
        out = ""
        while t:
            out += t.get("name") or {"NON_NULL": "!", "LIST": "[]"}.get(t["kind"], "")
            t = t.get("ofType")
        return out
    q = ('query($n: String!) { __type(name: $n) { name inputFields { name type { name kind ofType { name kind '
         'ofType { name kind ofType { name kind } } } } } fields { name } enumValues { name } } }')
    lines = []
    for n in ["CreatePostInput", "PostInputMetaData", "YoutubePostMetadataInput", "InstagramPostMetadataInput",
              "TikTokPostMetadataInput", "AssetInput", "PostAssetInput", "AssetsInput", "VideoAssetInput",
              "VideoMetadataInput", "SchedulingType", "ShareMode", "PostInput", "Post", "PostStatus",
              "DeletePostInput", "YoutubePrivacy", "PostType", "YoutubeLicense", "CreateTagInput", "TagToCreateInput", "TagsInput", "TagsFiltersInput", "Tag", "Organization", "CreateTagPayload", "CreateTagResponse"]:
        try:
            t = gql(q, {"n": n})["__type"]
        except Exception as e:
            lines.append(f"{n}: ERR {str(e)[:120]}")
            continue
        if not t:
            lines.append(f"{n}: -")
            continue
        parts = [f"{f['name']}:{tname(f['type'])}" for f in (t.get("inputFields") or [])]
        parts += [f["name"] for f in (t.get("fields") or [])]
        parts += [e["name"] for e in (t.get("enumValues") or [])]
        lines.append(f"{n}: " + ", ".join(parts))
    try:
        sc = gql("{ __schema { mutationType { fields { name } } } }")["__schema"]
        lines.append("MUTATIONS: " + ", ".join(f["name"] for f in sc["mutationType"]["fields"]))
        for tn in ("CreateTagPayload", "TagsV2Connection", "TagConnection", "TagsConnection"):
            t = gql('query($n:String!){ __type(name:$n){ name kind possibleTypes { name fields { name type { name ofType { name } } } } fields { name type { name kind ofType { name ofType { name } } } } } }', {"n": tn})["__type"]
            if t:
                lines.append(f"T {tn}: {json.dumps(t)[:700]}")
        qf2 = gql("{ __schema { queryType { fields { name type { name kind ofType { name } } } } } }")
        for f in qf2["__schema"]["queryType"]["fields"]:
            if f["name"] == "tagsV2":
                lines.append(f"Q tagsV2 -> {f['type']}")
        mt = gql("{ __schema { mutationType { fields { name type { name kind ofType { name } } } } } }")
        for f in mt["__schema"]["mutationType"]["fields"]:
            if f["name"] in ("createTag", "createPost"):
                lines.append(f"M {f['name']} -> {f['type']}")
        qf = gql("{ __schema { queryType { fields { name args { name type { name ofType { name } } } } } } }")
        for f in qf["__schema"]["queryType"]["fields"]:
            if "tag" in f["name"].lower():
                lines.append(f"Q {f['name']}(" + ", ".join(a["name"] + ":" + str((a["type"].get("name") or (a["type"].get("ofType") or {}).get("name"))) for a in f["args"]) + ")")
    except Exception as e:
        lines.append(f"MUTATIONS: ERR {e}")
    return "\n".join(lines)
