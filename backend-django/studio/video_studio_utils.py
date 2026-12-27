"""Shared validation and storyboard preparation for predefined videos."""

import re

from . import services
from .errors import Problem
from .limits import CREATION_PROMPT_MAX_LENGTH

NARRATION_LIMIT = 330


def scene_narration(prompt, scenes):
    """Keep explicit scene lines or distribute a short script around scene timing."""
    sections = [part.strip() for part in prompt.splitlines() if part.strip()]
    if len(sections) == len(scenes):
        return sections
    words = re.findall(r"\S+", prompt)
    lines = []
    for index, scene in enumerate(scenes):
        remaining_scenes = scenes[index:]
        if len(remaining_scenes) == 1:
            count = len(words)
        elif len(words) >= len(remaining_scenes):
            target = sum(len(word) + 1 for word in words) * scene["duration_seconds"] / sum(
                item["duration_seconds"] for item in remaining_scenes
            )
            count = 0
            size = 0
            for word in words[:len(words) - len(remaining_scenes) + 1]:
                sentence_break = count > 0 and size >= target * .7 and words[count - 1].endswith((".", "!", "?", "。", "！", "？"))
                if count and (sentence_break or size + len(word) > target):
                    break
                count += 1
                size += len(word) + 1
        else:
            count = min(1, len(words))
        lines.append(" ".join(words[:count]))
        words = words[count:]
    spare = NARRATION_LIMIT - sum(map(len, lines))
    for index, line in enumerate(lines):
        if not line:
            title = scenes[index]["title"][:max(0, spare)].rstrip()
            lines[index] = title
            spare -= len(title)
    return lines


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
    for scene, line in zip(scenes, scene_narration(prompt[:NARRATION_LIMIT], scenes), strict=True):
        scene["narration"] = line
    return {
        "template_id": slug,
        "prompt": prompt,
        "answers": response_answers,
        "scenes": scenes,
        "duration_seconds": elapsed,
        "photo": {"id": str(asset.pk), "mime": asset.mime, "size_bytes": asset.size} if asset else None,
        "preview_kind": "storyboard",
    }
