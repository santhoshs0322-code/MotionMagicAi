"""Pick artwork once per storyboard and keep the choices in the quoted scenes."""
import random
import base64
import io
from functools import lru_cache
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from .video_studio_birthday import _letter

ART = Path(__file__).with_name("cards")
LAYOUTS = ("cinema", "postcard", "gallery")
# Position in each tuple matches the file suffix in cards/2k.
TAGS = {
    "birthday": ("cake rainbow slice", "flowers cake pink", "balloons rainbow", "cupcake yellow",
                 "cupcakes strawberry", "flowers garden", "sprinkles donut", "dance disco confetti",
                 "wish chocolate cake", "gift surprise", "sparklers night", "confetti party",
                 "cupcakes", "music concert", "party balloons", "gifts ribbon"),
    "travel": ("flight plane journey", "hike mountains", "kerala backwaters", "paris france",
               "jaipur rajasthan", "waterfall forest", "lake camping", "desert dunes",
               "road highway", "street coast italy", "forest trees", "agra taj mahal",
               "beach island", "boat lake", "food barbecue", "coral diving"),
    "celebration": ("wedding bouquet anniversary", "friends toast dinner", "festival friends cheer", "event stage",
                    "home housewarming", "children play", "harvest vegetables", "holi colours",
                    "christmas", "fireworks year", "lights dreams", "wedding marriage",
                    "flowers bouquet", "dinner gathering", "wedding reception", "sunset love"),
    "corporate": ("company business", "team meeting", "plant office", "keynote conference",
                  "manufacturing factory", "technology software code", "property estate", "logistics shipping",
                  "fashion retail", "sustainability green", "restaurant", "coffee",
                  "partnership agreement", "stock market trading", "office workspace", "global network"),
    "training": ("workshop teacher", "construction architecture", "study notes", "online learning",
                 "listen communication", "speaking presentation", "time plan", "books reading",
                 "plants garden", "nature conservation", "drawing painting", "design laptop",
                 "coffee barista", "kitchen cooking", "retail fashion", "camera photography"),
    "social": ("podcast audio", "creator photography", "gaming", "dj concert",
               "fashion outfit", "fitness gym", "food", "desk office", "dance", "shopping checkout",
               "morning coffee", "book reading", "art painting", "dog puppy", "beauty makeup", "shopping sale"),
}
# Only include occasion-specific pictures when requested. Share neutral shots
# between related subjects so even generic scripts have two full decks.
POOLS = {
    "other": {"travel": [1, 5, 6, 7, 8, 9, 12], "training": [2, 8, 10, 15],
              "social": [7, 10, 12], "celebration": [15]},
    "birthday": {"birthday": [0, 1, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15]},
    "travel": {"travel": [0, 1, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15], "training": [15]},
    "celebration": {"celebration": [9, 12, 13, 15], "birthday": [5, 7, 9, 11, 14, 15, 13, 10]},
    "corporate": {"corporate": [0, 1, 3, 5, 9, 12, 13, 14, 15], "training": [2, 4, 6, 11]},
    "training": {"training": [0, 2, 3, 4, 5, 6, 7, 11], "corporate": [1, 3, 5, 12, 13]},
    "social": {"social": [0, 1, 3, 7, 8, 10, 12], "training": [2, 11, 15], "birthday": [7, 13, 14]},
}


