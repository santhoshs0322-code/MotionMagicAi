"""Install the login intro while preserving deployed website customizations."""
import ast
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess

BASE = "backend-django/studio/"
ASSETS = 'FILES = FILES | frozenset(("login-intro.css", "login-intro.js", "studio-intro.mp4", "studio-intro-poster.webp"))'


def patch_webapp(source):
    if ASSETS not in source:
        source = source.replace("\n\n@lru_cache(", "\n" + ASSETS + "\n\n@lru_cache(", 1)
        if ASSETS not in source:
            raise ValueError("Static asset anchor missing")
    if "from .intro_media import response as intro_response" not in source:
        anchor = "    etag = '\"'+fingerprint+'\"'"
        if anchor not in source:
            raise ValueError("Asset response anchor missing")
        source = source.replace(anchor, anchor + '\n    if name == "studio-intro.mp4":\n        from .intro_media import response as intro_response\n        return intro_response(request, STATIC/name, etag)', 1)
    ast.parse(source)
    return source


def patch_template(source):
    source, count = re.subn(r'(<main id="login"[^>]*>).*?</main>', r"\1{% include 'web/login_intro.html' %}</main>", source, count=1, flags=re.S)
    if count != 1:
        raise ValueError("Login main landmark missing; apply the web performance update first")
    if "files.login_intro_css" not in source:
        source = source.replace("</head>", '<link rel="stylesheet" href="{{ files.login_intro_css }}"></head>', 1)
    if "files.login_intro_js" not in source:
        source = source.replace("</body>", '<script src="{{ files.login_intro_js }}" defer></script></body>', 1)
    return source


def patch_css(source):
    source = re.sub(r'@font-face\s*\{[^}]*font-family\s*:\s*Jakarta;[^}]*\.ttf[^}]*\}', '', source)
    return source.replace(".media-preview img,.media-preview video{width:95px;height:108px;border-radius:12px;object-fit:cover}", ".media-preview img,.media-preview video{width:95px;height:108px;border-radius:12px;object-fit:contain;background:var(--field)}")


def patch_js(source):
    old = "renderButton($('google-button'),{theme:document.documentElement.dataset.theme==='light'?'outline':'filled_black',size:'large',shape:'pill',width:Math.min(360,$('google-button').clientWidth||320)"
    earlier = "renderButton($('google-button'),{theme:'outline',size:'large',shape:'pill',width:Math.min(360,$('google-button').clientWidth||320)"
    new = "renderButton($('google-button'),{theme:'outline',size:'large',shape:'rectangular',width:Math.max(200,Math.min(400,Math.floor(($('google-button').clientWidth||320)-10)))"
    previous = new
    new = "renderButton($('google-button'),{theme:'outline',size:'large',shape:'pill',width:Math.max(200,Math.min(400,Math.floor($('google-button').clientWidth||320)))"
    return source.replace(old, new, 1).replace(earlier, new, 1).replace(previous, new, 1)


def main():
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
    patches = {BASE + "webapp.py": patch_webapp, BASE + "templates/web/app.html": patch_template,
               BASE + "static/motion_web/app.css": patch_css, BASE + "static/motion_web/app.js": patch_js}
    updates = {root/path: patch((root/path).read_text(encoding="utf-8")).encode() for path, patch in patches.items()}
    files = ["intro_media.py", "templates/web/login_intro.html"]
    files += ["static/motion_web/"+name for name in ("login-intro.css", "login-intro.js", "studio-intro.mp4", "studio-intro-poster.webp")]
    for path in files:
        updates[root/BASE/path] = subprocess.check_output(["git", "show", "origin/dev:"+BASE+path])
    backup = Path.home()/"MotionMagicAi-deploy-backups"/("login-intro-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    for path, content in updates.items():
        if path.exists() and path.read_bytes() == content:
            continue
        if path.exists():
            target = backup/path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    for name in ("create-intro-sample.py", "create-intro-local.ps1", "publish-intro-sample.sh"):
        path = root/"scripts"/name
        if path.is_file():
            target = backup/path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            path.unlink()
    print("Login intro installed. Rebuild the api container. No environment changes or migrations.")
    if backup.exists():
        print("Backup:", backup)


if __name__ == "__main__":
    main()
