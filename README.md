# Motorsport News Bot – varianta gratuită (0 lei)

Botul rulează singur în cloud (GitHub Actions). Pornește în fiecare oră și postează cel mult 5 pe zi, între 08:00 și 22:00 (ora României), cu minimum 2,5 ore între postări. Așa, dacă GitHub întârzie sau sare o rulare, o prinde pe următoarea. Când postează:

1. **Citește ~33 de surse RSS** pentru F1, F2, MotoGP, Moto2, WorldSBK, WRC, Dakar, WEC, GT/IMSA, DTM, Formula E, IndyCar și NASCAR (Motorsport.com, Autosport, The Race, RaceFans, Formula1.com, Crash.net, Google News) și ia doar știrile din ultimele 12 ore.
2. **Grupează aceeași știre** venită din mai multe surse. O știre preluată de mai multe surse e de obicei mai importantă.
3. **Alege cea mai bună știre** cu AI gratuit (Google Gemini). Sare peste ghidurile TV, galerii și subiectele deja postate. Ține cont de ce ai postat și ce ai respins tu.
4. **Scrie conținutul original** în engleză: titlu, 2–4 slide-uri, o cifră-cheie, o întrebare pentru comentarii, descrierea și hashtag-urile. Descrierea are la final și un **rezumat în română** 🇷🇴.
5. **Alege un fundal**, dintre:
   - **poze reale cu licență liberă** din Wikimedia Commons, alese după relevanță: pilot, echipă, campionat, an. Autorul e creditat automat;
   - **pozele tale** din `fundal/`;
   - **grafică de curse generată din cod**.
6. **Desenează caruselul** 4:5 (1080×1350) în stil sportiv, dar curat: forme oblice ca în grafica TV, tipografie mare și culoarea campionatului sau a echipei.
7. **Ți-l trimite pe Telegram:** pozele, descrierea gata de copiat și două butoane, **✅ Am postat** și **👎 Nu e bun**.
8. **Face și un video vertical** (9:16, ~30–45 s) pentru **YouTube Shorts, Instagram Reels și TikTok**: fundal în mișcare, text animat, bară de progres și muzică. Pe Telegram vin videoclipul, apoi titlul YouTube, apoi descrierea YouTube, fiecare în mesajul lui, gata de copiat. Descrierea trimite spre contul de Instagram.

Tu doar salvezi pozele și le postezi pe Instagram, în ~30 de secunde. Merge cu **cont personal**: nu ai nevoie de cont Creator sau Business și nici de Facebook.

Dacă Gemini nu e disponibil (de exemplu, limita gratuită e atinsă), botul nu se oprește. Construiește postarea direct din textul știrii, mai simplu, dar tot o trimite.

---

## Configurare (o singură dată, ~20 de minute)

### Pasul 1 – Botul de Telegram
1. Instalează **Telegram** pe telefon, dacă nu îl ai deja.
2. Caută **@BotFather** (are bifă albastră) și scrie-i `/newbot`.
3. Dă-i un nume (de exemplu `Motorsport Posts`) și un username care se termină în `bot` (de exemplu `motorsport_george_bot`).
4. BotFather îți dă un **token**, de forma `123456789:AA...`. Copiază-l.
5. Deschide botul tău nou (link-ul primit de la BotFather), apasă **Start** și scrie-i orice, de exemplu „salut”.

### Pasul 2 – Cheia gratuită Gemini (textul scris de AI)
1. Intră pe <https://aistudio.google.com> cu un cont Google.
2. Apasă **Get API key → Create API key**. Nu îți cere card.
3. Copiază cheia.

> Pe nivelul gratuit, Google poate folosi textul trimis ca să-și îmbunătățească produsele. Botul trimite doar știri publice, deci nu e o problemă.

