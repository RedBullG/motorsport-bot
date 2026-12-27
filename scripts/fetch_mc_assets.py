"""Materiale pentru episodul Monte Carlo: relief Alpi/Provence (AWS Terrain Tiles, z9) + candidați foto Commons."""
import sys, subprocess
sys.argv = [sys.argv[0]]
import importlib.util
spec = importlib.util.spec_from_file_location("fa", "scripts/fetch_longform_assets.py")
fa = importlib.util.module_from_spec(spec); spec.loader.exec_module(fa)
import json, shutil
from pathlib import Path
out = Path("assets/longform")
fa.dem(z=9, lon0=4.6, lon1=8.0, lat0=43.35, lat1=45.35)
shutil.move(out / "dem_morocco.png", out / "dem_alps.png")
shutil.move(out / "dem_morocco.json", out / "dem_alps.json")
# candidați foto (fără căutare: categorii)
subprocess.run([sys.executable, "scripts/fetch_photo_candidates.py",
                "Category:Rallye Monte-Carlo 2023", "Category:Rallye Monte-Carlo 2024", "Category:Rallye Monte-Carlo 2025",
                "Category:Rallye Monte-Carlo 2022", "Category:Col de Turini", "Category:Rallye Monte-Carlo 2019"], check=True)
c = Path("assets/longform/candidates")
if c.exists():
    shutil.rmtree(out / "candidates_mc", ignore_errors=True)
    shutil.move(str(c), out / "candidates_mc")
