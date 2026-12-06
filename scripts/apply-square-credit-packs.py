"""Install square coin pricing cards without replacing the existing custom UI."""
import argparse
import ast
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

BASE = 'backend-django/studio/'


def patch_javascript(source):
    if "art.setAttribute('aria-hidden','true')" not in source:
        anchor = "          const card=text('article','','pack-card'+(pack.credits===10000?' featured-pack':''));"
        if source.count(anchor) != 1:
            raise ValueError('Unexpected pack renderer; no files changed')
        source = source.replace(anchor, anchor + "\n          const art=text('span','','pack-coins');art.setAttribute('aria-hidden','true');art.append(document.createElement('i'),document.createElement('i'));card.append(art);\n          const logo=document.createElement('img');logo.className='pack-brand';logo.alt='';logo.src=document.querySelector('.public-brand img,.brand img').src;card.append(logo);", 1)
    return source


def prepare(read, upstream):
    updates = {}
    path = BASE + 'webapp.py'
    source = read(path)
    if '"square-packs.css"' not in source:
        anchor = '\n@lru_cache(maxsize=64)\ndef version('
        if source.count(anchor) != 1:
            raise ValueError('Asset registry changed; no files changed')
        source = source.replace(anchor, '\nFILES = FILES | frozenset(("square-packs.css",))\n' + anchor, 1)
    ast.parse(source)
    updates[path] = source
    for name in ('app.html', 'pricing.html'):
        path = BASE + 'templates/web/' + name
        source = read(path)
        if 'files.square_packs_css' not in source:
            source = source.replace('</head>', '<link rel="stylesheet" href="{{ files.square_packs_css }}"></head>', 1)
        if name == 'pricing.html':
            source = source.replace('<span class="pack-orb" aria-hidden="true">&#10022;</span>', '<span class="pack-coins" aria-hidden="true"><i></i><i></i></span><img class="pack-brand" src="{{ files.logo_webp }}" alt="">')
        updates[path] = source
    path = BASE + 'static/motion_web/app.js'
    updates[path] = patch_javascript(read(path))
    path = BASE + 'static/motion_web/square-packs.css'
    updates[path] = upstream(path)
    return updates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deploy', action='store_true')
    args = parser.parse_args()
    root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
    def upstream(path):
        return subprocess.check_output(['git', 'show', 'origin/dev:' + path], cwd=root).decode('utf-8')
    updates = prepare(lambda path: (root/path).read_text(encoding='utf-8'), upstream)
    backup = Path.home()/'MotionMagicAi-deploy-backups'/('square-packs-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    for name, content in updates.items():
        target = root/name
        data = content.encode('utf-8')
        if target.exists() and target.read_bytes() == data:
            continue
        if target.exists():
            saved = backup/name
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, saved)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print('Square coin pricing cards installed. Existing amounts, credits and payment verification preserved.')
    if backup.exists():
        print('Backup:', backup)
    if args.deploy:
        subprocess.run(['docker', 'compose', '-f', 'compose.aws.yaml', 'up', '-d', '--no-deps', '--build', 'api'], cwd=root/'backend-django', check=True)


if __name__ == '__main__':
    main()
