"""Shared validation and storyboard preparation for predefined videos."""

import math
import re

from . import services
from .video_studio_styles import STYLES, soundtrack
from .errors import Problem
from .limits import CREATION_PROMPT_MAX_LENGTH

NARRATION_LIMIT = 330

SENTENCE_END = re.compile(r'[.!?…。！？]+["”’\)\]]*(?=\s|$)|[。！？]+')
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


def _scenes(template, prompt, asset=None):
    elapsed = 0
    result = []
    shots = template["scenes"]
    lines = _sentence_lines(prompt, len(shots))
    # Keep short scripts intact and let the score carry the other title cards.
    narration = {
        i * (len(shots) - 1) // max(1, len(lines) - 1): line
        for i, line in enumerate(lines)
    }
    for index, (scene_id, title, seconds, photo_slot) in enumerate(shots):
        line = narration.get(index, "")
        seconds = max(seconds, math.ceil(len(line) / 16) + 1)
        row = {"id": scene_id, "layout_index": index, "title": title, "start_seconds": elapsed,
               "duration_seconds": seconds, "photo_slot": photo_slot, "narration": line}
        if asset is not None and (photo_slot or index == 0):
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


def prepare_template_preview(account, slug, template, data):
    prompt = _optional_text(data.get("prompt", ""), min(CREATION_PROMPT_MAX_LENGTH, NARRATION_LIMIT)) or template["default_prompt"]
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

    scenes, elapsed = _scenes(template, prompt, asset)
    for scene, animation in zip(scenes, STYLES[slug][1].split(), strict=True):
        scene["animation"] = animation
    return {
        "music": soundtrack(prompt, template["category"]),
        "template_id": slug,
        "prompt": prompt,
        "answers": response_answers,
        "scenes": scenes,
        "duration_seconds": elapsed,
        "photo": {"id": str(asset.pk), "mime": asset.mime, "size_bytes": asset.size} if asset else None,
        "preview_kind": "storyboard",
    }
