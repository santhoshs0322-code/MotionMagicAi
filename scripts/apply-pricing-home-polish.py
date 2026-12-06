"""Remove pricing videos and blend the Home banner without replacing custom UI."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

BASE = 'backend-django/studio/'


def patch_template(source, app=False):
    if 'files.responsive_css' not in source:
        raise ValueError('Install the responsive UI update first; no files changed')
    source = source.replace("{% include 'web/creation_preview.html' %}", '')
    source = source.replace('<script src="{{ files.creation_preview_js }}" defer></script>', '')
    if app:
        source = source.replace('Enter your phone number above, then continue', 'Enter your phone number, then continue')
        source = source.replace('Choose a pack below, enter your phone number', 'Choose a pack, enter your phone number')
        # Keep checkout inputs reachable while letting customers see prices first.
        anchor = '<div id="packs" class="pack-grid"></div>'
        for start, end in (('<div class="panel phone-panel">', '</div>'), ('<p class="payment-explanation">', '</p>')):
            if start not in source:
                continue
            a = source.index(start)
            b = source.index(end, a) + len(end)
            content = source[a:b]
            source = source[:a] + source[b:]
            if anchor not in source:
                raise ValueError('Credit packs anchor missing; no files changed')
            source = source.replace(anchor, anchor + content, 1)
            anchor += content
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deploy', action='store_true')
    args = parser.parse_args()
    root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
    updates = {}
    for name in ('app.html', 'pricing.html'):
        path = BASE + 'templates/web/' + name
        updates[path] = patch_template((root/path).read_text(encoding='utf-8'), name == 'app.html').encode()
    for name in ('responsive.css', 'home-banner.js'):
        path = BASE + 'static/motion_web/' + name
        updates[path] = subprocess.check_output(['git', 'show', 'origin/dev:' + path], cwd=root)
    backup = Path.home()/'MotionMagicAi-deploy-backups'/('pricing-home-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    for name, data in updates.items():
        target = root/name
        if target.exists() and target.read_bytes() == data:
            continue
        if target.exists():
            saved = backup/name
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, saved)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print('Pricing videos removed; Home video edge softened. No environment or payment changes.')
    if backup.exists():
        print('Backup:', backup)
    if args.deploy:
        subprocess.run(['docker', 'compose', '-f', 'compose.aws.yaml', 'up', '-d', '--no-deps', '--build', 'api'], cwd=root/'backend-django', check=True)


if __name__ == '__main__':
    main()