### Pasul 3 – Repo-ul GitHub
1. Fă-ți cont pe <https://github.com> și creează un repository nou (**New repository**), de exemplu `motorsport-bot`, setat pe **Private**.
2. Apasă **uploading an existing file** și trage înăuntru **conținutul** folderului `bot_nou`: folderele `bot`, `assets`, `fundal`, `data`, `reports`, `tests` și fișierele din rădăcină. Folderul `workflows_github` NU se urcă. Apoi **Commit changes**.
3. **Creează programarea.** Apasă **Add file → Create new file**. La nume scrie exact `.github/workflows/bot.yml`, lipește conținutul fișierului `workflows_github/bot.yml` și apasă **Commit changes**.
   Fișierul `maintenance.yml` nu e necesar în varianta gratuită.
4. Mergi la **Settings → Actions → General → Workflow permissions**, alege **Read and write permissions**, apoi **Save**.

### Pasul 4 – Cheile secrete
În repo: **Settings → Secrets and variables → Actions → New repository secret**. Adaugă:

| Nume | Valoare |
|---|---|
| `GEMINI_API_KEY` | cheia de la pasul 2 |
| `TELEGRAM_BOT_TOKEN` | tokenul de la pasul 1 |

### Pasul 5 – Află-ți ID-ul de Telegram
1. Mergi la **Actions → Postare automată → Run workflow**, alege **check** și apasă **Run workflow**.
2. Deschide rularea, apoi pasul **Verificare configurare**. Acolo apare o linie de forma `Chat găsit: TELEGRAM_CHAT_ID = 123456789`.
3. Adaugă secretul `TELEGRAM_CHAT_ID` cu acel număr.
4. Rulează din nou **check**. Pe Telegram primești „✅ Botul Motorsport e conectat”.

Dacă la punctul 2 scrie „Niciun mesaj primit”, mai trimite-i un mesaj botului și repetă.

### Pasul 6 – Test
**Actions → Postare automată → Run workflow → run**. În 1–2 minute primești prima postare pe Telegram.

Gata. De acum vine singur, de până la 5 ori pe zi. Dacă apare o eroare, primești mesaj pe Telegram și email de la GitHub.

---

## Cum postezi (zilnic, ~30 de secunde)
1. Pe Telegram, deschide albumul și apasă pe **⋮ → Salvează în galerie** (sau salvează fiecare poză, în ordine).
2. Ține apăsat pe mesajul cu descrierea și alege **Copiază**.
3. În Instagram: **+ → Postare → selectează mai multe** și alege pozele **în ordine**. Lipește descrierea, apoi **Distribuie**.
4. Înapoi în Telegram, apasă **✅ Am postat**. Dacă nu ți-a plăcut, apasă **👎 Nu e bun**. Botul învață din asta ce subiecte să aleagă.

## Breaking news 🚨
Botul verifică știrile **la fiecare 10 minute**. Dacă o știre importantă apare brusc în mai multe surse (sau are un semnal clar în titlu: confirmed, signs, leaves, sacked, retires, penalty, crash...) și AI-ul confirmă că e breaking, face **imediat un videoclip** și ți-l trimite pe Telegram cu „🚨 BREAKING – POSTEAZĂ ACUM!”.
- Breaking-urile vin **peste** cele 5 postări normale, maximum 5 pe zi (`BREAKING_MAX_PER_DAY`), între 07:00 și 24:00.
- După un breaking, postarea normală așteaptă cel puțin 45 de minute.

## Videoclipul (Shorts / Reels / TikTok)
- **Formatul** (`VIDEO_STYLE = "v2"`, ~25–30 s): primul ecran are o etichetă scurtă, titlul complet și o linie de context, apoi urmează 3 idei explicate complet (ce s-a întâmplat, detaliul cheie, de ce contează), iar la final revine primul ecran cu „Follow @motorsport_news_intl”, ca videoclipul să se lege în buclă. Toată știrea trebuie să se înțeleagă din video, fără descriere. Formatul vechi se poate repune cu `VIDEO_STYLE = "v1"`.
- Titlul YouTube e scris separat, în stil de hook, iar descrierea are doar 3 hashtag-uri.
- Pe YouTube: în aplicație apeși **+ → Încarcă un videoclip**, alegi clipul salvat din Telegram și lipești titlul și descrierea. Fiecare e un mesaj separat: ții apăsat pe mesaj → **Copiază**.
- **Muzica:** implicit e un beat original, compus de bot la fiecare video. Dacă vrei piese proprii, pune fișiere `.mp3` în folderul `muzica/` din repo, dar **doar piese fără drepturi de autor** (de exemplu din YouTube Audio Library, cu licență care permite folosirea).
- Câte videoclipuri și câte carusele pe zi: `DAILY_VIDEOS` (implicit 3) și `DAILY_CAROUSELS` (implicit 2) în `bot/config.py`.

