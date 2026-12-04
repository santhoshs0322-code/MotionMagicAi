"""Deploy daily registration counts while preserving existing owner-panel changes."""
import ast
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess


def patch_owner(source):
    if "from .registration_metrics import registration_summary" not in source:
        anchor = "from . import finance, fal_billing"
        if source.count(anchor) != 1:
            raise ValueError("Owner import anchor not found; no files changed.")
        source = source.replace(anchor, anchor+"\nfrom .registration_metrics import registration_summary",1)
    old_call = '"registrations": registration_summary(filters)'
    new_call = '"registrations": registration_summary(filters, request.GET.get("user_page", 1))'
    if new_call not in source:
        if old_call in source:
            source = source.replace(old_call, new_call, 1)
        else:
            anchor = '"billing_configured": fal_billing.configured()})'
            if source.count(anchor) != 1:
                raise ValueError("Dashboard context anchor not found; no files changed.")
            source = source.replace(anchor, '"billing_configured": fal_billing.configured(),\n        '+new_call+'})',1)
    ast.parse(source)
    return source


def main():
    root = Path(subprocess.check_output(["git","rev-parse","--show-toplevel"],text=True).strip())
    owner = root / "backend-django/studio/owner.py"
    dashboard = root / "backend-django/studio/templates/owner/dashboard.html"
    template = dashboard.read_text(encoding="utf-8")
    include = "{% include 'owner/new_users.html' %}"
    if include not in template:
        anchor = "{% include 'owner/filters.html' %}"
        if template.count(anchor) != 1:
            raise ValueError("Dashboard template anchor not found; no files changed.")
        template = template.replace(anchor,anchor+"\n"+include,1)
    updates = {owner:patch_owner(owner.read_text(encoding="utf-8")),dashboard:template}
    for relative in ("backend-django/studio/registration_metrics.py","backend-django/studio/templates/owner/new_users.html"):
        updates[root/relative] = subprocess.check_output(["git","show","origin/dev:"+relative]).decode("utf-8")
    backup = Path.home()/"MotionMagicAi-deploy-backups"/("owner-new-users-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    changed = False
    for path, content in updates.items():
        if path.exists() and path.read_text(encoding="utf-8") == content:
            continue
        if path.exists():
            target = backup/path.relative_to(root)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,target)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content,encoding="utf-8",newline="\n")
        changed = True
    print("Owner new-user report applied. Rebuild the api container." if changed else "Owner new-user report already applied.")
    if backup.exists():
        print("Backup:",backup)


if __name__ == "__main__":
    main()
