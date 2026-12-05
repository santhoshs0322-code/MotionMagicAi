"""Read-only deployment checks. Never print secrets, tokens or connection URLs."""
import json
from urllib.parse import urlsplit, parse_qs

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Report runtime security settings without exposing credentials. Optional S3 checks are read-only.'

    def add_arguments(self, parser):
        parser.add_argument('--json', action='store_true', dest='as_json')
        parser.add_argument('--strict', action='store_true', help='Exit nonzero for failed mandatory checks.')
        parser.add_argument('--check-cloud', action='store_true', help='Read S3 public-access-block and public-policy status; never changes the bucket.')

    def handle(self, *args, **options):
        checks = []
        def check(name, passed, message, mandatory=True):
            checks.append(dict(check=name, status='PASS' if passed else 'FAIL' if mandatory else 'WARN', message=message))
        check('production_mode', not settings.DEBUG and not settings.TESTING, 'Production must have DEBUG=false and TESTING=false.')
        check('separate_secrets', len(settings.SECRET_KEY)>=32 and len(settings.JWT_SECRET)>=32 and settings.SECRET_KEY!=settings.JWT_SECRET,
              'Django and JWT secrets must be separate random values of 32+ characters.')
        check('secure_cookies', settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE and settings.SESSION_COOKIE_HTTPONLY,
              'Owner/browser session cookies must be Secure and HttpOnly; CSRF cookie must be Secure.')
        check('https_redirect', settings.SECURE_SSL_REDIRECT, 'Enable HTTPS redirect after correctly configuring the trusted proxy.')
        check('hsts', settings.SECURE_HSTS_SECONDS >= 31536000, 'Use HSTS once HTTPS is working for all relevant hostnames.')
        check('shared_limiter', settings.EDGE_RATE_LIMIT_ENABLED and 'redis' in settings.CACHES['default']['BACKEND'].lower(),
              'Production uses Redis-backed early limits and fails closed when the limiter is unavailable.')
        redis = urlsplit(settings.REDIS_URL)
        query = parse_qs(redis.query)
        check('redis_tls', redis.scheme=='rediss' and query.get('ssl_cert_reqs',['required'])[0].lower() not in ('none','0'),
              'External Redis should use rediss:// with certificate verification.')
        db_options = settings.DATABASES['default'].get('OPTIONS', {})
        check('postgres_tls', settings.DATABASES['default']['ENGINE']=='django.db.backends.postgresql' and db_options.get('sslmode') in ('require','verify-ca','verify-full'),
              'External PostgreSQL needs TLS; prefer verify-full with the provider CA installed.')
        check('proxy_scope', settings.PROXY_MODE=='none' or all(v.version!=4 or v.prefixlen>=16 for v in settings.TRUSTED_PROXY_NETWORKS),
              'Narrow trusted proxy CIDRs to the actual Docker subnet/platform ingress.', mandatory=False)
        check('owner_network', not settings.OWNER_USERNAME or bool(settings.OWNER_ALLOWED_NETWORKS),
              'Restrict /owner/ to trusted IPs or enforce MFA through an external access gateway.', mandatory=False)
        check('access_token_lifetime', 60<=settings.SESSION_SECONDS<=86400,
              'Keep access tokens bounded; a shorter lifetime is preferable when seamless refresh is verified.')
        check('provider_budget', settings.DAILY_PROVIDER_BUDGET_PAISE>=0,
              'Daily provider spending is bounded; zero disables generation. Configure billing alerts separately.')
        check('s3_public_access', False, 'Cloud bucket policy has not been inspected. Use --check-cloud with read-only policy permissions.', mandatory=False)
        if options['check_cloud']:
            from studio import storage
            try:
                s3 = storage.client()
                block = s3.get_public_access_block(Bucket=settings.S3_BUCKET)['PublicAccessBlockConfiguration']
                protected = all(block.get(k) is True for k in ('BlockPublicAcls','IgnorePublicAcls','BlockPublicPolicy','RestrictPublicBuckets'))
                checks[-1] = dict(check='s3_public_access',status='PASS' if protected else 'FAIL',message='All four S3 Block Public Access settings must be enabled.')
                try:
                    policy = s3.get_bucket_policy_status(Bucket=settings.S3_BUCKET)
                    check('s3_public_policy', policy.get('PolicyStatus',{}).get('IsPublic') is False, 'Bucket policy must not be public.')
                except Exception as error:
                    code = getattr(error, 'response',{}).get('Error',{}).get('Code','unknown')
                    check('s3_public_policy', code=='NoSuchBucketPolicy', 'Policy status could not be verified; grant read-only policy inspection permissions.', mandatory=False)
            except Exception:
                checks[-1] = dict(check='s3_public_access',status='WARN',message='S3 policy inspection unavailable. Check read-only permissions and network access.')
        if options['as_json']:
            self.stdout.write(json.dumps({'checks':checks,'failed':sum(c['status']=='FAIL' for c in checks)}))
        else:
            for row in checks:
                self.stdout.write(f"{row['status']} {row['check']}: {row['message']}")
        if options['strict'] and any(row['status']=='FAIL' for row in checks):
            raise CommandError('Security posture checks failed. See the named checks; no configuration was changed.')
