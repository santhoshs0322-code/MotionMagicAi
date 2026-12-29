"""User-initiated video search. Only server-issued selections enter a quote."""
import hashlib
import re
import secrets

import requests
from django.conf import settings
from django.core.cache import cache

from . import authentication
from .errors import Problem
from .fal import read_json

URL = "https://pixabay.com/api/videos/"
DAY = 86400
CDN = re.compile(r"https://cdn\.pixabay\.com/(?:video|vimeo|videos)/[a-zA-Z0-9_/-]+\.(mp4|jpg|webp)")


def valid(url, video=True):
    match = CDN.fullmatch(url) if isinstance(url, str) and len(url) <= 1024 else None
    return bool(match and (match[1] == "mp4") == video)


def _results(data):
    rows = []
    for hit in data["hits"]:
        if type(hit.get("id")) is not int or not 6 <= hit["duration"] <= 600:
            continue
        files = hit["videos"]
        thumb = next((v["thumbnail"] for v in files.values() if valid(v.get("thumbnail"), False)
                      and 0 < v["width"] <= 960 and 0 < v["height"] <= 960), None)
        choices = [v for v in files.values() if valid(v.get("url"))
                   and 0 < v["size"] <= 24 * 1024**2
                   and 500 <= min(v["width"], v["height"]) and max(v["width"], v["height"]) <= 1920]
        if not thumb or not choices:
            continue
        clip = min(choices, key=lambda v: abs(min(v["width"], v["height"]) - 720))
        rows.append(dict(id=hit["id"], url=clip["url"], thumbnail=thumb, author=str(hit["user"])[:64],
                         duration=hit["duration"], width=clip["width"], height=clip["height"]))
    return rows


def search(account, query):
    if not settings.PIXABAY_API_KEY:
        raise Problem("Pixabay search is unavailable.", 404)
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 80 or any(ord(x) < 32 for x in query):
        raise Problem("Enter a search between 2 and 80 characters.")
    authentication.rate_limit(f"pixabay-user:{account.pk}", 12)
    query = " ".join(query.casefold().split())
    digest = hashlib.sha256(query.encode()).hexdigest()
    key = "studio:pixabay:v1:" + digest
    rows = cache.get(key)
    if rows is None:
        if not cache.add(key + ":busy", 1, 30):
            raise Problem("Search in progress. Try again shortly.", 429)
        try:
            authentication.rate_limit("pixabay-global", 80)
            with requests.get(URL, params={"key": settings.PIXABAY_API_KEY, "q": query,
                                         "safesearch": "true", "per_page": 20},
                              timeout=(3, 7), stream=True, allow_redirects=False) as response:
                if response.status_code != 200:
                    raise ValueError
                rows = _results(read_json(response))
            cache.set(key, rows, DAY)
        except (requests.RequestException, TypeError, KeyError, ValueError, AttributeError):
            raise Problem("Pixabay search unavailable. Try again or use the default backgrounds.", 503) from None
        finally:
            cache.delete(key + ":busy")
    result = []
    for item in rows[:12]:
        token = secrets.token_hex(16)
        cache.set(f"studio:clip:{account.pk}:{token}", (item["id"], item["url"]), 3600)
        result.append(dict(token=token, **{k: v for k, v in item.items() if k != "url"}))
    return result


def resolve(account, tokens):
    if not isinstance(tokens, list) or len(tokens) > 6:
        raise Problem("Select up to six videos.")
    clips = []
    used = set()
    for token in tokens:
        if not settings.PIXABAY_API_KEY or not isinstance(token, str) or not re.fullmatch("[a-f0-9]{32}", token):
            raise Problem("Invalid video selection.")
        row = cache.get(f"studio:clip:{account.pk}:{token}")
        if not row or not valid(row[1]):
            raise Problem("Video selection expired. Search again.", 409)
        if row[0] in used:
            raise Problem("Choose a different video for each scene.")
        used.add(row[0])
        clips.append(row[1])
    return clips
