"""Shared validation and storyboard preparation for predefined videos."""

import math
import re

from . import services
from .video_studio_language import GREETINGS, checked_language, language
from .video_studio_cards import plan_cards, TAGS
from .video_studio_styles import STYLES, soundtrack
from .errors import Problem
from .limits import CREATION_PROMPT_MAX_LENGTH

NARRATION_LIMIT = 330

SENTENCE_END = re.compile(r'[.!?।…。！？]+["”’\)\]]*(?=\s|$)|[。！？]+')
ABBREVIATION = re.compile(r"\b(?:(?i:mr|mrs|ms|dr|prof|sr|jr|st|vs|e\.g|i\.e)|[A-Z])\.$")


def _sentence_lines(prompt, slots):
    lines = []
    cursor = 0
    for ending in SENTENCE_END.finditer(prompt):
        line = prompt[cursor:ending.end()].strip()
        if ending.group() == "." and ABBREVIATION.search(line) and prompt[ending.end():].strip():
            continue
        if line:
            lines.append(line)
            cursor = ending.end()
    tail = prompt[cursor:].strip()
    if tail:
        lines.append(tail)
    if len(lines) <= slots:
        return lines
    # Group whole sentences when the script has more than the template's slots.
    return [
        " ".join(lines[index * len(lines) // slots:(index + 1) * len(lines) // slots])
        for index in range(slots)
    ]


# Bounded playback rates applied once to the whole narration, preserving pitch.
VOICE_RATES = {"slow": .80, "relaxed": .86, "lively": .95, "fast": 1.06}


def narration_pace(idea, category, planned=None):
    if re.search(r"\b(?:too fast|not (?:too )?fast|slow(?:ly)?|unhurried|gentle|soothing|calm)\b", idea, re.I):
        return "slow"
    if re.search(r"\b(fast|quick|rapid) (?:speech|narrat\w*|voice\w*)|\b(?:speak|talk|narrate) (?:fast|quickly)\b", idea, re.I):
        return "fast"
    if isinstance(planned, str) and planned in VOICE_RATES:
        return planned
    if re.search(r"\b(energetic|upbeat|exciting|lively)\b", idea, re.I):
        return "lively"
    return "slow" if category == "training" else "relaxed"


def _scene_seconds(line, minimum, canvas, pace):
    if not canvas:
        return max(minimum, math.ceil(len(line) / 16) + 1)
    # Preview only. The export uses the timestamps of the continuous voiceover.
    dense = len(re.findall(r"[ぁ-ヿ一-鿿가-힣]", line))
    speech = max(len(line.split()) / 2.5, (len(line) - dense) / 15 + dense / 5)
    pauses = len(re.findall(r"[,;:!?…。！，、।]", line)) * .2
    return max(1, math.ceil((speech + pauses) / VOICE_RATES[pace]))


def _scenes(template, prompt, asset=None, *, planned=False, canvas=False, pace="relaxed"):
    elapsed = 0
    result = []
    shots = template["scenes"]
    lines = [line.strip() for line in prompt.splitlines() if line.strip()]
    if len(lines) != len(shots) or not (planned or all(line.endswith((".", "!", "?", "。", "！", "？", "।")) for line in lines)):
        lines = _sentence_lines(prompt, len(shots))
    # Keep short scripts intact and let the score carry the other title cards.
    narration = {
        i * (len(shots) - 1) // max(1, len(lines) - 1): line
        for i, line in enumerate(lines)
    }
    for index, (scene_id, title, seconds, photo_slot) in enumerate(shots):
        line = narration.get(index, "")
        seconds = _scene_seconds(line, seconds, canvas, pace)
        row = {"id": scene_id, "layout_index": index, "title": title, "start_seconds": elapsed,
               "duration_seconds": seconds, "photo_slot": photo_slot, "narration": line}
        if asset is not None and photo_slot:
            row["photo_id"] = str(asset.pk)
            row["photo_slot"] = True
        result.append(row)
        elapsed += seconds
    return result, elapsed


def template_catalogue(templates, category):
    categories = {}
    selected = []
    for slug, template in templates.items():
        name = template["category"]
        categories[name] = categories.get(name, 0) + 1
        if category and name != category:
            continue
        scenes, duration = _scenes(template, template["default_prompt"])
        selected.append({
            "id": slug,
            "title": template["title"],
            "category": name,
            "duration_seconds": duration,
            "scene_count": len(scenes),
            "default_prompt": template["default_prompt"],
            "questions": [{"id": key, "label": label} for key, label in template["questions"]],
        })
    return {
        "total_count": len(templates),
        "filtered_count": len(selected),
        "categories": [{"id": category, "count": count} for category, count in categories.items()],
        "templates": selected,
    }


def _optional_text(value, maximum):
    if not isinstance(value, str) or len(value) > maximum or "\x00" in value:
        raise Problem("Invalid template text.")
    return value.strip()


# A photo can always be skipped. The existing animation fills its slot.
PHOTO_SUGGESTIONS = {
    "other": "Add a photo for the opening scene",
    "birthday": "Add a photo of the birthday star",
    "celebration": "Add a photo of the occasion",
    "travel": "Add a photo from your trip",
    "company-introduction": "Add a team photo",
    "product-launch": "Add a product photo",
    "new-hire-onboarding": "Add a team photo",
    "weekly-recap": "Add a highlight photo",
}
ANSWER_SHOTS = {"recipient": 0, "audience": 1, "message": 3, "destination": 0, "highlight": 3,
                "company": 0, "checklist": 3, "contact": 5, "offering": 2, "action": 5}


def template_inputs(slug, template, prompt):
    category = template["category"]
    photo = PHOTO_SUGGESTIONS.get(slug, PHOTO_SUGGESTIONS.get(category, ""))
    if re.search(r"\b(?:no|without|skip) (?:a |any )?(?:photos?|images?|pictures?)\b|text[ -]only", prompt, re.I):
        photo = ""
    elif re.search(r"\b(?:photos?|pictures?|images?)\b", prompt, re.I):
        photo = photo or "Add your photo"
    if not any(shot[3] for shot in template["scenes"]):
        photo = ""
    questions = dict(template["questions"])
    if category == "birthday":
        questions = {("recipient" if k == "audience" else k): v for k, v in questions.items() if k != "action"}
        questions["recipient"] = "Whose birthday is it?"
    if category == "travel" and slug != "weekend-in-jaipur":
        questions = {"message": "Which place should we highlight?"}
    if category == "celebration":
        questions = {"audience": "Who are we celebrating?", "message": "What is your personal message?"}
    if category in ("training", "corporate", "social") and "message" in questions:
        questions.pop("audience", None)
    known = {
        "recipient": r"birthday(?:,\s*|\s+(?:to |for )?)(?!(?:party|invite|invitation|video|wishes|wish|surprise|story|greeting|card|to|for)\b)\w+|\bfor \w+",
        "message": r"message|wish you|wishing|say |[.!?].+\w",
        "tone": r"heartfelt|festive|playful|emotional|fun|happy|upbeat|gentle",
        "audience": r"\bfor \w+",
        "company": r"\b(?:at|called|named|from) \w+",
        "destination": r"jaipur|\bto \w+",
        "highlight": r"visit|stop|highlight",
        "offering": r"offer|sell|provide",
        "action": r"subscribe|call |visit|contact|order|sign up|follow|register",
        "contact": r"contact|email|@",
        "checklist": r"first day|checklist",
    }
    missing = [{"id": key, "label": label} for key, label in questions.items()
               if not re.search(known[key], prompt, re.I)]
    return {"photo_label": photo, "questions": missing if len(_sentence_lines(prompt, 6)) < 6 else []}


def birthday_name(prompt):
    match = re.search(r"\bbirthday(?: wishes| party| video)?(?:,\s*|\s+(?:to|for)\s+|\s+)([^\W\d_][\w'-]{0,47})", prompt, re.I)
    if match and match[1].casefold() not in {
        "to", "for", "from", "in", "wishes", "wish", "party", "invitation", "invite", "story", "video",
        "surprise", "card", "greeting", "greetings", "with", "my", "our", "a", "the", "no", "without",
    }:
        return match[1]
    return ""


def _short_title(value):
    words = " ".join(value.split()).strip(" .!?")
    if len(words) > 40:
        words = words[:40].rsplit(" ", 1)[0]
    return words


def _script_headings(scenes):
    """Use custom script lines when a client has no matching AI title set."""
    for scene in scenes:
        text = scene["narration"]
        if not text:
            continue
        title = _short_title(re.sub(
            r"^(?:please )?(?:make|create|generate) (?:a |an )?(?:short )?(?:video|reel) (?:for|about|of) ",
            "", text, flags=re.I))
        if title:
            scene["title"] = title


def _photo_frame(raw):
    if not isinstance(raw, dict) or raw.keys() != {"mode", "x", "y", "zoom", "rotation"}:
        raise Problem("Invalid photo framing.")
    if raw["mode"] not in ("fit", "fill") or type(raw["rotation"]) is not int or raw["rotation"] not in (0, 90, 180, 270):
        raise Problem("Invalid photo orientation.")
    for key, low, high in (("x", -.45, .45), ("y", -.45, .45), ("zoom", .5, 3)):
        if type(raw[key]) not in (int, float) or not low <= raw[key] <= high:
            raise Problem("Invalid photo size or position.")
    return raw


def prepare_template_preview(account, slug, template, data):
    prompt = _optional_text(data.get("prompt", ""), min(CREATION_PROMPT_MAX_LENGTH, NARRATION_LIMIT)) or template["default_prompt"]
    answers = data.get("answers", {})
    questions = dict(template["questions"])
    if template["category"] == "birthday":
        questions["recipient"] = "Whose birthday is it?"
    if not isinstance(answers, dict) or answers.keys() - questions.keys():
        raise Problem("Use only the optional questions for this template.")
    response_answers = {}
    for question, answer in answers.items():
        text = _optional_text(answer, 240)
        if text:
            response_answers[question] = text

    titles = data.get("titles", [])
    canvas = data.get("canvas") is True
    pace = data.get("voice_pace", "relaxed")
    if not isinstance(pace, str) or pace not in VOICE_RATES:
        raise Problem("Invalid narration pace.")
    if not isinstance(titles, list) or not ((not titles or 4 <= len(titles) <= 12) if canvas else len(titles) in (0, 6)):
        raise Problem("Invalid number of scene titles.")
    titles = [_optional_text(title, 40) for title in titles]
    if any(not title for title in titles):
        raise Problem("Scene titles cannot be empty.")
    code = checked_language(data.get("language_code", "")) or language(prompt)
    birthday = template["category"] == "birthday"
    default_name = {"birthday-for-mom": "Mom", "birthday-for-dad": "Dad"}.get(slug, "Maya")
    name = response_answers.get("recipient") or birthday_name(prompt) or default_name
    if birthday:
        if len(name) > 48:
            raise Problem("Use a birthday name of up to 48 characters.")
        if prompt == template["default_prompt"] and slug in {"party-surprise", "birthday-for-mom", "birthday-for-dad"}:
            prompt = prompt.replace(default_name, name, 1)
        prompt = _optional_text(prompt.replace("[name]", name), NARRATION_LIMIT)
    asset = None
    if data.get("photo_id") is not None:
        asset = services.source_asset(account, data["photo_id"], "image", {})

    destination = response_answers.get("destination")
    if destination and len(destination) > 48:
        raise Problem("Use a destination of up to 48 characters.")
    if destination and slug == "weekend-in-jaipur" and prompt == template["default_prompt"] and destination.casefold() != "jaipur":
        prompt = (f"Welcome to {destination}. Let us explore the streets. Take in the view. "
                  "Find a favourite spot. Try the local food. Until next time!")
    if canvas and titles:
        if len([line for line in prompt.splitlines() if line.strip()]) != len(titles):
            raise Problem("Each scene needs one complete line.")
        template = dict(template, scenes=[(f"scene-{i}", titles[i], 0, i == 0 and asset is not None)
                                         for i in range(len(titles))])
    scenes, elapsed = _scenes(template, prompt, asset, planned=bool(titles), canvas=canvas, pace=pace)
    if canvas and asset is not None:
        scenes[0].update(photo_id=str(asset.pk), photo_slot=True)
    if not titles and slug == "weekend-in-jaipur" and "jaipur" not in prompt.casefold():
        scenes[4]["title"] = "Local flavours"
        scenes[0]["title"] = "The journey begins"
        scenes[1]["title"] = "Explore the streets"
    if not titles and data.get("prompt", "").strip() and prompt != template["default_prompt"]:
        _script_headings(scenes)
    for scene, title in zip(scenes, titles):
        scene["title"] = title.replace("[name]", name, 1) if birthday else title
    if birthday and (not canvas or not titles or "[name]" in data.get("prompt", "") or response_answers.get("recipient")):
        greeting = GREETINGS.get(code)
        if greeting:
            scenes[0]["title"] = greeting.format(name)
        elif name.casefold() not in scenes[0]["title"].casefold():
            scenes[0]["title"] += " · " + name
    if template["category"] == "travel" and not destination and "message" in response_answers:
        scenes[0]["title"] = _short_title(response_answers["message"]) or scenes[0]["title"]
    for key, value in response_answers.items():
        if template["category"] == "travel" and key == "message":
            continue
        if key in ANSWER_SHOTS and key != "recipient" and len(value) <= 48:
            scenes[min(len(scenes)-1, ANSWER_SHOTS[key])]["title"] = value
    edits = data.get("scene_edits")
    if canvas and "scene_edits" in data:
        if not isinstance(edits, list) or not 4 <= len(edits) <= 12:
            raise Problem("Use between 4 and 12 scenes.")
        # Rebuild the timeline from trusted positions. User edits may add, remove
        # or move shots, so the original template's photo slots no longer apply.
        scenes = [dict(id=f"scene-{i}", layout_index=i, photo_slot=False) for i in range(len(edits))]
        if asset is not None and not any(isinstance(row, dict) and "photo_id" in row for row in edits):
            scenes[0].update(photo_id=str(asset.pk), photo_slot=True)
    animations = STYLES[slug][1].split()
    for i, scene in enumerate(scenes):
        animation = animations[i % len(animations)]
        scene["animation"] = animation
        scene["template_id"] = slug
    if "scene_edits" in data:
        edits = data["scene_edits"]
        if not isinstance(edits, list) or len(edits) != len(scenes):
            raise Problem("Send all scenes together.")
        elapsed = 0
        for scene, row in zip(scenes, edits):
            if not isinstance(row, dict):
                raise Problem("Invalid scene.")
            title = _optional_text(row.get("title"), 96)
            line = _optional_text(row.get("narration"), 330)
            if not title or not line:
                raise Problem("Each scene needs a title and a voiceover.")
            duration = _scene_seconds(line, 0 if canvas else template["scenes"][scene["layout_index"]][2], canvas, pace)
            scene.update(title=title, narration=line, start_seconds=elapsed, duration_seconds=duration)
            elapsed += duration
        prompt = " ".join(s["narration"] for s in scenes)
        if len(prompt) > NARRATION_LIMIT:
            raise Problem("Keep the full voiceover within 330 characters.")
    plan_cards(account, scenes, template["category"])
    if canvas:
        # Assign unused artwork to new scenes without changing reviewed cards.
        if edits:
            reserved = {row["picture"] for row in edits if isinstance(row.get("picture"), str)}
            unused = iter([s["picture"] for s in scenes if s["picture"] not in reserved])
            for scene, row in zip(scenes, edits):
                if "picture" not in row:
                    scene["picture"] = next(unused)
        for scene, row in zip(scenes, data.get("scene_edits", [{}] * len(scenes))):
            scene["canvas"] = True
            for field, choices in (("font", ("Elegant", "Bold")), ("colour", ("Gold", "White", "Pink")),
                                   ("position", ("Top", "Middle", "Bottom"))):
                value = row.get(field, choices[0] if field != "font" or template["category"] in ("birthday", "celebration") else "Bold")
                if value not in choices:
                    raise Problem("Invalid canvas style.")
                scene[field] = value
            if "picture" in row:
                if row["picture"] not in [f"{key}-{i}" for key in TAGS for i in range(16)]:
                    raise Problem("Invalid canvas picture.")
                scene["picture"] = row["picture"]
            if "photo_id" in row:
                scene.pop("photo_id", None)
                scene["photo_slot"] = bool(row["photo_id"])
                if scene["photo_slot"]:
                    scene["photo_id"] = str(services.source_asset(account, row["photo_id"], "image", {}).pk)
            if scene.get("photo_id") and "frame" in row:
                scene["frame"] = _photo_frame(row["frame"])
    return {
        "music": soundtrack(response_answers.get("tone", prompt), template["category"]),
        "template_id": slug,
        "prompt": prompt,
        "answers": response_answers,
        "scenes": scenes,
        "duration_seconds": elapsed,
        "photo": {"id": str(asset.pk), "mime": asset.mime, "size_bytes": asset.size} if asset else None,
        "preview_kind": "storyboard",
    }