def choose_cards(scenes, category, previous=()):
    old = {s.get("picture") for s in previous}
    layout = random.choice([key for key in LAYOUTS if not previous or key != previous[0].get("design")])
    pool = {(key, i) for key, indices in POOLS[category].items() for i in indices}
    words = [set(re.findall(r"\w+", (s["title"] + " " + s["narration"]).casefold())) for s in scenes]
    if category == "birthday":
        words[0].update(("cake", "gift", "balloons"))
    script = set.union(*words)
    if category == "other":
        # Match across the artwork library, including when narration is translated.
        subject = scenes[0].get("template_id", "")
        cues = set(subject.split("-"))
        cues.update({
            "creative-process": ["painting", "drawing"], "pet-adoption": ["dog"],
            "mindful-pause": ["forest", "lake"], "family-album": ["home"],
            "community-drive": ["recycle", "garden"], "event-announcement": ["concert"],
            "bedtime-tale": ["lanterns", "stars"], "love-letter": ["sunset", "love"],
            "personal-milestone": ["award"], "food-story": ["chef", "cooking"],
            "wildlife-journal": ["lake", "forest"], "thank-you-note": ["flowers"],
            "friendship-memories": ["train"], "spoken-poetry": ["beach", "sunset"],
        }.get(subject, ()))
        words[0].update(cues)
        script.update(cues)
        sources = TAGS
    else:
        sources = (category,)
    pool.update((key, i) for key in sources for i, tags in enumerate(TAGS[key]) if script.intersection(tags.split()))
    available = {f"{key}-{i}": TAGS[key][i].split() for key, i in pool if f"{key}-{i}" not in old}
    if len(available) < len(scenes):
        for key, i in pool:
            available.setdefault(f"{key}-{i}", TAGS[key][i].split())
    # Reserve the best matches first so generic opening scenes cannot take them.
    remaining = set(range(len(scenes)))
    while remaining:
        _, _, index, picture = max(
            ((key not in old) * 100 + len(words[i].intersection(tags)), random.random() + .75 * key.startswith(category + "-"), i, key)
            for i in remaining for key, tags in available.items()
        )
        scenes[index].update(picture=picture, design=layout, artwork_version=2)
        remaining.remove(index)
        del available[picture]


def last_cards(account, category):
    from .models import Job
    previous = None
    if account:
        previous = (Job.objects.filter(account=account, quote__payload__template_category=category)
                    .order_by("-created_at").values_list("quote__payload__scenes", flat=True).first())
    return previous or ()


def plan_cards(account, scenes, category):
    choose_cards(scenes, category, last_cards(account, category))


def ensure_fresh_cards(quote):
    # Recheck under submit_job's account lock, after the idempotency check.
    scenes = quote.payload.get("scenes")
    category = quote.payload.get("template_category")
    # Canvas artwork has already been selected and reviewed by the user.
    if category not in POOLS or not scenes or "picture" not in scenes[0] or scenes[0].get("canvas"):
        return
    previous = last_cards(quote.account, category)
    if previous and (previous[0].get("design") == scenes[0]["design"] or
                     {s.get("picture") for s in previous}.intersection(s["picture"] for s in scenes)):
        choose_cards(scenes, category, previous)
        quote.save(update_fields=["payload"])


@lru_cache(maxsize=96)
def thumbnail(key, hd=False):
    # Legacy Android clients cap the entire response at 512 KiB. Even with
    # twelve scenes, leave room for the storyboard and base64 expansion.
    budget = 116000 if hd else 28000
    image = _picture(key, 2)
    for side in ((768, 640, 512) if hd else (320, 272)):
        image.thumbnail((side, side), Image.Resampling.LANCZOS)
        for quality in (88, 78, 66, 50):
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=quality)
            if buffer.tell() <= budget:
                return base64.b64encode(buffer.getvalue()).decode("ascii")
    raise ValueError("Template preview exceeds the size limit")


