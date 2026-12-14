"""Bound unauthenticated work before sessions, JWT verification or body parsing."""
import ipaddress

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.http import parse_header_parameters

from .authentication import rate_limit
from .errors import Problem


def address(value):
    parsed = ipaddress.ip_address(value)
    return parsed.ipv4_mapped if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped else parsed


def trusted_proxy(request):
    if settings.PROXY_MODE == 'none':
        return False
    try:
        peer = address(request.META.get('REMOTE_ADDR', ''))
        return any(peer in network for network in settings.TRUSTED_PROXY_NETWORKS)
    except ValueError:
        return False


def client_ip(request, require_forwarded=True):
    peer = request.META.get('REMOTE_ADDR', '')
    if trusted_proxy(request):
        if settings.PROXY_MODE == 'caddy':
            # Caddy recreates this header; Cloudflare's header is accepted only
            # from an actual Cloudflare peer, never directly from a visitor.
            candidate = request.META.get('HTTP_X_MOTION_CLIENT_IP', '')
        else:
            candidate = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[-1].strip()
        if candidate:
            peer = candidate
        elif require_forwarded:
            raise Problem('Invalid proxy routing.', 400)
    try:
        return str(address(peer))
    except ValueError:
        raise Problem('Invalid proxy routing.', 400) from None


def rate_identity(request, require_forwarded=True):
    peer = address(client_ip(request, require_forwarded=require_forwarded))
    # Privacy addresses within one IPv6 allocation must not reset the allowance.
    return str(ipaddress.ip_network(str(peer)+'/64', strict=False)) if peer.version==6 else str(peer)


def protected_path(path):
    return path.startswith(('/api/', '/auth/', '/owner/')) or path in ('/', '/ready', '/app/') or (
        path.startswith('/app/') and not path.startswith(('/app/assets/', '/app/fonts/')))


def request_body_path(path):
    # All user media goes directly to signed S3 uploads. Owner multipart artwork
    # forms are separately bounded at Caddy and by their image validation code.
    return path == '/owner/login/' or (path.startswith(('/api/', '/auth/', '/app/')) and not path.startswith(('/app/assets/', '/app/fonts/')))


class OwnerRequestMiddleware:
    """Check the already-loaded owner session before parsing large admin forms."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith('/owner/') and request.path != '/owner/login/' and request.method not in ('GET','HEAD','OPTIONS'):
            from .owner import allowed
            if not request.user.is_authenticated:
                return redirect('owner-login')
            if not allowed(request.user):
                response = JsonResponse({'ok':False,'message':'Owner access required.'},status=403)
                response['Cache-Control'] = 'no-store'
                return response
        return self.get_response(request)


class RequestSecurityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Run before SecurityMiddleware so a direct client cannot forge HTTPS.
        if settings.PROXY_MODE != 'none' and not trusted_proxy(request):
            request.META.pop('HTTP_X_FORWARDED_PROTO', None)
        try:
            self.check(request)
        except Problem as error:
            response = JsonResponse({'ok': False, 'message': str(error.detail)}, status=error.status_code)
            response['Cache-Control'] = 'no-store'
            response['X-Content-Type-Options'] = 'nosniff'
            response['X-Frame-Options'] = 'DENY'
            response['Referrer-Policy'] = 'same-origin'
            response['Content-Security-Policy'] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
            if getattr(error, 'wait', None):
                response['Retry-After'] = str(error.wait)
            return response
        return self.get_response(request)

    def check(self, request):
        path = request.path
        if not protected_path(path):
            return
        if path.startswith('/owner/') and settings.OWNER_ALLOWED_NETWORKS:
            peer = ipaddress.ip_address(client_ip(request))
            if not any(peer in network for network in settings.OWNER_ALLOWED_NETWORKS):
                raise Problem('Owner access is not available from this network.', 403)
        if len(request.META.get('HTTP_ACCEPT', '')) > 8192 or len(request.META.get('QUERY_STRING', '')) > 4096:
            raise Problem('Request headers or query are too large.', 431)
        if request_body_path(path) and request.method not in ('GET', 'HEAD', 'OPTIONS'):
            length = request.META.get('CONTENT_LENGTH', '')
            if length:
                if len(length) > 12 or not length.isascii() or not length.isdecimal():
                    raise Problem('Invalid request length.', 400)
                if int(length) > settings.DATA_UPLOAD_MAX_MEMORY_SIZE:
                    raise Problem('Request body is too large. Upload media using the signed upload flow.', 413)
            content_type = request.META.get('CONTENT_TYPE', '')
            if len(content_type) > 256:
                raise Problem('Invalid content type.', 415)
            _, parameters = parse_header_parameters(content_type)
            if parameters.get('charset', 'utf-8').lower() not in ('utf-8', 'utf8') or request.META.get('HTTP_CONTENT_ENCODING', 'identity').lower() != 'identity':
                raise Problem('Send an uncompressed UTF-8 request.', 415)
        if not settings.EDGE_RATE_LIMIT_ENABLED:
            return
        peer = rate_identity(request, require_forwarded=False)
        callback = path == '/api/v1/billing/play-notifications' or path == '/app/payments/razorpay/webhook/'
        authentication = path.startswith('/auth/') or path in ('/app/login/', '/app/account/restore/', '/owner/login/')
        scope = 'callback' if callback else 'auth' if authentication else 'request'
        limit = {'callback': settings.EDGE_CALLBACK_RATE, 'auth': settings.EDGE_AUTH_RATE, 'request': settings.EDGE_REQUEST_RATE}[scope]
        rate_limit('edge:' + scope + ':' + peer, limit)
