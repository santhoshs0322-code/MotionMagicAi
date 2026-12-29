"""Optional stock footage for Video Studio. Search terms are server-owned."""
import logging
import re
import time
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.core.cache import cache

from .fal import read_json
from .video_studio_presets import EXTRA
from .video_studio_pixabay import valid as valid_pixabay

LOG = logging.getLogger(__name__)
SEARCH = "https://api.pexels.com/v1/videos/search"
MAX_BYTES = 24 * 1024 * 1024
TOPICS = {
    "travel": "plane window|scenic road|mountain sunrise|travel photography|local food|ocean sunset",
    "birthday": "birthday balloons|party decorations|birthday cake candles|birthday flowers|birthday gift|gold confetti",
    "celebration": "celebration flowers|celebration lights|festive table|gift ribbon|dancing party|fireworks",
    "training": "workshop training|instructor|work desk|writing checklist|learning laptop|team discussion",
    "corporate": "office skyline|business meeting|product development|office teamwork|presentation|office windows",
    "social": "camera studio|content creator|music studio|video editing|studio lights|neon city",
}
# Only public visual subjects can leave the worker. No prompt, photo or free-form answer.
SUBJECTS = {
    "travel": "kerala jaipur goa paris thailand bali japan dubai london maldives beach mountain city",
    "birthday": "chocolate balloons cupcakes cake candles flowers gifts",
    "corporate": "coffee fashion headphones software manufacturing restaurant",
    "training": "construction helmet safety classroom workshop coding",
    "celebration": "wedding graduation anniversary diwali christmas",
    "social": "podcast sneakers music fitness makeup dance",
}


PRESET_TOPICS = {
    "mountain-trek": "mountain backpack|forest trail|mountain hiking|summit clouds|camping tent|campfire",
    "city-break": "train station|city skyline|street life|street photography|night traffic|rooftop sunset",
    "road-trip": "road map|highway|mountain road|car window|roadside cafe|road sunset",
    "birthday-party-invite": "party invitation|party balloons|party venue|dance floor|birthday cake|confetti",
    "kids-birthday": "colorful balloons|birthday toys|party games|cupcakes|birthday candles|party streamers",
    "birthday-story": "birthday morning|childhood toys|party guests|birthday candles|wrapped gift|birthday lights",
    "anniversary": "couple walking|couple hands|photo album|roses|couple dancing|champagne",
    "congratulations": "good news|hard work|trophy|applause|flowers|confetti",
    "thank-you": "thank you card|helping hands|flowers|sunlight|wrapped gift|smile",
    "graduation-day": "university library|campus|graduation ceremony|diploma|graduation photos|graduation caps",
    "product-walkthrough": "product closeup|computer screen|typing|checking work|laptop|desk",
    "quick-tutorial": "learning|tools table|workshop|practice|checklist|notebook",
    "team-playbook": "team meeting|planning|workflow|business discussion|sticky notes|teamwork",
    "company-update": "office sunrise|strategy|workshop|planning|conference room|office sunset",
    "service-explainer": "customer support|teamwork|time management|demonstration|customer service|office",
    "investor-pitch": "cityscape|prototype|startup team|business growth|startup office|meeting",
    "event-teaser": "concert stage|event venue|stage lights|calendar|concert audience|concert tickets",
    "weekly-recap": "journal|morning city|friends|notebook|flowers|sunset",
    "flash-sale": "shopping bags|sale shopping|online shopping|countdown timer|shopping friends|shopping cart",
    "wedding-invitation": "wedding invitation|wedding flowers|wedding venue|wedding rings|wedding dance|wedding lights",
    "podcast-preview": "podcast microphone|podcast headphones|audio mixer|recording studio|podcast host|studio lights",
    "beach-escape": "aerial beach|ocean waves|tropical sunrise|beach palms|seaside sunset|sailboat",
    "safety-briefing": "safety helmet|construction site|safety equipment|industrial workshop|safety training|protective gloves",
    "product-launch": "product studio|product showcase|product details|product design|product demo|studio lighting",
}


