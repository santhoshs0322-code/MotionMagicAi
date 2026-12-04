"""Apply first-paint fixes while retaining existing website design changes."""
import ast
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess

ASSETS = 'FILES = FILES | frozenset(("font-regular.woff2", "font-bold.woff2", "brand-v3-hero.webp", "brand-v3-hero-small.webp"))'
HERO = '<img src="{{ files.brand_v3_hero_small_webp }}" srcset="{{ files.brand_v3_hero_small_webp }} 768w, {{ files.brand_v3_hero_webp }} 1536w" sizes="(max-width:960px) calc(100vw - 48px), 50vw" width="1536" height="1024" fetchpriority="high" decoding="async" alt="An adventurer and a floating castle above the clouds">'


def patch_webapp(source):
    if ASSETS not in source:
        previous = 'FILES = FILES | frozenset(("font-regular.woff2", "font-bold.woff2"))'
        if previous in source:
            source = source.replace(previous,ASSETS,1)
        else:
            anchor = "\n\n@lru_cache("
            if source.count(anchor) != 1:
                raise ValueError("Static file anchor not found; no files changed.")
            source = source.replace(anchor,"\n"+ASSETS+"\n"+anchor,1)
    ast.parse(source)
    return source


def patch_headers(source):
    if "return performance_headers(request," not in source:
        if "        return search_headers(request, response)" in source:
            source = source.replace("        return search_headers(request, response)","        from .web_performance import performance_headers\n        return performance_headers(request, search_headers(request, response))",1)
        elif source.count("        return response\n") == 1:
            source = source.replace("        return response\n","        from .web_performance import performance_headers\n        return performance_headers(request, response)\n",1)
        else:
            raise ValueError("Response header anchor not found; no files changed.")
    ast.parse(source)
    return source


def patch_template(source, studio=False):
    source = source.replace('<script src="{{ files.theme_js }}"></script>',"",1)
    include = "{% include 'web/performance_head.html' %}"
    if include not in source:
        if source.count("</head>") != 1:
            raise ValueError("Document head not found; no files changed.")
        source = source.replace("</head>",include+"</head>",1)
    if studio:
        source = source.replace('<div id="startup" class="startup"','<div id="startup" class="startup{% if not request.COOKIES.motion_web_session %} hidden{% endif %}"',1)
        if '<section id="login"' in source:
            start = source.index('<section id="login"')
            end = source.index("</section>",start)+len("</section>")
            login = source[start:end].replace('<section id="login" class="login hidden"','<main id="login" class="login{% if request.COOKIES.motion_web_session %} hidden{% endif %}"',1)
            login = login[:-len("</section>")]+"</main>"
            source = source[:start]+login+source[end:]
        source,count = re.subn(r'(<div class="login-art">)<img\b[^>]*>',lambda match:match.group(1)+HERO,source,count=1)
        if count != 1:
            raise ValueError("Login image anchor not found; no files changed.")
        start = source.index('<div id="studio"')
        def lazy_art(match):
            tag = match.group(0)
            if "files.brand_v3_" not in tag:
                return tag
            tag = re.sub(r' loading="[^"]*"',"",tag).replace(' fetchpriority="high"',"")
            return tag[:-1]+' loading="lazy">'
        source = source[:start]+re.sub(r"<img\b[^>]*>",lazy_art,source[start:])
    else:
        source,count = re.subn(r'<img src="{{ files\.(?:brand_v3_hero(?:_small)?_webp|hero_webp) }}"[^>]*>',lambda _:HERO,source,count=1)
        if count != 1:
            raise ValueError("Pricing image anchor not found; no files changed.")
    return source


def main():
    root = Path(subprocess.check_output(["git","rev-parse","--show-toplevel"],text=True).strip())
    patches = {"backend-django/studio/webapp.py":patch_webapp,"backend-django/studio/middleware.py":patch_headers,
        "backend-django/studio/templates/web/app.html":lambda source:patch_template(source,True),
        "backend-django/studio/templates/web/pricing.html":patch_template}
    updates = {root/path:patch((root/path).read_text(encoding="utf-8")).encode() for path, patch in patches.items()}
    files = ["backend-django/studio/web_performance.py","backend-django/studio/templatetags/performance_assets.py",
        "backend-django/studio/templates/web/performance_head.html"]
    files += ["backend-django/studio/static/motion_web/"+name for name in
        ("font-regular.woff2","font-bold.woff2","brand-v3-hero.webp","brand-v3-hero-small.webp")]
    for path in files:
        updates[root/path] = subprocess.check_output(["git","show","origin/dev:"+path])
    backup = Path.home()/"MotionMagicAi-deploy-backups"/("web-performance-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    for path, content in updates.items():
        if path.exists() and path.read_bytes() == content:
            continue
        if path.exists():
            target = backup/path.relative_to(root)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,target)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(content)
    print("Web performance fixes applied; rebuild the api container.")
    if backup.exists():
        print("Backup:",backup)


if __name__ == "__main__":
    main()
