"""Small first-paint resources shared by the public studio pages."""
import base64
import hashlib
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def theme_bootstrap():
    source = (Path(__file__).parent/"static/motion_web/theme.js").read_text(encoding="utf-8")
    if "</script" in source.lower():
        raise ValueError("Invalid bundled theme script")
    digest = base64.b64encode(hashlib.sha256(source.encode()).digest()).decode()
    return source, "'sha256-" + digest + "'"


def performance_headers(request, response):
    if request.path in ("/","/app/","/app/pricing/") and "Content-Security-Policy" in response:
        _, digest = theme_bootstrap()
        policy = response["Content-Security-Policy"]
        if digest not in policy:
            response["Content-Security-Policy"] = policy.replace("script-src 'self'", "script-src 'self' " + digest, 1)
    return response
