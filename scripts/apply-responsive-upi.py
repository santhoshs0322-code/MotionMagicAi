"""Apply the responsive UI/UPI patch while preserving the VPS's custom studio UI.

Fetch origin/dev first. --deploy rebuilds only the API serving the website.
No environment variables, payment prices, migrations or workers are changed.
"""
import argparse
import ast
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

BASE = 'backend-django/studio/'


def prepare(read, upstream):
    updates = {}
    path = BASE + 'webapp.py'
    source = read(path)
    if '"responsive.css"' not in source:
        anchor = '\n@lru_cache(maxsize=64)\ndef version('
        if anchor not in source:
            raise ValueError('Missing asset registry anchor; no files changed')
        source = source.replace(anchor, '\nFILES = FILES | frozenset(("responsive.css",))\n' + anchor, 1)
    ast.parse(source)
    updates[path] = source
    for name in ('app.html', 'pricing.html'):
        path = BASE + 'templates/web/' + name
        source = read(path)
        if 'files.responsive_css' not in source:
            if '</head>' not in source:
                raise ValueError('Missing HTML head; no files changed')
            source = source.replace('</head>', '<link rel="stylesheet" href="{{ files.responsive_css }}"></head>', 1)
        updates[path] = source
    path = BASE + 'templates/web/checkout.html'
    source = read(path)
    if 'name="enforce_paymethod" value="upi"' not in source:
        anchor = '<button type="submit">Continue to PayU</button>'
        if source.count(anchor) != 1:
            raise ValueError('Checkout button changed; no files changed')
        source = source.replace(anchor, '<div class="payment-options"><button type="submit" name="enforce_paymethod" value="upi">Pay with UPI</button><button type="submit" class="other-payment">Cards &amp; other methods</button></div><p class="payment-help">UPI apps or QR payment are shown by PayU where available. Choose other methods for cards, net banking and wallets.</p>')
        source = source.replace('</style>', '.payment-options{display:grid;gap:12px}.payment-options button{width:100%;font:inherit;font-weight:700}.payment-options .other-payment{background:var(--panel);border:1px solid var(--line);color:var(--text)}.payment-help{font-size:13px;line-height:1.6}</style>', 1)
    updates[path] = source
    path = BASE + 'static/motion_web/responsive.css'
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
    backup = Path.home()/'MotionMagicAi-deploy-backups'/('responsive-upi-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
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
    print('Responsive layouts and PayU UPI choice installed. Existing design and Android Play billing preserved.')
    if backup.exists():
        print('Backup:', backup)
    if args.deploy:
        subprocess.run(['docker', 'compose', '-f', 'compose.aws.yaml', 'up', '-d', '--no-deps', '--build', 'api'], cwd=root/'backend-django', check=True)


if __name__ == '__main__':
    main()