def _picture(key, version=1):
    category, number = key.split("-")
    i = int(number)
    if category not in TAGS or not 0 <= i < 16:
        raise ValueError("Unknown template picture")
    if version == 2:
        with Image.open(ART / "2k" / f"{category}-{i}.webp") as image:
            return image.convert("RGB")
    # Jobs already queued before the upgrade retain their original pictures.
    with Image.open(ART / f"{category}.png") as sheet:
        x, y = i % 4 * sheet.width // 4, i // 4 * sheet.height // 4
        return sheet.crop((x+5, y+5, x+sheet.width//4-5, y+sheet.height//4-5)).convert("RGB")


def frame_photo(image, size, frame):
    # Offsets are fractions of the canvas, measured from its centre.
    if frame["rotation"]:
        image = image.rotate(-frame["rotation"], expand=True)
    w, h = size
    fit = min if frame["mode"] == "fit" else max
    scale = fit(w / image.width, h / image.height) * frame["zoom"]
    left = image.width / 2 - w * (.5 + frame["x"]) / scale
    top = image.height / 2 - h * (.5 + frame["y"]) / scale
    # Sample directly into the output to avoid allocating oversized zoomed images.
    return image.transform(size, Image.Transform.AFFINE, (1 / scale, 0, left, 0, 1 / scale, top),
                           Image.Resampling.BICUBIC, fillcolor="#14132e")


def compose(scene, size, spoken, photo, wrap, category, palette):
    w, h = size
    base, _, accent, _ = palette
    design = scene["design"]
    image = photo.convert("RGB") if photo is not None else _picture(scene["picture"], scene.get("artwork_version"))
    if scene.get("canvas"):
        paper = (frame_photo(image, size, scene["frame"]) if photo is not None and scene.get("frame")
                 else ImageOps.fit(image, size, Image.Resampling.LANCZOS))
        layer = Image.new("RGBA", size)
        y = int(h * {"Top": .08, "Middle": .36, "Bottom": .53}[scene["position"]])
        shade = Image.new("L", (1, h))
        shade.putdata([int(max(0, 150 - 480 * abs(i/h - y/h - .13), 196 - 720 * abs(i/h - .91) if spoken else 0)) for i in range(h)])
        paper.paste("#08071a", (0, 0, w, h), shade.resize(size))
        ink = {"Gold": "#ffe1a0", "White": "#ffffff", "Pink": "#ffabd5"}[scene["colour"]]
        _letter(layer, scene["title"], (w//14, y, w*6//7, h//4), "gold", wrap,
                script=scene["font"] == "Elegant", ink=ink)
        if spoken:
            _letter(layer, spoken, (w//14, int(h*.81), w*6//7, int(h*.15)), "gold", wrap, caption=True, ink="#ffffff")
        return paper, layer
    light = design == "postcard"
    paper = Image.new("RGB", size, "#fff5e8" if light else base)
    wide = w > h
    if design == "cinema" and photo is None:
        paper = ImageOps.fit(image, size, Image.Resampling.LANCZOS)
        shade = Image.linear_gradient("L").point(lambda v: min(248, max(0, (v-70)*2)))
        paper.paste(base, (0, 0, w, h), shade.resize(size))
        area = (.055, .56, .89, .39)
    else:
        pad = int(min(size) * (.045 if light else .07))
        frame = (w//2-2*pad, h-2*pad) if wide else (w-2*pad, int(h*.61)-2*pad)
        fit = ImageOps.contain if photo is not None else ImageOps.fit
        pic = fit(image, frame, Image.Resampling.LANCZOS)
        x, y = pad+(frame[0]-pic.width)//2, pad+(frame[1]-pic.height)//2
        mask = Image.new("L", pic.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, pic.width - 1, pic.height - 1), 0 if light else pad, fill=255)
        paper.paste(pic, (x, y), mask)
        area = (.51, .21, .44, .58) if wide else (.06, .62, .88, .33)
        x, y = int(w*(area[0]+area[2]/2)), int(h*area[1])-8
        ImageDraw.Draw(paper).rectangle((x - 32, y, x + 32, y + 3), fill=base if light else accent)
    layer = Image.new("RGBA", size)
    x, y, width, height = (round(v*n) for v, n in zip(area, (w, h, w, h)))
    title_h = int(height*(.52 if spoken else .78))
    script = category in ("birthday", "celebration") and design != "gallery"
    _letter(layer, scene["title"], (x, y if spoken else y+(height-title_h)//2, width, title_h),
            "party" if light else "gold", wrap, script=script, ink=base if light else accent)
    if spoken:
        _letter(layer, spoken, (x, y+title_h+12, width, height-title_h-12),
                "party" if light else "gold", wrap, caption=True, ink=base if light else "#ffffff")
    return paper, layer
