"""Country is a presentation hint, never proof of identity or payment eligibility."""
import ipaddress
import re

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .credit_packs import ALL_PACKS, MINI_PACKS

LANGUAGES = ('en', 'hi', 'ta', 'te')


def country(request):
    if not settings.TRUST_EDGE_COUNTRY:
        return ''
    # Caddy removes the incoming header and sets it ONLY for a Cloudflare edge peer.
    # The API port must stay private; do not enable this setting behind an unconfigured proxy.
    try:
        peer = ipaddress.ip_address(request.META.get('REMOTE_ADDR', ''))
    except ValueError:
        return ''
    if not any(peer in network for network in settings.TRUSTED_PROXY_NETWORKS):
        return ''
    value = request.headers.get('X-Motion-Country', '').upper()
    return value if re.fullmatch('[A-Z]{2}', value) and value not in ('XX', 'ZZ') else ''


def language(request):
    saved = request.COOKIES.get('motion_language', '')
    if saved in LANGUAGES:
        return saved
    choices = []
    for position, part in enumerate(request.headers.get('Accept-Language', '')[:512].split(',')):
        fields = part.strip().split(';')
        code = fields[0].split('-')[0].lower()
        try:
            quality = float(fields[1].strip().removeprefix('q=')) if len(fields) > 1 else 1
        except ValueError:
            continue
        if code in LANGUAGES and 0 < quality <= 1:
            choices.append((-quality, position, code))
    return min(choices)[2] if choices else ('hi' if country(request) == 'IN' else 'en')


def context(request):
    detected = country(request)
    return {'country': detected or None, 'language': language(request),
            'currency': 'USD' if detected and detected != 'IN' else 'INR',
            'international_checkout_enabled': False,
            'international_status': 'awaiting_merchant_approval_and_prices'}


@require_GET
def public_context(request):
    response = JsonResponse({'ok': True, **context(request), 'languages': list(LANGUAGES),
                             'welcome_credits': settings.WELCOME_CREDITS})
    response['Cache-Control'] = 'private, no-store'
    response['Vary'] = 'Cookie, Accept-Language, X-Motion-Country'
    return response


def web_catalog(request):
    from .models import WebCreditPack
    info = context(request)
    rows = {p.credits: p for p in WebCreditPack.objects.filter(slug__in=[f'web-{n}' for n, _ in ALL_PACKS])}
    packs = []
    for credits, title in ALL_PACKS:
        row = rows.get(credits)
        foreign = info['currency'] != 'INR'
        amount = settings.WEB_USD_PACK_PRICES.get(credits, 0) if foreign else (row.amount_paise if row else 0)
        if credits in dict(MINI_PACKS) and not settings.ENABLE_MINI_PACKS:
            continue
        packs.append({'id': f'web-{credits}', 'title': title, 'credits': credits,
                      'amount_paise': amount, 'currency': info['currency'],
                      'mini': credits in dict(MINI_PACKS),
                      'available': bool(not foreign and row and row.enabled and amount > 0 and settings.RAZORPAY_ENABLED)})
    return info, packs
