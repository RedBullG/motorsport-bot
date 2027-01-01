"""Reel vertical de început de an: „2027 starts now” – marile momente ale anului care vine.
Refolosește motorul din yearend.py (poză pe tot ecranul, voce kokoro, subtitrare, cifre mari).
Date verificate: F1.com (Bahrain 12-14 mar, 24 curse), MotoGP.com (Thailanda 5-7 mar, 850cc, Pirelli),
Red Bull / ASO (Dakar 9-23 ian, Portugalia-Maroc), FIA/WRC (Monte-Carlo 21-24 ian), FIA WEC/ACO (Le Mans 12-13 iun)."""
from . import yearend

HEAD = [("HAPPY NEW YEAR", None), ("2027 STARTS NOW", "2027")]
SCRIPT = [
    ("n0", "Happy new year! Twenty twenty-seven starts now. Here's what's coming.", "ye_lights", "", "", ""),
    ("n1", "January ninth. The Dakar Rally goes back to Africa for the first time since two thousand seven. "
           "From Portugal, all the way to Marrakech.", "ep_erg_gold", "9–23 JANUARY · DAKAR", "7,824",
     "KILOMETRES · PORTUGAL TO MARRAKECH"),
    ("n2", "Then Monte Carlo opens the World Rally Championship, on ice and snow in the Alps.", "mc_route",
     "21–24 JANUARY · MONTE CARLO", "", ""),
    ("n3", "In March, MotoGP starts a brand new era. Smaller engines, new Pirelli tyres, and everyone starts "
           "from zero. Thailand, March seventh.", "ye_ducati", "7 MARCH · THAILAND", "850",
     "CC · A NEW ERA FOR MOTOGP"),
    ("n4", "One week later, Formula One is back in Bahrain. Twenty-four races, and Kimi Antonelli defends his "
           "title.", "ny_bahrain", "14 MARCH · BAHRAIN", "24", "RACES · THE F1 SEASON STARTS"),
    ("n5", "And in June, the ninety-fifth Le Mans twenty-four hours.", "ny_lemans", "12–13 JUNE · LE MANS", "", ""),
    ("n6", "Which race are you counting down to?", "ye_sunset", "", "", ""),
]
FOCUS_X = {"n5": 0.55}
ZOOM = {"n5": (1.25, 0.55)}
BIG_AT = {"n1": (0.55, 1.0), "n3": (0.35, 1.0), "n4": (0.35, 1.0)}
SOURCES = "Sources: Formula1.com, MotoGP.com, Dakar.com / Red Bull, WRC.com, FIAWEC.com"


def make(out_path, seed=27):
    saved = {k: getattr(yearend, k) for k in ("HEAD", "SCRIPT", "FOCUS_X", "ZOOM", "BIG_AT")}
    try:
        yearend.HEAD, yearend.SCRIPT, yearend.FOCUS_X = HEAD, SCRIPT, FOCUS_X
        yearend.ZOOM, yearend.BIG_AT = ZOOM, BIG_AT
        return yearend.make(out_path, seed=seed)
    finally:
        for k, v in saved.items():
            setattr(yearend, k, v)


def texts(info):
    cr = "\n".join(f"📸 {c}" for c in dict.fromkeys(info.get("credits", {}).values()))
    body = ("🏜️ 9–23 Jan · Dakar goes back to Africa (Portugal → Marrakech)\n"
            "❄️ 21–24 Jan · Rallye Monte-Carlo opens the WRC\n"
            "🏍️ 7 Mar · MotoGP's new 850cc era begins in Thailand\n"
            "🏎️ 14 Mar · F1 starts in Bahrain, 24 races\n"
            "🕛 12–13 Jun · The 95th Le Mans 24 Hours")
    caption = (f"Happy New Year! 🎆 2027 starts now 🏁\n\n{body}\n\n"
               f"Which race are you counting down to? 👇\n\n{SOURCES}\n{cr}\n\n"
               "#Motorsport #F1 #MotoGP #WRC #Dakar #LeMans #HappyNewYear #2027")
    yt_title = "Happy New Year! 2027 in motorsport starts now 🏁 #Shorts"
    yt_desc = caption.replace("👇", "Tell us in the comments 👇")
    tiktok = ("Happy New Year! 🎆 Dakar, Monte Carlo, MotoGP's new era, F1 in Bahrain, Le Mans. "
              "Which one are you counting down to? 👇\n\n#Motorsport #F1 #MotoGP #WRC #Dakar #2027")
    xtext = "Happy New Year! 2027 in motorsport starts now 🏁 Which race are you counting down to? 👇"
    first = ("📌 Ours: MotoGP's new era in Thailand. New engines, new tyres, and nobody knows who's fast. "
             "Which one are you counting down to? 👇")
    return caption, yt_title, yt_desc, tiktok, xtext, first
