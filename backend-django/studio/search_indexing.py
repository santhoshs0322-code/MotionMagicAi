"""Public search discovery; never publish account, job or payment URLs."""
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, SubElement, tostring

from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.http import require_safe


FEATURE_PATHS = {
    "photo-tools": "/photo-tools/",
    "image-to-video": "/image-to-video/",
    "text-to-video": "/text-to-video/",
    "long-story": "/long-story/",
}
LANDING_PATHS = ("/discover/", *FEATURE_PATHS.values())
PUBLIC_PATHS = ("/", "/app/pricing/", *LANDING_PATHS)


def public_origin():
    return settings.WEB_PUBLIC_URL or "https://motionmagicai.in"


def public_search_enabled(request):
    return bool(settings.WEB_ENABLED and not settings.WEB_TEST_GATE_ENABLED
                and request.get_host().lower() == urlsplit(public_origin()).netloc.lower())


def search_headers(request, response):
    private = request.path.startswith(("/owner/", "/api/", "/auth/")) or request.path == "/ready"
    app_private = request.path.startswith("/app/") and request.path not in PUBLIC_PATHS and not request.path.startswith(("/app/assets/", "/app/fonts/"))
    public_blocked = request.path in PUBLIC_PATHS and not public_search_enabled(request)
    if private or app_private or public_blocked:
        response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@require_safe
def robots(request):
    if not public_search_enabled(request):
        content = "User-agent: *\nDisallow: /\n"
    else:
        content = ("User-agent: *\nAllow: /$\nAllow: /app/pricing/$\nAllow: /app/assets/\nAllow: /app/fonts/\n"
                   "Disallow: /owner/\nDisallow: /api/\nDisallow: /auth/\nDisallow: /app/\nDisallow: /ready\n"
                   "Sitemap: " + public_origin() + "/sitemap.xml\n")
    response = HttpResponse(content, content_type="text/plain; charset=utf-8")
    response["Cache-Control"] = "public, max-age=3600"
    return response


@require_safe
def sitemap(request):
    root = Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    if public_search_enabled(request):
        for path in PUBLIC_PATHS:
            SubElement(SubElement(root,"url"),"loc").text = public_origin() + path
    response = HttpResponse(tostring(root, encoding="utf-8", xml_declaration=True), content_type="application/xml; charset=utf-8")
    response["Cache-Control"] = "public, max-age=3600"
    return response
