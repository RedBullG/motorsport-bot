from bot import backgrounds as b
for s in ["MOTOGP", "F1", "WRC", "WEC", "DAKAR", "INDYCAR", "NASCAR", "WSBK", "FORMULA E"]:
    try:
        img, cr, t = b.commons_category_background(s, seed=1); print("OK", s, t, cr)
    except Exception as e: print("FAIL", s, e)
for q in b.GENERIC_QUERIES["MOTOGP"]:
    try: print("Q", q, b.commons_background(q, min_score=0.5)[2])
    except Exception as e: print("QFAIL", q, e)
