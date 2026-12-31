"""Local template matching and reusable 3D scene sequences."""

import re

from .video_studio_presets import EXTRA

# Additional prompt cues and ordered animations for each six-shot preset.
STYLES = {
    "weekend-in-jaipur": ("jaipur rajasthan travel flight tourism", "plane city mountains camera sun compass"),
    "beach-escape": ("beach sea ocean tropical island coast", "plane compass sun camera music spark"),
    "mountain-trek": ("mountain hiking trek hike summit mountains", "books mountains compass sun camera team"),
    "city-break": ("city skyline urban sightseeing", "plane city compass camera music heart"),
    "road-trip": ("road highway drive driving car", "compass city mountains sun camera heart"),
    "party-surprise": ("surprise party", "balloons team cake heart gift spark"),
    "birthday-wishes": ("happy bday wish wishes", "balloons camera spark team cake heart"),
    "birthday-story": ("story memories", "balloons compass team cake gift books"),
    "birthday-party-invite": ("invite invitation rsvp venue", "mail balloons compass music cake calendar"),
    "kids-birthday": ("kids child children toddler", "balloons badge play cake sun spark"),
    "anniversary": ("anniversary years", "heart rings city sun music spark"),
    "wedding-invitation": ("wedding marriage bride groom", "rings team calendar heart music mail"),
    "congratulations": ("congrats promotion achievement", "spark books target chat gift sun"),
    "thank-you": ("thanks gratitude appreciation", "mail team heart chat gift spark"),
    "graduation-day": ("college diploma graduate graduation", "books team spark badge camera sun"),
    "new-hire-onboarding": ("onboarding employee hire orientation", "team chat badge check target mail"),
    "safety-briefing": ("hazard safety emergency", "target compass books badge chat check"),
    "product-walkthrough": ("walkthrough dashboard software", "target screen spark badge check play"),
    "quick-tutorial": ("tutorial lesson learn training course", "books screen play check chat target"),
    "team-playbook": ("collaboration teamwork playbook", "target team chart chat books check"),
    "company-introduction": ("company business corporate brand", "city team screen chat play chart"),
    "company-update": ("update changes meeting", "mail calendar chart books team chat"),
    "product-launch": ("launch product release", "target spark screen check play mail"),
    "service-explainer": ("support service customers", "chat team calendar chart check mail"),
    "investor-pitch": ("investors startup pitch funding investment", "city screen team chart target mail"),
    "event-teaser": ("event teaser festival concert", "spark city team calendar mail badge"),
    "weekly-recap": ("week weekly recap highlights", "calendar play camera books heart target"),
    "creator-reel": ("reel reels shorts creator social", "camera play music spark heart chat"),
    "flash-sale": ("sale discount deal offer", "spark gift screen calendar chat check"),
    "podcast-preview": ("podcast episode interview", "music team chat books calendar play"),
}

_FALLBACK = {
    "other": "camera books spark heart music play",
    "birthday": "balloons gift cake music heart spark",
    "travel": "plane compass camera mountains sun city",
    "corporate": "city team chart screen target mail",
    "training": "books team screen check chat badge",
    "celebration": "heart rings mail calendar gift spark",
    "social": "camera play music spark chat heart",
}
OTHER_CUES = {
    "personal-milestone": "achievement goal success motivation",
    "thank-you-note": "thanks gratitude appreciation",
    "friendship-memories": "friends bestie",
    "love-letter": "romance romantic couple",
    "family-album": "parents childhood",
    "pet-adoption": "puppy dog kitten cat adopt adopting rescue pets",
    "mindful-pause": "mindfulness meditation relax breathing",
    "fitness-progress": "gym sports workout running marathon",
    "garden-diary": "plants gardening balcony seeds",
    "wildlife-journal": "wildlife nature birds animals forest",
    "food-story": "recipe cooking kitchen cuisine",
    "book-recommendation": "books novel reading",
    "creative-process": "artist art painting sketch drawing",
    "community-drive": "volunteers charity fundraiser cleanup",
    "event-announcement": "concert festival invite invitation",
    "science-explainer": "physics chemistry biology space astronomy",
    "technology-update": "software app tech gadget coding",
    "bedtime-tale": "fairytale fairy fable kids children",
    "spoken-poetry": "poem poems poetry verse",
}
for _slug, (_category, _, _shots) in EXTRA.items():
    _words = set(_slug.split("-")) - {"for", "the", "birthday", "day"}
    _words.update(OTHER_CUES.get(_slug, "").split())
    STYLES[_slug] = (" ".join(sorted(_words)), _FALLBACK[_category])


TRACKS = {"gentle": "Gentle piano", "energy": "Electric pop", "focus": "Studio groove", "studio_music": "Sunny strings"}


def match_template(templates, prompt, category):
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 330:
        raise ValueError("Enter a script of up to 330 characters.")
    words = set(re.findall(r"\w+", prompt.casefold()))
    candidates = [slug for slug, item in templates.items() if not category or item["category"] == category]
    if not candidates:
        raise ValueError("Choose an available category.")

    # Preserve automatic matching for callers using the original catalogue.
    if not category:
        candidates = [key for key in candidates if templates[key]["category"] != "other"] or candidates
    # Explicit occasions should outweigh incidental words like "party" or "team".
    if not category:
        for cues, group in (({"birthday", "bday"}, "birthday"),
                            ({"wedding", "anniversary", "graduation"}, "celebration"),
                            ({"vacation", "holiday", "trip", "travel"}, "travel"),
                            ({"onboarding", "training", "tutorial"}, "training"),
                            ({"corporate", "business", "startup"}, "corporate")):
            if words & cues:
                candidates = [key for key in candidates if templates[key]["category"] == group]
                category = group
                break

    if category == "birthday" and words & {"invite", "invitation", "rsvp"}:
        return "birthday-party-invite"

    def score(slug):
        title = set(slug.split("-")) - {"in", "a", "new", "day", "for", "the", "birthday"}
        if category == "other":
            return len((words - {"story", "you", "a", "the"}) & set(STYLES[slug][0].split()))
        return len(words.intersection(STYLES[slug][0].split())) * 2 + len(words & title)

    choice = max(candidates, key=score)
    if category == "other" and not score(choice):
        return "custom-story"
    if not score(choice) and not category:
        return "creator-reel"
    return choice


def soundtrack(prompt, category):
    words = set(re.findall(r"\w+", prompt.casefold()))
    for name, cues in (
        ("gentle", "romantic heartfelt calm gentle peaceful memories emotional wedding piano"),
        ("energy", "energetic exciting upbeat party dance fast adventure exciting pop"),
        ("focus", "professional business corporate focus training tutorial"),
        ("studio_music", "cheerful fun happy playful festive sunny"),
    ):
        if words.intersection(cues.split()):
            return name
    if category == "other":
        if words & {"quiet", "lantern", "love", "breath", "letter", "poetry", "family"}:
            return "gentle"
        if words & {"workout", "fitness", "run", "band", "finish"}:
            return "energy"
        if words & {"study", "science", "technology", "search"}:
            return "focus"
    return {"celebration": "gentle", "corporate": "focus", "training": "focus", "social": "energy"}.get(category, "studio_music")
