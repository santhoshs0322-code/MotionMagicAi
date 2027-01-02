"""Choose from the ElevenLabs account's built-in voices using prompt cues."""

import logging
import random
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
# Expression is a bounded cue, never text to be read out by the narrator.
STABILITY = {"warm": .48, "energetic": .40, "professional": .58, "dramatic": .42, "conversational": .50}
STYLE["conversational"] = {"natural", "conversational", "casual", "chatty"}
STYLE["warm"].update({"emotional", "tender", "sentimental", "nostalgic", "compassionate"})
STYLE["energetic"].update({"energetic", "joyful", "exciting", "funny"})


def narration_tone(idea, category, suggested=None):
    if isinstance(suggested, str) and suggested in STABILITY:
        return suggested
    words = set(WORD.findall(idea.casefold()))
    for tone, synonyms in STYLE.items():
        if words & (synonyms - {"birthday", "celebration", "corporate", "training", "business"}):
            return tone
    return {"birthday": "warm", "celebration": "energetic", "corporate": "professional",
            "training": "professional"}.get(category, "conversational")


PROFILE_OPTIONS = {
    "gender": ("auto", "male", "female"),
    "age": ("auto", "young", "middle_aged", "old"),
    "texture": ("auto", "deep", "bright", "soft", "clear", "raspy"),
}
TEXTURES = {
    "deep": {"deep", "low", "resonant", "bass", "baritone"},
    "bright": {"bright", "vibrant", "lively", "crisp"},
    "soft": {"gentle", "soft", "soothing", "calm"},
    "clear": {"clear", "articulate", "precise", "crisp"},
    "raspy": {"raspy", "gravelly", "husky", "smoky"},
}


def checked_profile(value):
    if not isinstance(value, dict) or value.keys() - {*PROFILE_OPTIONS, "accent"}:
        raise ValueError("Invalid narrator profile")
    for key, choices in PROFILE_OPTIONS.items():
        if value.get(key, "auto") not in choices:
            raise ValueError("Invalid narrator preference")
    accent = value.get("accent", "auto")
    if not isinstance(accent, str) or not re.fullmatch(r"[a-z][a-z -]{0,31}", accent):
        raise ValueError("Invalid accent")
    return {key: value.get(key, "auto") for key in (*PROFILE_OPTIONS, "accent")}


def planned_profile(idea, suggested):
    if isinstance(suggested, dict) and isinstance(suggested.get("accent"), str):
        suggested = dict(suggested, accent=suggested["accent"].strip().lower() or "auto")
    profile = checked_profile(suggested)
    # Recover simple explicit requests when the planner left gender open.
    match = re.search(r"\b(female|male|feminine|masculine)\s+(?:voice(?:over)?|narrator|speaker)\b", idea, re.I)
    if match and profile["gender"] == "auto" and not re.search(r"\b(?:not|no|avoid|without|never|don’t want|don't want|do not want)\s+(?:(?:a|the)\s+)?$", idea[:match.start()], re.I):
        profile["gender"] = "female" if match[1].lower() in ("female", "feminine") else "male"
    return profile


LANGUAGES = {"english": "en", "hindi": "hi", "tamil": "ta", "telugu": "te"}
SCRIPT = {"hi": ("\u0900", "\u097f"), "ta": ("\u0b80", "\u0bff"), "te": ("\u0c00", "\u0c7f")}


def _catalogue():
    key = "studio:elevenlabs-default-voices:v2:" + digest(settings.ELEVENLABS_API_KEY)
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
        if not isinstance(labels, dict):
            continue
        languages = {
            str(item.get("language", "")).casefold()
            for item in row.get("verified_languages") or [] if isinstance(item, dict)
            and item.get("model_id") in ("", MODEL, "eleven_v3", "eleven_v4", None)
        }
        if labels.get("language"):
            languages.add(str(labels["language"]).casefold())
        accents = {str(labels.get("accent") or "").strip().lower()}
        accents.update(str(item["accent"]).lower() for item in row.get("verified_languages") or []
                       if isinstance(item, dict) and item.get("accent"))
        words = sorted(set(WORD.findall(" ".join(map(str, [
            row.get("description", ""), labels.get("description", ""), labels.get("use_case", ""), labels.get("tone", ""), labels.get("style", ""),
        ])).casefold())))
        voices.append({"id": identifier, "gender": str(labels.get("gender", "")).lower(),
                       "age": str(labels.get("age", "")).lower().replace(" ", "_").replace("-", "_"),
                       "accents": sorted(accents - {""}), "languages": sorted(languages), "words": words})
    try:
        cache.set(key, voices, 3600 if voices else 60)
    except Exception:
        pass
    return voices


def choose(text, context="", kind="template", previous="", language_code="", tone="", profile=None, account_id=None):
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
    preferences = checked_profile(profile or {})
    if profile is not None:
        desired_gender = preferences["gender"] if preferences["gender"] != "auto" else ""
    tones = [synonyms for synonyms in STYLE.values() if words & synonyms]
    if not tones:
        tones = [STYLE["warm"] if kind == "template" else {"conversational", "natural"}]

    def score(voice):
        traits = set(voice["words"])
        return (
            bool(desired_gender and desired_gender == voice["gender"]),
            bool(preferred and preferred in voice["languages"]),
            preferences["accent"] != "auto" and preferences["accent"] in voice.get("accents", []),
            preferences["age"] != "auto" and preferences["age"] == voice.get("age"),
            bool(traits & TEXTURES.get(preferences["texture"], set())),
            bool(tone in STYLE and traits & STYLE[tone]),
            sum(bool(traits & group) for group in tones) if not tone else 0,
        )

    # Randomness only breaks ties, never overrides a better profile match.
    ranked = [(score(voice), voice["id"]) for voice in voices]
    best = max(rank for rank, _ in ranked)
    pool = [identifier for rank, identifier in ranked if rank == best]
    recent_key = None
    if account_id is not None:
        recent_key = "studio:last-narrator:" + digest(str(account_id))
        try:
            previous = cache.get(recent_key) or previous
        except Exception:
            pass
    chosen = random.choice([identifier for identifier in pool if identifier != previous] or pool)
    if recent_key:
        try:
            cache.set(recent_key, chosen, 86400)
        except Exception:
            pass
    return chosen
