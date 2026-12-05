"""Install the animated Home hero without replacing existing custom website styles."""
import ast
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

BASE = 'backend-django/studio/'
ASSETS = 'FILES = FILES | frozenset(("home-banner.css", "home-banner.js", "home-banner.mp4", "home-banner-poster.webp"))'


def patch_webapp(source):
    if ASSETS not in source:
        anchor = '\n\n@lru_cache('
        if anchor not in source:
            raise ValueError('Static asset anchor missing')
        source = source.replace(anchor, '\n'+ASSETS+anchor, 1)
    source = source.replace('if name == "studio-intro.mp4":', 'if name in ("studio-intro.mp4", "home-banner.mp4"):', 1)
    if '"home-banner.mp4"):' not in source:
        raise ValueError('Install the login intro update first for video streaming support')
    ast.parse(source)
    return source


def patch_template(source):
    include = "{% include 'web/home_banner.html' %}"
    if include not in source:
        if '<div class="home-studio-hero">' in source:
            start = source.index('<div class="home-studio-hero">')
            end = source.index('<div class="creation-grid', start)
        elif '<div class="hero">' in source:
            start = source.index('<div class="hero">')
            end = source.index('<div class="section-heading creation-heading">', start)
        else:
            raise ValueError('Home hero anchor missing; no files changed')
        source = source[:start]+include+'\n'+source[end:]
    if 'files.home_banner_css' not in source:
        source = source.replace('</head>', '<link rel="stylesheet" href="{{ files.home_banner_css }}"></head>', 1)
    if 'files.home_banner_js' not in source:
        source = source.replace('</body>', '<script src="{{ files.home_banner_js }}" defer></script></body>', 1)
    return source


def main():
    root = Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
    patches = {BASE+'webapp.py':patch_webapp, BASE+'templates/web/app.html':patch_template}
    updates = {root/path:fn((root/path).read_text(encoding='utf-8')).encode() for path,fn in patches.items()}
    for path in ['templates/web/home_banner.html']+['static/motion_web/'+name for name in ('home-banner.css','home-banner.js','home-banner.mp4','home-banner-poster.webp')]:
        updates[root/BASE/path] = subprocess.check_output(['git','show','origin/dev:'+BASE+path])
    backup = Path.home()/'MotionMagicAi-deploy-backups'/('home-banner-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    for path,content in updates.items():
        if path.exists() and path.read_bytes()==content:
            continue
        if path.exists():
            target = backup/path.relative_to(root)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,target)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(content)
    print('Animated Home banner installed. Rebuild the api container. No environment changes or migrations.')
    if backup.exists():print('Backup:',backup)


if __name__ == '__main__':main()
