"""Apply search discovery without replacing the site's locally deployed UI."""
import ast
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess


def patch_urls(source):
    if "from studio import search_indexing" not in source:
        source = "from studio import search_indexing\n" + source
    for path, view in (("robots.txt","robots"),("sitemap.xml","sitemap")):
        route = f'    path("{path}", search_indexing.{view}),'
        if route not in source:
            if source.count("urlpatterns = [") != 1:
                raise ValueError("URL route anchor not found; no files changed.")
            source = source.replace("urlpatterns = [","urlpatterns = [\n"+route,1)
    ast.parse(source)
    return source


def patch_headers(source):
    if "return search_headers(request, response)" not in source:
        if source.count("        return response\n") != 1:
            raise ValueError("Response header anchor not found; no files changed.")
        source = source.replace("        return response\n","        from .search_indexing import search_headers\n        return search_headers(request, response)\n",1)
    ast.parse(source)
    return source


def patch_template(source, intro=False):
    include = "{% include 'web/search_metadata.html' %}"
    if include not in source:
        source, _ = re.subn(r'<meta name="description"[^>]*>',"",source,count=1)
        source, count = re.subn(r"<title>[^<]*</title>",include,source,count=1)
        if count != 1:
            raise ValueError("Page title anchor not found; no files changed.")
    if intro and "{% include 'web/search_intro.html' %}" not in source:
        anchor = '<footer class="site-footer">'
        if source.count(anchor) != 1:
            raise ValueError("Public footer anchor not found; no files changed.")
        source = source.replace(anchor,"{% include 'web/search_intro.html' %}\n"+anchor,1)
    return source


def main():
    root = Path(subprocess.check_output(["git","rev-parse","--show-toplevel"],text=True).strip())
    patches = {"backend-django/config/urls.py":patch_urls,"backend-django/studio/middleware.py":patch_headers,
        "backend-django/studio/templates/web/app.html":lambda source:patch_template(source,True),
        "backend-django/studio/templates/web/pricing.html":patch_template}
    updates = {root/path:patch((root/path).read_text(encoding="utf-8")) for path, patch in patches.items()}
    for path in ("backend-django/studio/search_indexing.py","backend-django/studio/templatetags/search_metadata.py",
                 "backend-django/studio/templates/web/search_metadata.html","backend-django/studio/templates/web/search_intro.html"):
        updates[root/path] = subprocess.check_output(["git","show","origin/dev:"+path]).decode("utf-8")
    backup = Path.home()/"MotionMagicAi-deploy-backups"/("search-indexing-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    for path, content in updates.items():
        if path.exists() and path.read_text(encoding="utf-8") == content:
            continue
        if path.exists():
            target = backup/path.relative_to(root)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,target)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(content,encoding="utf-8",newline="\n")
    print("Search discovery applied; rebuild the api container. Submit the sitemap after domain verification in Search Console.")
    if backup.exists():
        print("Backup:",backup)


if __name__ == "__main__":
    main()
