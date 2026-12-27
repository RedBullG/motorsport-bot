"""Materiale pentru episodul Monte Carlo: relief Alpi/Provence (AWS Terrain Tiles, z9) + candidați foto Commons."""
import sys, subprocess
sys.argv = [sys.argv[0]]
import importlib.util
spec = importlib.util.spec_from_file_location("fa", "scripts/fetch_longform_assets.py")
fa = importlib.util.module_from_spec(spec); spec.loader.exec_module(fa)
import json, shutil
from pathlib import Path
out = Path("assets/longform")
# candidați foto (fără căutare: categorii)
subprocess.run([sys.executable, "scripts/fetch_photo_candidates.py",
                "Category:2024 Monte Carlo Rally", "Category:2023 Monte Carlo Rally", "Category:2025 Monte Carlo Rally",
                "Category:2022 Monte Carlo Rally", "Category:2019 Monte Carlo Rally", "Category:2018 Monte Carlo Rally",
                "Category:Monte Carlo Rally"], check=True)
c = Path("assets/longform/candidates")
if c.exists():
    shutil.rmtree(out / "candidates_mc2", ignore_errors=True)
    shutil.move(str(c), out / "candidates_mc2")
