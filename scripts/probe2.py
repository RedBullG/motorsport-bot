import re, sys, requests
from urllib.parse import urljoin
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36","Accept-Language":"en-GB,en;q=0.9"}
for url in ["https://www.fim-moto.com/en/news","https://www.fia.com/news"]:
    r=requests.get(url,headers=UA,timeout=20); print("==",url,r.status_code,len(r.text))
    seen=set()
    for m in re.finditer(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>',r.text,re.S|re.I):
        h=urljoin(r.url,m.group(1)); t=re.sub(r"\s+"," ",re.sub(r"<[^>]+>"," ",m.group(2))).strip()
        if len(t)>20 and h not in seen and ("news" in h):
            seen.add(h); print("  ",t[:80],"->",h)
        if len(seen)>=8: break
for rss in ["https://www.fia.com/rss/news","https://www.fim-moto.com/en/news/rss","https://www.fim-moto.com/en/rss"]:
    r=requests.get(rss,headers=UA,timeout=20); print("RSS",rss,r.status_code,r.text[:80].replace("\n"," "))
r=requests.get("https://www.youtube.com/@VR46RacingTeam",headers=UA,timeout=20,cookies={"CONSENT":"YES+1","SOCS":"CAI"})
m=re.search(r'"channelId":"(UC[\w-]{22})"',r.text); t=re.search(r'<meta property="og:title" content="([^"]+)"',r.text)
print("VR46", m and m.group(1), t and t.group(1))
