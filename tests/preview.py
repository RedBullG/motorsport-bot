"""Generează postări de test fără AI și fără Instagram, ca să vezi designul.
Rulare:  python tests/preview.py   -> imaginile apar în output/preview/"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bot import backgrounds, config, render  # noqa: E402

SAMPLES = [
    ("generated", {
        "series": "F1", "tag": "BREAKING", "team": "ferrari",
        "headline": "Ferrari confirm major upgrade for Las Vegas",
        "highlight": ["Ferrari", "Vegas"],
        "dek": "New floor and rear wing package arrives two races early.",
        "slides": [
            {"title": "What's new", "body": "Ferrari will bring a revised floor, new diffuser edges and a low-drag rear wing designed specifically for the long Las Vegas straights."},
            {"title": "Why now", "body": "The team brought the package forward after simulator data showed a clear gain in high-speed corners, where the car has struggled all season."},
            {"title": "What's next", "body": "If the upgrade works, Ferrari expect to carry the concept into next year's car. Both drivers will run it from FP1."},
        ],
        "stat": {"value": "0.2s", "label": "Expected gain per lap"},
        "question": "Can Ferrari win in Vegas?",
    }),
    ("local", {
        "series": "WRC", "tag": "RESULT", "team": "toyota",
        "headline": "Evans storms to victory in Japan",
        "highlight": ["Evans"],
        "dek": "A flawless final day seals a dominant home win for Toyota.",
        "slides": [
            {"title": "The result", "body": "Elfyn Evans won Rally Japan by 21.4 seconds, leading from Saturday morning and never giving up control on the slippery forest stages."},
            {"title": "Title fight", "body": "The win keeps the championship alive heading into the season finale, with just a handful of points separating the top two."},
        ],
        "stat": {"value": "", "label": ""},
        "question": "Who takes the title now?",
    }),
    ("generated", {
        "series": "MOTOGP", "tag": "OFFICIAL", "team": "ducati",
        "headline": "Marquez extends Ducati deal until 2028",
        "highlight": ["2028"],
        "dek": "The champion commits his future to the factory team.",
        "slides": [
            {"title": "The deal", "body": "Ducati have confirmed a two-year extension, keeping Marc Marquez in red for the start of the new technical era."},
            {"title": "Why it matters", "body": "Locking in Marquez early stops rival manufacturers from building their 2027 projects around him."},
        ],
        "stat": {"value": "2028", "label": "Contract runs until"},
        "question": "Smart move or too long?",
    }),
]

if __name__ == "__main__":
    out = config.OUTPUT_DIR / "preview"
    out.mkdir(parents=True, exist_ok=True)
    for k, (kind, c) in enumerate(SAMPLES):
        accent = render.accent_for(c)
        if kind == "local":
            bg = backgrounds.local_background(c["series"])
        else:
            bg = backgrounds.generated_background(c["series"], accent, seed=k)
        for i, im in enumerate(render.render_post(c, bg, accent)):
            im.convert("RGB").save(out / f"post{k+1}_{i+1:02d}.jpg", quality=90)
    print("gata ->", out)
