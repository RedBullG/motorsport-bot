from bot import backgrounds as b
for q in ["Max Verstappen Red Bull", "Formula One car", "MotoGP motorcycle racing", "Ferrari Formula One", "rally car", "Le Mans"]:
    try: print("OK", q, b.unsplash_background(q, min_score=0.5)[1:])
    except Exception as e: print("FAIL", q, e)
