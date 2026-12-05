"""Install reviewed security changes from origin/dev, preserving deployed UI.

Fetch origin/dev first. No migrations or secret rotation. --configure-caddy
discovers the shared Docker ingress subnet and updates only proxy/rate settings.
--deploy rebuilds, reloads and checks the services after making backups.
"""
import argparse
import ast
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

BASE = 'backend-django/'
STUDIO = BASE + 'studio/'


def section(source, start, end):
    a = source.index(start)
    return source[a:source.index(end, a)]


def insert(source, before, after):
    if after in source:
        return source
    if source.count(before) != 1:
        raise ValueError('Expected one update anchor: ' + before[:80])
    return source.replace(before, after, 1)


def node(source, name):
    item = next(n for n in ast.parse(source).body if getattr(n, 'name', None) == name)
    start = min([item.lineno] + [d.lineno for d in getattr(item, 'decorator_list', [])])
    return ''.join(source.splitlines(keepends=True)[start-1:item.end_lineno])


def peer_patch(source, marker, owner=False):
    if 'from .request_security import rate_identity' in source:
        return source
    start = source.index('        peer = request.META.get("REMOTE_ADDR", "unknown")')
    end = source.index(marker, start)
    replacement = '        from .request_security import rate_identity\n        peer = rate_identity(request)\n'
    if owner:
        replacement = '        from .request_security import rate_identity\n        try:\n            peer = rate_identity(request)\n        except Problem:\n            return HttpResponse("Invalid proxy routing.", status=400)\n'
    return source[:start] + replacement + source[end:]


