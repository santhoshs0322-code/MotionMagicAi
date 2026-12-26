"""Shared validation and storyboard preparation for predefined videos."""

from . import services
from .errors import Problem
from .limits import CREATION_PROMPT_MAX_LENGTH


def template_catalogue(templates, category):
    categories = {}
    selected = []
    for slug, template in templates.items():
        name = template["category"]
        categories[name] = categories.get(name, 0) + 1
        if category and name != category:
            continue
        selected.append({
            "id": slug,
            "title": template["title"],
            "category": name,
            "duration_seconds": sum(scene[2] for scene in template["scenes"]),
            "scene_count": len(template["scenes"]),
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


def prepare_template_preview(account, slug, template, data):
    prompt = _optional_text(data.get("prompt", ""), CREATION_PROMPT_MAX_LENGTH) or template["default_prompt"]
    answers = data.get("answers", {})
    questions = dict(template["questions"])
    if not isinstance(answers, dict) or answers.keys() - questions.keys():
        raise Problem("Use only the optional questions for this template.")
    response_answers = {}
    for question, answer in answers.items():
        text = _optional_text(answer, 240)
        if text:
            response_answers[question] = text

    asset = None
    if data.get("photo_id") is not None:
        asset = services.source_asset(account, data["photo_id"], "image", {})

    elapsed = 0
    scenes = []
    for scene_id, title, seconds, photo_slot in template["scenes"]:
        scene = {"id": scene_id, "title": title, "start_seconds": elapsed,
                 "duration_seconds": seconds, "photo_slot": photo_slot}
        if photo_slot and asset is not None:
            scene["photo_id"] = str(asset.pk)
        scenes.append(scene)
        elapsed += seconds
    return {
        "template_id": slug,
        "prompt": prompt,
        "answers": response_answers,
        "scenes": scenes,
        "duration_seconds": elapsed,
        "photo": {"id": str(asset.pk), "mime": asset.mime, "size_bytes": asset.size} if asset else None,
        "preview_kind": "storyboard",
    }
