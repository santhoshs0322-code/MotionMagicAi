"""Use the first output clip on sign-in/pricing; keep Home playback automatic."""
import ast
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess

BASE='backend-django/studio/'
ASSETS='FILES = FILES | frozenset(("showcase-video.mp4", "creation-preview.css", "creation-preview.js"))'


def patch_webapp(source):
    if ASSETS not in source:
        anchor='\n\n@lru_cache('
        if anchor not in source:raise ValueError('Static asset anchor missing')
        source=source.replace(anchor,'\n'+ASSETS+anchor,1)
    source=source.replace('if name in ("studio-intro.mp4", "home-banner.mp4"):', 'if name in ("studio-intro.mp4", "home-banner.mp4", "showcase-video.mp4"):')
    if '"showcase-video.mp4"):' not in source:raise ValueError('Apply the Home banner update first')
    ast.parse(source)
    return source


def patch_template(source, pricing=False):
    include="{% include 'web/creation_preview.html' %}"
    if include not in source:
        if pricing:
            source,count=re.subn(r'<img src="{{ files\.(?:brand_v3_hero(?:_small)?_webp|hero_webp) }}"[^>]*>',lambda _:include,source,count=1)
            if count!=1:raise ValueError('Pricing artwork anchor missing')
        else:
            anchor='<div id="paid-credit-controls">'
            if anchor not in source:raise ValueError('Credit page anchor missing')
            source=source.replace(anchor,include+anchor,1)
    if 'files.creation_preview_css' not in source:
        source=source.replace('</head>','<link rel="stylesheet" href="{{ files.creation_preview_css }}"></head>',1)
    if 'files.creation_preview_js' not in source:
        source=source.replace('</body>','<script src="{{ files.creation_preview_js }}" defer></script></body>',1)
    return source


def main():
    root=Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
    patches={BASE+'webapp.py':patch_webapp,BASE+'templates/web/app.html':patch_template,
             BASE+'templates/web/pricing.html':lambda s:patch_template(s,True)}
    updates={root/p:fn((root/p).read_text(encoding='utf-8')).encode() for p,fn in patches.items()}
    for p in ['templates/web/login_intro.html','templates/web/creation_preview.html','templates/web/home_banner.html']+[
            'static/motion_web/'+name for name in ('showcase-video.mp4','creation-preview.css','creation-preview.js','home-banner.css','home-banner.js')]:
        updates[root/BASE/p]=subprocess.check_output(['git','show','origin/dev:'+BASE+p])
    backup=Path.home()/'MotionMagicAi-deploy-backups'/('preview-video-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    for path,content in updates.items():
        if path.exists() and path.read_bytes()==content:continue
        if path.exists():
            target=backup/path.relative_to(root);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(content)
    print('Sign-in/pricing previews updated; Home controls removed. Rebuild the api container.')
    if backup.exists():print('Backup:',backup)


if __name__=='__main__':main()