def prepare(read, upstream):
    copies = ('request_security.py', 'play_notifications.py', 'errors.py', 'storage.py', 'reference_media.py',
              'experience.py', 'management/commands/security_posture.py')
    updates = {STUDIO+p: upstream(STUDIO+p) for p in copies}
    for name in ('requirements.in', 'requirements.lock'):
        updates[BASE+name] = upstream(BASE+name)

    p = BASE + 'config/settings.py'
    source, remote = read(p), upstream(p)
    if 'import ipaddress' not in source:
        source = insert(source, 'import re\n', 'import re\nimport ipaddress\n')
    source = source.replace('("none", "alb", "render"):', '("none", "alb", "render", "caddy"):')
    source = source.replace('must be none, alb or render', 'must be none, alb, render or caddy')
    if 'TRUSTED_PROXY_NETWORKS =' not in source:
        settings = section(remote, 'try:\n    TRUSTED_PROXY_NETWORKS', 'ALLOWED_HOSTS =')
        source = insert(source, 'ALLOWED_HOSTS =', settings + 'ALLOWED_HOSTS =')
    if 'studio.request_security.RequestSecurityMiddleware' not in source:
        source = insert(source, 'ROOT_URLCONF =', 'MIDDLEWARE.insert(0, "studio.request_security.RequestSecurityMiddleware")\nROOT_URLCONF =')
    if 'studio.request_security.OwnerRequestMiddleware' not in source:
        source = insert(source, 'ROOT_URLCONF =', 'MIDDLEWARE.insert(MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware")+1, "studio.request_security.OwnerRequestMiddleware")\nROOT_URLCONF =')
    if 'OWNER_ALLOWED_NETWORKS =' not in source:
        settings = section(remote, 'try:\n    OWNER_ALLOWED_NETWORKS', 'SESSION_COOKIE_NAME =')
        source = insert(source, 'SESSION_COOKIE_NAME =', settings + 'SESSION_COOKIE_NAME =')
    source = source.replace('if PROXY_MODE in ("alb", "render"):', 'if PROXY_MODE in ("alb", "render", "caddy"):')
    updates[p] = source

    p = STUDIO + 'authentication.py'
    source, remote = read(p), upstream(p)
    if 'def lock_active(' not in source:
        source = insert(source, 'def issue_token(', node(remote, 'lock_active') + '\n\ndef issue_token(')
    for name in ('rotate_refresh', 'MotionAuthentication', 'rate_limit'):
        source = source.replace(node(source, name), node(remote, name), 1)
    updates[p] = source

    p = STUDIO + 'middleware.py'
    source = read(p)
    if 'Permissions-Policy' not in source:
        anchor = '        response = blocked if blocked is not None else self.get_response(request)'
        source = insert(source, anchor, anchor + '\n        response["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self), payment=(self)"\n        response["Cross-Origin-Resource-Policy"] = "same-site"')
    start = source.index('if request.path == "/" or request.path.startswith("/app/"):')
    end = source.index('if request.path.startswith("/owner/"):', start)
    source = source[:start] + source[start:end].replace('response["Referrer-Policy"] = "same-origin"', 'response["Referrer-Policy"] = "strict-origin-when-cross-origin"') + source[end:]
    updates[p] = source

    p = STUDIO + 'views.py'
    source = peer_patch(read(p), '        authentication.rate_limit("login:')
    source = source.replace(node(source, 'PlayNotifications'), node(upstream(p), 'PlayNotifications'), 1)
    updates[p] = source
    p = STUDIO + 'web_auth.py'
    updates[p] = peer_patch(read(p), '        authentication.rate_limit("web-login:')
    p = STUDIO + 'owner.py'
    source = peer_patch(read(p), '        try:\n            rate_limit("owner-login:', owner=True)
    old = '            return HttpResponse("Login temporarily unavailable. Retry later.", status=error.status_code)'
    new = '            response = HttpResponse("Login temporarily unavailable. Retry later.", status=error.status_code)\n            if error.wait:\n                response["Retry-After"] = str(error.wait)\n            return response'
    if old in source:
        source = insert(source, old, new)
    updates[p] = source
    p = STUDIO + 'web_access.py'
    source = read(p)
    if 'from .request_security import rate_identity' not in source:
        a = source.index('    peer = request.META.get("REMOTE_ADDR", "unknown")')
        b = source.index('    try:\n        rate_limit("web-test-gate:', a)
        source = source[:a] + '    from .request_security import rate_identity\n    try:\n        peer = rate_identity(request)\n    except Problem:\n        return HttpResponse("Invalid proxy routing.", status=400, content_type="text/plain")\n' + source[b:]
    updates[p] = source

    p = STUDIO + 'services.py'
    source = read(p).replace('from .account_lifecycle import lock_active', 'from .authentication import lock_active')
    if 'from .authentication import lock_active' not in source:
        anchor = 'def submit_job(account, quote_id, key, asset_id=None, reference_image_ids=None):'
        source = insert(source, anchor, anchor + '\n    from .authentication import lock_active\n    account = lock_active(account)')
    updates[p] = source
    p = STUDIO + 'web_payments.py'
    source = read(p).replace('from .account_lifecycle import lock_active', 'from .authentication import lock_active')
    if 'from .authentication import lock_active' not in source:
        anchor = '        with transaction.atomic():\n            return WebPayment.objects.create('
        source = insert(source, anchor, '        with transaction.atomic():\n            from .authentication import lock_active\n            account = lock_active(account)\n            return WebPayment.objects.create(')
    source = source.replace('phone=order.phone, udf1=', 'phone=order.phone, transactionCurrency="INR", udf1=')
    if 'wrong_currency =' not in source:
        old = '    if any(result.get(k) != value for k, value in expected.items()) or result.get("currency", "INR") != "INR":'
        new = '    wrong_currency = any(result[key] != "INR" for key in ("currency", "transactionCurrency", "transaction_currency") if key in result)\n    if any(result.get(k) != value for k, value in expected.items()) or wrong_currency:'
        source = insert(source, old, new)
    updates[p] = source

    p = BASE + 'Caddyfile.aws'
    source, remote = read(p), upstream(p)
    if not all(value in source for value in ('max_header_size 16KB', 'read_header 10s', 'read_body 120s')):
        global_options = section(remote, '{\n', '# The API port')
        if source.lstrip().startswith('{'):
            if re.search(r'\bservers\s*\{', source):
                raise ValueError('Review the custom Caddy servers block before applying this update.')
            source = source.replace('{', '{\n' + global_options[global_options.index('\n')+1:global_options.rfind('}')], 1)
        else:
            source = global_options + source
    if '(motion_geo_proxy)' not in source:
        if 'reverse_proxy api:8000' not in source:
            raise ValueError('Caddy api:8000 proxy anchor is missing')
        snippet = section(remote, '(motion_geo_proxy)', '\n\n# Point')
        source = source.replace('reverse_proxy api:8000', 'import motion_geo_proxy')
        source = insert(source, '# Point', snippet + '\n\n# Point')
    elif 'request_header -X-Motion-Client-IP' not in source:
        prefix = section(remote, '    route {\n', '        request_header -X-Motion-Country')
        source = insert(source, '    route {\n', prefix)
    updates[p] = source

    p = BASE + 'compose.aws.yaml'
    source, remote = read(p), upstream(p)
    if 'x-runtime-security:' not in source:
        runtime = section(remote, 'x-runtime-security:', 'services:')
        source = insert(source, 'services:', runtime + 'services:')
    for name in ('setup', 'api', 'worker', 'payments', 'web'):
        match = re.search(r'^  '+name+r':\s*$', source, re.M)
        if not match:
            raise ValueError('Compose service missing: ' + name)
        a = match.end()
        following = re.search(r'^  [A-Za-z_-]+:', source[a:], re.M)
        b = a + following.start() if following else len(source)
        existing = source[a:b]
        if '<<: *runtime-security' not in existing:
            if any(word in existing for word in ('security_opt:', 'cap_drop:', 'logging:')):
                raise ValueError('Review custom Compose security settings for ' + name)
            values = '\n    <<: *runtime-security'
            if name=='web':
                values += '\n    cap_add: [NET_BIND_SERVICE]'
            source = source[:a] + values + source[a:]
    updates[p] = source
    p = BASE + '.dockerignore'
    source = read(p)
    additions = [line for line in upstream(p).splitlines() if line and line not in source.splitlines()]
    updates[p] = source.rstrip()+'\n'+'\n'.join(additions)+'\n' if additions else source
    for name, content in updates.items():
        if name.endswith('.py'):
            ast.parse(content, filename=name)
    return updates


