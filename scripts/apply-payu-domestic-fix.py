"""Fix domestic PayU currency requests and synchronize configured Mini Packs.

Fetch origin/dev first. This preserves the deployed UI, prices in .env and
existing payments. --deploy rebuilds the API and runs sync_web_packs.
"""
import argparse
import ast
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

BASE = 'backend-django/studio/'


def replace_checkout(source, remote):
    def span(value):
        item = next(node for node in ast.parse(value).body if isinstance(node, ast.FunctionDef) and node.name == 'checkout_fields')
        lines = value.splitlines(keepends=True)
        return lines, item.lineno-1, item.end_lineno
    lines, start, end = span(source)
    updated, a, b = span(remote)
    result = ''.join(lines[:start]+updated[a:b]+lines[end:])
    ast.parse(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deploy', action='store_true')
    args = parser.parse_args()
    root = Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
    def upstream(path):
        return subprocess.check_output(['git','show','origin/dev:'+path],cwd=root).decode('utf-8')
    path = BASE+'web_payments.py'
    updates = {path:replace_checkout((root/path).read_text(encoding='utf-8'),upstream(path))}
    for name in ('credit_packs.py','management/commands/sync_web_packs.py'):
        updates[BASE+name] = upstream(BASE+name)
    backup = Path.home()/'MotionMagicAi-deploy-backups'/('payu-domestic-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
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
    print('Removed multi-currency fields from standard INR PayU checkout. Server payment verification retained.')
    if backup.exists():
        print('Backup:',backup)
    if args.deploy:
        cwd = root/'backend-django'
        compose = ['docker','compose','-f','compose.aws.yaml']
        subprocess.run(compose+['up','-d','--no-deps','--build','api'],cwd=cwd,check=True)
        subprocess.run(compose+['exec','-T','api','python','manage.py','sync_web_packs','--mini-only'],cwd=cwd,check=True)
        check = "from django.conf import settings; from studio.models import WebCreditPack; print('Mini pack switch:',settings.ENABLE_MINI_PACKS); print(list(WebCreditPack.objects.filter(slug__in=['web-80','web-200']).values('slug','credits','amount_paise','enabled')))"
        subprocess.run(compose+['exec','-T','api','python','manage.py','shell','-c',check],cwd=cwd,check=True)


if __name__=='__main__':
    main()