PRESET_TOPICS.update({slug: "|".join(shots) for slug, (_, _, shots) in EXTRA.items()})


def keywords(category, scene):
    text = " ".join([scene["template_id"].replace("-", " "), scene["title"], scene["narration"]])
    words = set(re.findall("[a-z]+", text.lower()))
    subject = next((s for s in SUBJECTS[category].split() if s in words), "")
    phrase = PRESET_TOPICS.get(scene["template_id"], TOPICS[category]).split("|")[scene["layout_index"]]
    return phrase if subject in phrase else f"{subject} {phrase}"


def safe_url(url):
    if not isinstance(url, str) or not url.isascii() or len(url) > 2048:
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    return (parsed.scheme == "https" and parsed.netloc == "videos.pexels.com"
            and parsed.path.startswith(("/video-files/", "/videos/")) and parsed.path.endswith(".mp4"))


def candidates(query, orientation):
    key = "studio-stock-v1:" + orientation + ":" + query.replace(" ", "-")
    rows = cache.get(key)
    if rows is not None:
        return rows
    with requests.get(SEARCH, headers={"Authorization": settings.PEXELS_API_KEY},
                      params={"query": query, "orientation": orientation, "per_page": 8},
                      timeout=(2, 4), stream=True, allow_redirects=False) as response:
        if response.status_code != 200:
            raise ValueError("Search unavailable")
        data = read_json(response)
    rows = []
    for video in data["videos"]:
        if type(video["id"]) is not int or video["duration"] < 6:
            continue
        files = [item for item in video["video_files"]
                 if item.get("file_type") == "video/mp4" and safe_url(item.get("link"))
                 and 540 <= min(item.get("width") or 0, item.get("height") or 0)
                 and max(item["width"], item["height"]) <= 1920]
        if files:
            best = min(files, key=lambda f: abs(min(f["width"], f["height"]) - 720))
            rows.append((video["id"], best["link"]))
    cache.set(key, rows, 86400 if rows else 600)
    return rows


class StockFootage:
    def __init__(self, category, ratio):
        self.category = category
        self.orientation = {"9:16": "portrait", "16:9": "landscape", "1:1": "square"}[ratio]
        self.used = set()
        self.remaining = 30
        self.enabled = bool(settings.PEXELS_API_KEY and category in TOPICS)

    def fetch(self, scene, directory, selected=None):
        if selected is not None and (not settings.PIXABAY_API_KEY or not valid_pixabay(selected)):
            return None
        if (selected is None and not self.enabled) or self.remaining <= 0:
            return None
        started = time.monotonic()
        target = directory / f"stock-{scene['layout_index']}.mp4"
        try:
            rows = [(None, selected)] if selected else candidates(keywords(self.category, scene), self.orientation)
            for identifier, url in rows:
                if selected is None and (identifier in self.used or not safe_url(url)):
                    continue
                with requests.get(url, stream=True, timeout=(2, 5), allow_redirects=False) as response:
                    if response.status_code != 200 or response.headers.get("Content-Type", "").split(";")[0] != "video/mp4":
                        continue
                    with target.open("wb") as out:
                        for chunk in response.iter_content(65536):
                            if out.tell() + len(chunk) > MAX_BYTES or time.monotonic() - started > min(12, self.remaining):
                                raise ValueError("Footage budget exceeded")
                            out.write(chunk)
                with target.open("rb") as inp:
                    if inp.read(8)[4:] != b"ftyp":
                        raise ValueError("Invalid video")
                if selected is None:
                    self.used.add(identifier)
                    LOG.info("studio_stock_source pexels_id=%d", identifier)
                return target
        except (requests.RequestException, OSError, ValueError, KeyError, TypeError, AttributeError):
            if selected is None:
                self.enabled = False
            LOG.warning("studio_stock_unavailable")
        finally:
            self.remaining -= time.monotonic() - started
        return None