def docker_networks(directory):
    compose = ['docker','compose','-f','compose.aws.yaml']
    def output(args):
        return subprocess.check_output(args, cwd=directory, stderr=subprocess.DEVNULL, text=True).strip()
    shared = None
    for service in ('api','web'):
        identifier = output(compose + ['ps','-q',service])
        if not identifier:
            raise ValueError('Start the existing api and web containers before configuring Caddy.')
        networks = json.loads(output(['docker','inspect','--format','{{json .NetworkSettings.Networks}}',identifier]))
        shared = set(networks) if shared is None else shared.intersection(networks)
    cidrs = set()
    for name in sorted(shared or []):
        config = json.loads(output(['docker','network','inspect','--format','{{json .IPAM.Config}}',name]))
        for item in config:
            if item.get('Subnet'):
                network = ipaddress.ip_network(item['Subnet'])
                if not network.is_private or not network.prefixlen:
                    raise ValueError('Expected a private shared Docker ingress network.')
                cidrs.add(str(network))
    if not cidrs:
        raise ValueError('No shared private api/web Docker network found.')
    return ','.join(sorted(cidrs))


def configure_environment(text, cidrs):
    values = {'MOTION_AI_PROXY_MODE':'caddy', 'MOTION_AI_TRUSTED_PROXY_CIDRS':cidrs,
              'MOTION_AI_EDGE_RATE_LIMIT_ENABLED':'true','MOTION_AI_SSL_REDIRECT':'true'}
    pattern = re.compile(r'^\s*(?:export\s+)?('+'|'.join(values)+r')\s*=')
    lines = [line for line in text.splitlines() if not pattern.match(line)]
    return '\n'.join(lines).rstrip()+'\n'+'\n'.join(k+'='+v for k,v in values.items())+'\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--configure-caddy', action='store_true')
    parser.add_argument('--deploy', action='store_true')
    args = parser.parse_args()
    root = Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
    def upstream(path):
        return subprocess.check_output(['git','show','origin/dev:'+path]).decode('utf-8')
    updates = prepare(lambda p:(root/p).read_text(encoding='utf-8'), upstream)
    if args.configure_caddy:
        cidrs = docker_networks(root/BASE)
        updates[BASE+'.env'] = configure_environment((root/BASE/'.env').read_text(encoding='utf-8'), cidrs)
    backup = Path.home()/'MotionMagicAi-deploy-backups'/('security-'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'))
    changed = 0
    for name, content in updates.items():
        target, data = root/name, content.encode('utf-8')
        target.resolve().relative_to(root.resolve())
        if target.exists() and target.read_bytes()==data:
            continue
        if target.exists():
            saved = backup/name
            saved.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            shutil.copy2(target,saved)
            if name.endswith('/.env'):
                saved.chmod(0o600)
        target.parent.mkdir(parents=True,exist_ok=True)
        temporary = target.with_name(target.name+'.security-update.tmp')
        temporary.write_bytes(data)
        temporary.chmod(0o600 if name.endswith('/.env') else 0o644)
        os.replace(temporary,target)
        changed += 1
    print(f'Security hardening prepared: {changed} files updated. No payment prices, credentials or migrations changed.')
    if backup.exists():
        print('Backup:',backup)
    if not args.deploy:
        print('Rebuild/recreate the affected services and validate/reload Caddy before switching to proxy mode caddy.')
        return
    directory = root/BASE
    compose = ['docker','compose','-f','compose.aws.yaml']
    payment_running = subprocess.check_output(compose+['ps','--status','running','--services','payments'],cwd=directory,text=True).strip()=='payments'
    commands = [compose+['exec','-T','web','caddy','validate','--config','/etc/caddy/Caddyfile','--adapter','caddyfile'],
                compose+['exec','-T','web','caddy','reload','--config','/etc/caddy/Caddyfile','--adapter','caddyfile'],
                compose+['--profile','web-payments','build','--pull','--no-cache','api','worker','payments','setup'],
                compose+['up','-d','--no-deps','api','worker','web']]
    if payment_running:
        commands.append(compose+['--profile','web-payments','up','-d','--no-deps','payments'])
    commands += [compose+['exec','-T','api','python','manage.py','check','--deploy'],
                 compose+['ps']]
    for command in commands:
        subprocess.run(command,cwd=directory,check=True)


if __name__=='__main__':
    main()
