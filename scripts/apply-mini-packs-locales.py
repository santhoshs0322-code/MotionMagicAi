"""Apply mini packs/languages from origin/dev while preserving custom deployed UI.

Run git fetch origin dev first. All anchors are checked before any file is written.
This never edits .env, payment credentials, existing prices, or database records.
"""
import argparse
import ast
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

BASE = 'backend-django/'
STUDIO = BASE + 'studio/'
ASSETS = ('mini-packs.css', 'mini-packs.js', 'language.css', 'language.js', 'locales.json')
NEW_FILES = tuple(STUDIO + 'static/motion_web/' + name for name in ASSETS) + tuple(
    STUDIO + name for name in ('credit_packs.py', 'experience.py', 'localization.py', 'templates/web/mini_packs.html'))


def insert(source, before, after):
    if after in source:
        return source
    if source.count(before) != 1:
        raise ValueError('Expected one update anchor: ' + before[:80])
    return source.replace(before, after, 1)


def section(source, start, end):
    a = source.index(start)
    return source[a:source.index(end, a)]


def python_node(source, name):
    node = next(n for n in ast.parse(source).body if getattr(n, 'name', None) == name)
    return ''.join(source.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])


def prepare(read, upstream, country_proxy=False):
    updates = {p: upstream(p) for p in NEW_FILES}
    p = BASE + 'config/settings.py'
    source = read(p)
    if 'studio.localization.WebLocaleMiddleware' not in source:
        line = next(line for line in source.splitlines() if line.startswith('MIDDLEWARE ='))
        source = insert(source, line, line + '\nMIDDLEWARE += ["studio.localization.WebLocaleMiddleware"]')
    config = section(upstream(p), 'WEB_PACK_PRICES.update(', 'if PAYU_MODE not in')
    if 'ENABLE_MINI_PACKS =' not in source:
        source = insert(source, 'if PAYU_MODE not in', config + 'if PAYU_MODE not in')
    updates[p] = source

    p = BASE + 'config/urls.py'
    source = read(p)
    if 'path("api/v1/experience", public_context)' not in source:
        source = insert(source, 'urlpatterns = [', 'from studio.experience import public_context\n\nurlpatterns = [\n    path("api/v1/experience", public_context),')
    updates[p] = source

    p = STUDIO + 'webapp.py'
    source, remote = read(p), upstream(p)
    if 'mini-packs.css' not in source:
        source = insert(source, '@lru_cache(maxsize=', 'FILES = FILES | frozenset(' + repr(ASSETS) + ')\n\n@lru_cache(maxsize=')
    source = source.replace('@lru_cache(maxsize=10)', '@lru_cache(maxsize=64)', 1)
    for name in ('pricing', 'Packs'):
        source = source.replace(python_node(source, name), python_node(remote, name), 1)
    if "context(request._request)['currency'] != 'INR'" not in source:
        anchor = '        authentication.rate_limit("web-orders:" + str(request.user.pk), 10)'
        guard = '\n        from .experience import context\n        if context(request._request)[\'currency\'] != \'INR\':\n            raise Problem("International checkout is awaiting merchant approval. No payment has been created.", 503)'
        source = insert(source, anchor, anchor + guard)
    updates[p] = source

    for name in ('sync_provider_rates.py', 'sync_web_packs.py'):
        p = STUDIO + 'management/commands/' + name
        updates[p] = upstream(p)

    p = STUDIO + 'static/motion_web/app.js'
    source, remote = read(p), upstream(p)
    if 'window.MotionMiniPacks?.clear()' not in source:
        source = insert(source, 'function forgetAccount(){', 'function forgetAccount(){window.MotionMiniPacks?.clear();')
    source = source.replace('state.packs=[];state.next=null;', 'state.packs=[];state.miniOpened=false;state.next=null;')
    source = source.replace(section(source, '  async function loadPacks(){', '  async function buyPack('),
                            section(remote, '  async function loadPacks(){', '  async function buyPack('), 1)
    source = source.replace("const money = amount => new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2}).format(amount/100);",
                            'const money = (amount,currency="INR") => new Intl.NumberFormat(undefined,{style:\'currency\',currency,maximumFractionDigits:2}).format(amount/100);')
    source = source.replace("for(const node of $('packs').querySelectorAll('button'))node.disabled=false;",
                            "for(const node of $('packs').querySelectorAll('button'))node.disabled=node.dataset.packAvailable!=='true';")
    source = source.replace("text:'continue_with'}", "text:'continue_with',locale:document.documentElement.lang||'en'}")
    if "window.addEventListener('motion-language-change'" not in source:
        listener = section(remote, "  window.addEventListener('motion-language-change'", '  initialize();')
        source = insert(source, '  initialize();', listener + '  initialize();')
    updates[p] = source

    head = '<link rel="stylesheet" href="{{ files.mini_packs_css }}"><link rel="stylesheet" href="{{ files.language_css }}"><script src="{{ files.language_js }}" data-catalog="{{ files.locales_json }}" defer></script><script src="{{ files.mini_packs_js }}" defer></script>'
    entry = '<button class="explore-mini" type="button" data-explore-mini>Explore Mini Packs</button>'
    for name in ('app.html', 'pricing.html'):
        p = STUDIO + 'templates/web/' + name
        source = read(p)
        if 'files.mini_packs_css' not in source:
            source = insert(source, '</head>', head + '</head>')
        if "include 'web/mini_packs.html'" not in source:
            source = insert(source, '</body>', "{% include 'web/mini_packs.html' %}</body>")
        if name == 'app.html':
            if 'data-explore-mini' not in source:
                source = insert(source, '<h2>Choose a credit pack</h2>', '<h2>Choose a credit pack</h2>' + entry)
        else:
            if 'data-explore-mini' not in source:
                source = insert(source, '{% if not enabled %}<p class="notice">', '<div class="section-heading mini-entry-heading"><h2>Choose your credit pack</h2>' + entry + '<span class="muted">Web prices in {{ pricing_context.currency }}</span></div>\n{% if not enabled %}<p class="notice">')
            if 'pricing_context.currency == "USD"' not in source:
                source = insert(source, '{% if not enabled %}<p class="notice">', '{% if pricing_context.currency == "USD" %}<p class="notice">International checkout is awaiting PayU approval. Purchases are not available yet.</p>{% elif not enabled %}<p class="notice">')
            source = source.replace('&#8377;{{ offer.amount }}', '{{ currency_symbol }}{{ offer.amount }}')
        updates[p] = source

    if country_proxy:
        p = BASE + 'Caddyfile.aws'
        source = read(p)
        if '(motion_geo_proxy)' not in source:
            snippet = section(upstream(p), '(motion_geo_proxy)', '\n\n# Point')
            if 'reverse_proxy api:8000' not in source:
                raise ValueError('No api:8000 Caddy proxy anchor found')
            source = snippet + '\n\n' + source.replace('reverse_proxy api:8000', 'import motion_geo_proxy')
        updates[p] = source
    for p, content in updates.items():
        if p.endswith('.py'):
            ast.parse(content, filename=p)
    return updates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-country-proxy', action='store_true', help='Also install the Cloudflare country-header sanitizer; validate/reload Caddy afterwards.')
    args = parser.parse_args()
    root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
    def upstream(path):
        return subprocess.check_output(['git', 'show', 'origin/dev:' + path]).decode('utf-8')
    updates = prepare(lambda p: (root/p).read_text(encoding='utf-8'), upstream, args.with_country_proxy)
    backup = Path.home()/'MotionMagicAi-deploy-backups'/('mini-locales-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    changed = 0
    for name, content in updates.items():
        target, data = root/name, content.encode('utf-8')
        if target.exists() and target.read_bytes() == data:
            continue
        if target.exists():
            saved = backup/name
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, saved)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        changed += 1
    print(f'Mini packs and languages installed: {changed} files updated. International checkout remains disabled.')
    print('Rebuild api/worker, then run sync_provider_rates and sync_web_packs. No new feature migration.')
    if backup.exists():
        print('Backup:', backup)


if __name__ == '__main__':
    main()
