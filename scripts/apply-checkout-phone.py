"""Install the web purchase phone popup while preserving the existing studio UI."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

BASE = 'backend-django/studio/static/motion_web/'


def patch_javascript(source, remote):
    if 'const abortFromCaller=' not in source:
        anchor = 'const controller=new AbortController(), epoch=state.epoch;'
        addition = "\n    const abortFromCaller=()=>controller.abort();\n    if(options.signal){if(options.signal.aborted)controller.abort();else options.signal.addEventListener('abort',abortFromCaller,{once:true});}"
        if source.count(anchor) != 1:
            raise ValueError('Request cancellation anchor changed; no files changed')
        source = source.replace(anchor, anchor+addition, 1)
        source = source.replace('} finally {clearTimeout(timer);state.requests.delete(controller);}', "} finally {clearTimeout(timer);state.requests.delete(controller);options.signal?.removeEventListener('abort',abortFromCaller);}", 1)
    if 'function forgetAccount(){clearCheckoutPhone();' not in source:
        source = source.replace('function forgetAccount(){', 'function forgetAccount(){clearCheckoutPhone();', 1)
    source = source.replace("document.querySelector('.phone-panel').classList.toggle('hidden',!catalog.enabled);", "document.querySelector('.phone-panel').classList.add('hidden');")
    start = source.index('  let checkoutPhone=null;') if '  let checkoutPhone=null;' in source else source.index('  async function buyPack(')
    end = source.index('  function renderOrders(', start)
    a = remote.index('  let checkoutPhone=null;')
    b = remote.index('  function renderOrders(', a)
    return source[:start]+remote[a:b]+source[end:]


def prepare(read, upstream):
    path = BASE+'app.js'
    updates = {path:patch_javascript(read(path),upstream(path))}
    for name in ('mini-packs.js','square-packs.css'):
        updates[BASE+name] = upstream(BASE+name)
    return updates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deploy', action='store_true')
    args = parser.parse_args()
    root = Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
    def upstream(path):
        return subprocess.check_output(['git','show','origin/dev:'+path],cwd=root).decode('utf-8')
    updates = prepare(lambda path:(root/path).read_text(encoding='utf-8'),upstream)
    backup = Path.home()/'MotionMagicAi-deploy-backups'/('checkout-phone-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    for name, content in updates.items():
        target,data = root/name,content.encode('utf-8')
        if target.exists() and target.read_bytes()==data:
            continue
        if target.exists():
            saved = backup/name
            saved.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(target,saved)
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
    print('Web phone checkout popup installed. No environment, database, prices or Android changes.')
    if backup.exists():
        print('Backup:',backup)
    if args.deploy:
        subprocess.run(['docker','compose','-f','compose.aws.yaml','up','-d','--no-deps','--build','api'],cwd=root/'backend-django',check=True)


if __name__=='__main__':
    main()
