"""Download only Pixabay footage explicitly selected for an export."""
import logging
import time

import requests
from django.conf import settings

from .video_studio_pixabay import valid as valid_pixabay

LOG = logging.getLogger(__name__)
MAX_BYTES = 24 * 1024 * 1024


class StockFootage:
    def __init__(self):
        self.remaining = 30

    def fetch(self, scene, directory, selected):
        if self.remaining <= 0 or not settings.PIXABAY_API_KEY or not valid_pixabay(selected):
            return None
        started = time.monotonic()
        target = directory / f"stock-{scene['layout_index']}.mp4"
        try:
            with requests.get(selected, stream=True, timeout=(2, 5), allow_redirects=False) as response:
                if response.status_code != 200 or response.headers.get("Content-Type", "").split(";")[0] != "video/mp4":
                    return None
                with target.open("wb") as out:
                    for chunk in response.iter_content(65536):
                        if out.tell() + len(chunk) > MAX_BYTES or time.monotonic() - started > min(12, self.remaining):
                            raise ValueError("Footage budget exceeded")
                        out.write(chunk)
            with target.open("rb") as inp:
                if inp.read(8)[4:] != b"ftyp":
                    raise ValueError("Invalid video")
            return target
        except (requests.RequestException, OSError, ValueError):
            LOG.warning("studio_stock_unavailable")
            return None
        finally:
            self.remaining -= time.monotonic() - started
