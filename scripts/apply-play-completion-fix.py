"""Install the Google Play completion retry fix without changing UI or settings."""
import argparse
import ast
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

PATH = 'backend-django/studio/billing.py'


def replace_function(source, remote, name):
    def span(value):
        node = next(n for n in ast.parse(value).body if isinstance(n,ast.FunctionDef) and n.name==name)
        return value.splitlines(keepends=True),node.lineno-1,node.end_lineno
    lines,a,b = span(source)
    updated,x,y = span(remote)
    return ''.join(lines[:a]+updated[x:y]+lines[b:])


def patch(source, remote):
    if 'import logging' not in source:
        source = source.replace('from datetime import datetime\n','from datetime import datetime\nimport logging\n',1)
    if 'log = logging.getLogger(__name__)' not in source:
        source = source.replace('\ndef cipher():','\nlog = logging.getLogger(__name__)\n\ndef cipher():',1)
    for name in ('play_request','verify_purchase','reconcile_purchase'):
        source = replace_function(source,remote,name)
    ast.parse(source)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deploy',action='store_true')
    args = parser.parse_args()
    root = Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
    target = root/PATH
    remote = subprocess.check_output(['git','show','origin/dev:'+PATH],cwd=root).decode('utf-8').replace('\r\n','\n')
    data = patch(target.read_text(encoding='utf-8'),remote).encode('utf-8')
    if target.read_bytes()!=data:
        backup = Path.home()/'MotionMagicAi-deploy-backups'/('play-completion-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))/PATH
        backup.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(target,backup)
        target.write_bytes(data)
        print('Backup:',backup)
    print('Play completion retry fix installed. Credits remain server-verified and idempotent.')
    if args.deploy:
        subprocess.run(['docker','compose','-f','compose.aws.yaml','up','-d','--no-deps','--build','api'],cwd=root/'backend-django',check=True)


if __name__=='__main__':
    main()
