"""Append the compact web gallery rules without replacing locally deployed themes."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

relative = "backend-django/studio/static/motion_web/app.css"
marker = "/* Compact project cards v2:"
root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
source = subprocess.check_output(["git", "show", "origin/dev:" + relative]).decode("utf-8")
rules = source[source.index(marker):]
path = root / relative
original = path.read_text(encoding="utf-8")
if marker in original:
    print("Compact project cards are already applied.")
else:
    directory = Path.home() / "MotionMagicAi-deploy-backups"
    directory.mkdir(parents=True, exist_ok=True)
    backup = directory / ("app-before-compact-projects-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f") + ".css")
    shutil.copy2(path, backup)
    path.write_text(original.rstrip() + "\n\n" + rules, encoding="utf-8", newline="\n")
    print("Backup:", backup)
    print("Compact web project cards applied. Rebuild the api container.")
