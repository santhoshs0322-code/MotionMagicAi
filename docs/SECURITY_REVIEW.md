# Basic security review — 6 December 2026

This update keeps security checks in the existing request/payment flow. It adds **no cron jobs, background monitors, periodic memory checks, upload-quota scans, or automatic upload cleanup**. Existing generation and payment workers retain their current purpose. The optional `security_posture` command runs only when explicitly invoked.

## Fixes

| Area | Change |
| --- | --- |
| Backend dependencies | Django 5.2.20 and Django REST Framework 3.18.3 include published security fixes. |
| Android dependency | Upgrade transitive Guava to 33.7.2-android for CVE-2026-102554. No Java deserialization entrypoint was found in application source; this is a dependency hardening fix. |
| Unauthenticated requests | Shared Redis limits run before credential verification, session queries and request parsing. Redis failure returns 503; there is no per-process bypass. |
| Proxy headers | Only configured proxy networks may supply client identity. Caddy recreates the client-IP header and accepts Cloudflare identity only from actual Cloudflare peers. IPv6 privacy addresses share a /64 allowance. |
| Account access | Account disable/token-version changes take effect immediately, including warmed sessions. Starting new work checks account state under a short transaction lock. |
| Inputs | Bound JSON/form bodies, Accept headers, query size and UTF-8 encoding. Raw media stays on the existing signed S3 upload flow. |
| Uploads | Image uploads respect the configured image-input limit (10 MiB by default); videos are limited to 200 MiB and audio to 32 MiB. Signed uploads bind exact size, MIME and the user's key. Generated-output limits are unchanged. |
| Owner forms | Reject non-owner writes before parsing large admin forms. Owner login uses the small request-body limit. Normal authorized artwork uploads remain supported. |
| Google notifications | Verify sender and package, handle one-time purchase/refund notifications, and mark a notification complete only after successful processing. Failed verification remains retryable. Credit changes remain transactionally idempotent. |
| PayU | Standard domestic checkout with INR amounts; rejects contradictory verified currency metadata. Multi-currency request fields are omitted for domestic merchant compatibility. No USD checkout activation. |
| Deployment | Additional secret/backup exclusions, restricted container capabilities, no privilege escalation, and bounded log rotation. No new memory limits or monitoring services. |

## Rate limits

These are fixed-window defaults. Limits use a shared Redis backend across processes.

| Scope | Limit |
| --- | ---: |
| Early authentication requests per IP/IPv6 allocation | 60/minute |
| Other dynamic requests per IP/IPv6 allocation | 600/minute |
| Payment callbacks per sender IP/IPv6 allocation | 600/minute |
| Authenticated API requests per account | 120/minute |
| Browser-specific endpoint group per account | 120/minute |
| Google sign-in per client, for each sign-in route | 30/minute |
| Quotes per account | 20/minute |
| Signed upload requests per account | 20/minute |
| Play purchase verification per account | 10/minute |
| Web order creation per account | 10/minute |
| Owner login per client | 10/5 minutes |

The existing per-user concurrent generation limit and daily provider-budget reservations remain unchanged. Throttled API responses include `Retry-After`. These controls do not replace a network firewall or upstream DDoS protection.

## Deploy to the current VPS

The installer preserves customized UI/account flows and backs up changed files. It does not rotate credentials, change payment prices, add migrations, or start extra services. `--configure-caddy` discovers the actual shared api/web Docker subnet and sets only proxy, HTTPS and rate-limit options in `.env`; unrelated values are preserved.

```bash
cd /root/MotionMagicAi
git fetch origin dev
git show origin/dev:scripts/apply-security-hardening.py > /root/apply-security-hardening.py
python3 /root/apply-security-hardening.py --configure-caddy --deploy
```

The deploy option validates/reloads Caddy, rebuilds backend images with fresh base/OS packages, recreates the existing services and runs Django's deployment check. An existing payments worker is updated only if it was already running. If an unexpected custom configuration is encountered, the installer stops for review rather than overwriting it blindly.

For an optional, on-demand runtime report:

```bash
cd /root/MotionMagicAi/backend-django
docker compose -f compose.aws.yaml exec -T api python manage.py security_posture
```

The command prints check results without credentials or connection URLs. Optional `--check-cloud` reads S3 public-access-block/policy status; it never changes a bucket. No command is scheduled automatically.

Rebuild and upload a newly signed Android App Bundle to distribute the Guava security update. Backend hardening does not require changing credit products.

## Evidence and limits

Python dependency advisory scanning reports no known matches after the updates. The resolved Android release classpath was checked against OSV: 151 packages, no remaining advisory matches. Android debug/unit-test and minified release builds pass. Backend tests cover account isolation, replay protection, throttling, malformed inputs, proxy spoofing, owner access and retryable payment notifications. Caddy configuration validates; installer checks cover both the clean source and customized local deployment layout.

Read-only public requests to the website and API returned HTTPS responses with HSTS, `nosniff` and frame protection; the website also returned its CSP. This was a source/configuration review, not a complete live penetration test. VPS firewall rules, actual S3/IAM permissions, PostgreSQL/Redis TLS, host patching, backups and admin MFA/access-gateway settings require operator-side verification. No paid generation or real purchase was triggered.

## References

- [Django security release](https://www.djangoproject.com/weblog/2026/dec/02/security-releases/)
- [Django REST Framework security release notes](https://www.django-rest-framework.org/community/release-notes/)
- [Guava advisory](https://github.com/advisories/GHSA-xxph-c9ww-hj94)
- [Google Play notification verification](https://developer.android.com/google/play/billing/rtdn-reference)
- [OWASP resource-consumption guidance](https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption/)
