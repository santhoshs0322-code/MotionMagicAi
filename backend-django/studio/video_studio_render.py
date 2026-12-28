"""Render kinetic typography over generated color backgrounds."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat
from .video_studio_styles import TRACKS, STYLES

FORMATS = {"9:16": (540, 960), "16:9": (960, 540), "1:1": (720, 720)}
FONT = Path("/usr/share/fonts/truetype/dejavu")
PALETTES = {
    "travel": ("#082f38", "#246c65", "#ffc779", "#aaead4"),
    "birthday": ("#1c0935", "#b32a71", "#ffa3bd", "#ffd581"),
    "celebration": ("#26152d", "#a85443", "#ffcb9e", "#f8a8cd"),
    "corporate": ("#091b3a", "#085c7a", "#81eddf", "#abd7ff"),
    "training": ("#102b2d", "#346a58", "#d9f4af", "#87e3ca"),
    "social": ("#180f46", "#3d44b1", "#bdaaff", "#ffb6de"),
}
TITLE_FONTS = {
    "birthday": "DejaVuSerif-Bold.ttf",
    "celebration": "DejaVuSerif.ttf",
    "travel": "DejaVuSansMono-Bold.ttf",
    "training": "DejaVuSans.ttf",
    "corporate": "DejaVuSans-Bold.ttf",
    "social": "DejaVuSans-Bold.ttf",
}


def mix_score(ffmpeg, listing, video, duration, track="studio_music"):
    music = Path(__file__).with_name(f"{track}.mp3" if track in TRACKS else "studio_music.mp3")
    mix = (
        f"[1:a]volume=0.14,afade=t=in:d=0.5,afade=t=out:st={duration - 1}:d=1[bed];"
        "[0:a][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=false[mix]"
    )
    ffmpeg("-f", "concat", "-safe", 1, "-i", listing, "-stream_loop", -1, "-i", music,
           "-filter_complex", mix, "-map", "0:v", "-map", "[mix]", "-c:v", "copy",
           "-c:a", "aac", "-movflags", "+faststart", video)


def _wrap(draw, text, font, width):
    lines = []
    line = ""
    for word in text.split():
        while draw.textlength(word, font=font) > width:
            if line:
                lines.append(line)
                line = ""
            cut = max(1, len(word) // 2)
            while cut > 1 and draw.textlength(word[:cut], font=font) > width:
                cut //= 2
            lines.append(word[:cut])
            word = word[cut:]
        candidate = f"{line} {word}".strip()
        if line and draw.textlength(candidate, font=font) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return "\n".join(lines)


def _layout(size, shot):
    """Return separate bounds for copy and media, in x, y, width, height."""
    width, height = size
    if width > height:
        return (48, 44, 414, 452), (490, 62, 430, 416)
    art_height = 410 if width < height else 324
    text_height = height - art_height - 80
    text_y, art_y = (40, height - art_height - 28) if shot % 2 else (height - text_height - 40, 28)
    return (42, text_y, width - 84, text_height), (34, art_y, width - 68, art_height)


def _background(base, glow, size, art, category, accent):
    width, height = size
    backdrop = Image.new("RGB", size, base)
    lighting = Image.new("L", size)
    draw = ImageDraw.Draw(lighting)
    x, y, w, h = art
    draw.ellipse((x - 110, y - 110, x + w + 110, y + h + 110), fill=215)
    backdrop = Image.composite(Image.new("RGB", size, glow), backdrop, lighting.filter(ImageFilter.GaussianBlur(120)))
    draw = ImageDraw.Draw(backdrop, "RGBA")
    cx, cy = x + w // 2, y + h // 2
    if category in ("birthday", "celebration"):
        for i in range(36):
            px, py = x + i * 137 % w, y + i * 61 % h
            radius = 2 + i % 6
            if category == "birthday":
                draw.line((px, py, px + i % 13 - 6, py + radius), fill=BIRTHDAY_COLORS[i % 5] + "b0", width=4)
            else:
                draw.ellipse((px-radius, py-radius, px+radius, py+radius), fill=accent + "52")
    elif category == "travel":
        for radius in (119, 158, 195):
            draw.arc((cx-radius, cy-radius, cx+radius, cy+radius), 205, 346, fill=accent+"55", width=2)
    elif category == "social":
        for i in range(-2, 3):
            draw.line((cx-150+i*52, cy+122, cx+150+i*52, cy-122), fill=accent+"26", width=14)
    elif category == "training":
        for px in range(x, x+w, 26):
            for py in range(y, y+h, 26):
                draw.ellipse((px, py, px+2, py+2), fill=accent+"55")
    else:
        for offset in (0, 18, 36):
            draw.rounded_rectangle((x+offset, y+offset, x+w-offset, y+h-offset), 32, outline=accent+"33", width=2)
    return backdrop


def _photo_layer(photo, accent, size, art):
    layer = Image.new("RGBA", size)
    draw = ImageDraw.Draw(layer)
    left, top, width, height = art
    framed = ImageOps.contain(photo.convert("RGB"), (width - 28, height - 32))
    x = left + (width - framed.width) // 2
    y = top + (height - framed.height) // 2
    bright = ImageStat.Stat(framed.resize((32, 32)).convert("L")).mean[0] > 145
    border = "#211835" if bright else accent
    draw.rounded_rectangle((x - 6, y - 6, x + framed.width + 6, y + framed.height + 6), 18, fill=border)
    mask = Image.new("L", framed.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, framed.width - 1, framed.height - 1), 13, fill=255)
    layer.paste(framed, (x, y), mask)
    return layer


BIRTHDAY_COLORS = ("#ffd36b", "#ff9bc9", "#77f4ed", "#c6a9ff", "#fff1bc")


def _fit(draw, text, face, maximum, width, height):
    for points in range(maximum, 7, -1):
        font = ImageFont.truetype(str(FONT / face), points)
        if maximum > 28 and points > 20 and any(draw.textlength(word, font=font) > width for word in text.split()):
            continue
        lines = _wrap(draw, text, font, width)
        bounds = draw.multiline_textbbox((0, 0), lines, font=font, spacing=5)
        if bounds[3] <= height and bounds[2] <= width:
            return font, lines, bounds[3]
    raise ValueError("Template text exceeds available space")


def _typography(headline, spoken, accent, shot, category, size, bounds):
    layer = Image.new("RGBA", size)
    draw = ImageDraw.Draw(layer)
    left, top, width, height = bounds
    if category == "social":
        headline = headline.upper()
    birthday = category == "birthday"
    face = TITLE_FONTS.get(category, TITLE_FONTS["social"])
    heading, title, title_height = _fit(draw, headline, face, 74 if birthday else 62,
                                         width - 14, min(164, height // 2))
    total = title_height
    if spoken:
        body, words, body_height = _fit(draw, spoken, "DejaVuSans.ttf", 28, width, height - total - 28)
        total += body_height + 28
    y = top + (height - total) // 2
    if birthday:
        step = heading.getbbox("A")[3] + 5
        for row, line in enumerate(title.splitlines()):
            for i, char in enumerate(line):
                x = left + draw.textlength(line[:i], font=heading)
                draw.text((x, y + row * step), char, font=heading, fill=BIRTHDAY_COLORS[(i+shot) % 5])
    else:
        draw.multiline_text((left, y), title, font=heading, fill="#fff8f1", spacing=5)
    if spoken:
        draw.multiline_text((left, y + title_height + 28), words, font=body, fill=accent, spacing=5)
    return layer


def render_scene(ffmpeg, directory, index, scene, audio, photo, subtitles, *, category="", aspect_ratio="9:16"):
    size = FORMATS[aspect_ratio]
    base, glow, first, second = PALETTES.get(category, PALETTES["social"])
    accent = (first, second)[index % 2]
    background_file = directory / f"visual-{index}.jpg"
    overlay_file = directory / f"type-{index}.png"
    photo_file = directory / f"photo-{index}.png"
    shot = scene.get("layout_index", index) % 6
    bounds, art = _layout(size, shot)
    _background(base, glow, size, art, category, accent).save(background_file, quality=92)
    _typography(scene["title"], scene["narration"] if subtitles else "", accent, shot,
                category, size, bounds).save(overlay_file)
    animation = scene.get("animation")
    if not animation:
        # Earlier quotes predate the animation field.
        defaults = {"birthday": "party-surprise", "travel": "weekend-in-jaipur", "training": "quick-tutorial",
                    "corporate": "company-introduction", "celebration": "anniversary"}
        animation = STYLES[defaults.get(category, "creator-reel")][1].split()[shot]
    motif_file = Path(__file__).parent / "motion" / f"{animation}.mp4"
    seconds = scene["duration_seconds"]
    video = directory / f"part-{index}.mp4"
    x, y, w, h = art
    width = min(w, h * 4 // 3) // 2 * 2
    photo_args = []
    photo_filter = ""
    background = "[bg]"
    if photo is not None:
        _photo_layer(photo, accent, size, art).save(photo_file)
        photo_args = ["-i", photo_file]
        photo_filter = "[bg][4:v]overlay[framed];"
        background = "[framed]"
        width = 108
        x += w - width
        y += h - 78
    else:
        x += (w - width) // 2
        y += (h - width * 3 // 4) // 2
    speed = {"corporate": 0.55, "travel": 0.9, "training": 0.7, "celebration": 1.2,
             "birthday": 0.65, "social": 0.35}.get(category, 0.8)
    easing = f"pow(max(0,1-t/{speed}),3)"
    entrance = f"{28 if shot % 2 else -28}*{easing}"
    lift = f"18*{easing}"
    if category == "birthday":
        entrance = "0"
        lift = "42*exp(-5*t)*cos(13*t)"
    elif category == "celebration":
        entrance = "0"
    motion = f"x='{x}':y='{y}+5*sin(t*1.7)'"
    if photo is None and animation == "plane":
        motion = f"x='{x}-75+150*t/{seconds}':y='{y}+22-44*t/{seconds}'"
    elif photo is None and animation == "balloons":
        motion = f"x='{x}+12*sin(t*2)':y='{y}+32-64*t/{seconds}'"
    visual = (
        f"[0:v]zoompan=z='1+0.0004*on':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':"
        f"d={seconds * 24}:s={size[0]}x{size[1]}:fps=24[bg];{photo_filter}"
        f"[3:v]scale={width}:-2,format=rgba,colorkey=black:0.06:0.07[art];"
        f"{background}[art]overlay={motion}[illustrated];"
        f"[illustrated][1:v]overlay=x='{entrance}':y='{lift}',"
        f"fade=t=in:d=0.14,fade=t=out:st={seconds - .18}:d=0.18,format=yuv420p[v]"
    )
    ffmpeg("-filter_complex_threads", 1, "-i", background_file, "-i", overlay_file, "-i", audio, "-stream_loop", -1, "-i", motif_file, *photo_args,
           "-filter_complex", visual, "-map", "[v]", "-map", "2:a", "-t", seconds,
           "-c:v", "libx264", "-threads", 2, "-preset", "veryfast", "-c:a", "aac", video)
    return video