## Costuri
**0 lei.**
- **GitHub Actions**: repo-ul e public, deci minutele sunt gratuite și nelimitate (verificarea la 10 minute pentru breaking news ar depăși limita de 2.000 de minute a unui repo privat).
- **Gemini**: nivelul gratuit e mai mult decât suficient pentru 10 apeluri pe zi.
- **Telegram și Wikimedia Commons**: gratuite.

## Personalizare
Totul se modifică în `bot/config.py`:
- **Programul**: `ACTIVE_FROM` / `ACTIVE_TO` (implicit 8 și 22, ora României), `MIN_HOURS_BETWEEN_POSTS` (implicit 2,5) și `MAX_POSTS_PER_DAY` (implicit 5).
- **Postare imediată**: din **Actions → Run workflow → run** se postează imediat, fără să se țină cont de program.
- **Sursele RSS**: lista `FEEDS`. Ca să verifici că toate merg, rulează workflow-ul cu modul **sources**.
- **Mixul de fundaluri**: `BG_WEIGHT_COMMONS`, `BG_WEIGHT_LOCAL`, `BG_WEIGHT_GENERATED`.
- **Culorile** pe campionat și pe echipă: `SERIES_STYLE` și `TEAM_COLORS`.
- **Pozele tale**: pune-le în `fundal/` cu numele care începe cu campionatul, de exemplu `F1_monaco.jpg`, `MOTOGP_1.jpg`, `WRC_5.jpg`. Folosește doar poze făcute de tine sau cu licență de folosire.

**Despre pozele Wikimedia:** botul folosește doar poze cu licență liberă (CC0, CC BY, CC BY-SA, domeniu public) și pune automat autorul și licența pe copertă și în descriere, cum cer licențele. Nu șterge creditul.

## Când vei vrea să crești (opțional, plătit)
Codul suportă deja, fără modificări, doar prin adăugarea de secrete:
- **Publicare 100% automată** prin Upload-Post (`UPLOADPOST_API_KEY` + `UPLOADPOST_USER`; cere cont Creator/Business și plan plătit).
- **Text scris de Claude** (`ANTHROPIC_API_KEY`).
- **Imagini generate cu AI** (`OPENAI_API_KEY`).

## Rulare pe PC (pentru teste)
```
pip install -r requirements.txt
python tests/preview.py          # vezi designul cu exemple, fără nicio cheie
copy .env.example .env           # completează cheile în .env
python main.py check             # verifică configurarea
python main.py run --dry-run     # generează o postare reală în output/, fără să o trimită
```

## Structura
```
main.py                 comenzile botului (run / check / insights)
bot/config.py           toate setările
bot/sources.py          citire RSS, grupare știri, extragere articol complet
bot/writer.py           alegerea știrii + scrierea textului (Gemini / Claude / fără AI)
bot/backgrounds.py      fundaluri: Wikimedia Commons / poze locale / generate din cod / AI
bot/render.py           designul slide-urilor
bot/video.py            videoclipul vertical (Shorts / Reels / TikTok)
bot/audio.py            muzica (și voce opțională, dezactivată)
bot/telegram.py         trimiterea pe Telegram + butoanele de feedback
bot/storage.py          istoricul (data/bot.db)
bot/uploadpost.py       (opțional) publicare automată prin Upload-Post
bot/instagram.py        (opțional) publicare automată prin API-ul Meta
```
