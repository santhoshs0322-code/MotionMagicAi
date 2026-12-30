"""Choose from the ElevenLabs account's built-in voices using prompt cues."""

import logging
import re

import requests
from django.conf import settings
from django.core.cache import cache

from . import fal
from .authentication import digest

log = logging.getLogger(__name__)
MODEL = "eleven_multilingual_v2"
VOICE_ID = re.compile(r"[A-Za-z0-9_-]{1,80}")
WORD = re.compile(r"[^\W_]+")
STYLE = {
    "warm": {"warm", "heartfelt", "friendly", "gentle", "soft", "calm"},
    "energetic": {"energetic", "upbeat", "playful", "cheerful", "excited", "festive", "birthday", "celebration"},
    "professional": {"professional", "formal", "corporate", "training", "educational", "business"},
    "dramatic": {"dramatic", "cinematic", "storytelling", "intense", "epic"},
}
LANGUAGES = {"english": "en", "hindi": "hi", "tamil": "ta", "telugu": "te"}
SCRIPT = {"hi": ("\u0900", "\u097f"), "ta": ("\u0b80", "\u0bff"), "te": ("\u0c00", "\u0c7f")}


def _catalogue():
    key = "studio:elevenlabs-default-voices:" + digest(settings.ELEVENLABS_API_KEY)
    try:
        cached = cache.get(key)
    except Exception:
        cached = None
    if cached is not None:
        return cached
    with requests.get(
        "https://api.elevenlabs.io/v2/voices",
        params={"voice_type": "default", "page_size": 100, "include_total_count": "false"},
        headers={"xi-api-key": settings.ELEVENLABS_API_KEY}, stream=True, timeout=(3, 8),
        allow_redirects=False,
    ) as response:
        if response.status_code != 200:
            log.warning("studio_voice_list_unavailable http_status=%s", response.status_code)
            return []
        rows = fal.read_json(response).get("voices", [])
    voices = []
    for row in rows:
        identifier = row.get("voice_id", "") if isinstance(row, dict) else ""
        if not isinstance(identifier, str) or not VOICE_ID.fullmatch(identifier):
            continue
        labels = row.get("labels") or {}
        languages = {
            str(item.get("language", "")).casefold()
            for item in row.get("verified_languages") or [] if isinstance(item, dict)
            and item.get("model_id") in ("", MODEL, "eleven_v3", "eleven_v4", None)
        }
        if labels.get("language"):
            languages.add(str(labels["language"]).casefold())
        words = sorted(set(WORD.findall(" ".join(map(str, [
            row.get("description", ""), labels.get("description", ""), labels.get("use_case", ""),
        ])).casefold())))
        voices.append({"id": identifier, "gender": labels.get("gender", ""), "languages": sorted(languages), "words": words})
    try:
        cache.set(key, voices, 3600 if voices else 60)
    except Exception:
        pass
    return voices


def choose(text, context="", kind="template", previous="", language_code=""):
    fallback = settings.ELEVENLABS_VOICE_ID
    if not VOICE_ID.fullmatch(fallback):
        fallback = ""
    try:
        voices = _catalogue()
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        log.warning("studio_voice_list_unavailable")
        return fallback
    if not voices:
        return fallback

    cues = f"{context} {text}".casefold()
    words = set(WORD.findall(cues))
    gender = re.search(r"\b(female|male|feminine|masculine)\s+(?:voice|narrator|speaker)\b", cues)
    language = re.search(r"\b(?:in|speak|voice)\s+(english|hindi|tamil|telugu)\b", cues)
    scripts = {code: sum(start <= char <= end for char in text) for code, (start, end) in SCRIPT.items()}
    preferred = LANGUAGES[language[1]] if language else max(scripts, key=scripts.get) if any(scripts.values()) else ""
    preferred = language_code or preferred
    desired_gender = {"feminine": "female", "masculine": "male"}.get(gender[1], gender[1]) if gender else ""
    tones = [synonyms for synonyms in STYLE.values() if words & synonyms]
    if not tones:
        tones = [STYLE["warm"] if kind == "template" else {"conversational", "natural"}]

    def score(voice):
        traits = set(voice["words"])
        return (
            bool(preferred and preferred in voice["languages"]),
            bool(desired_gender and desired_gender == voice["gender"]),
            bool(previous and previous != voice["id"]),
            sum(bool(traits & tone) for tone in tones),
            voice["id"] == fallback,
        )

    best = max(voices, key=score)
    return best["id"] if any(score(best)[:-1]) else fallback or best["id"]
