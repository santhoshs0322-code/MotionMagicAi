"""Draw and animate the artwork and typography for a template scene."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

SIZE = (540, 960)
ART = Path(__file__).parent / "static" / "motion_web"
FONT = Path("/usr/share/fonts/truetype/dejavu")
SCENES = (
    ("brand-v3-hero.webp", "#ffbd66", "#29124a", "DejaVuSans-Bold.ttf", 122, 1),
    ("brand-v3-image.webp", "#ff91ca", "#34143e", "DejaVuSerif-Bold.ttf", 454, -1),
    ("brand-v3-photo.webp", "#7af0f2", "#13334f", "DejaVuSans-Bold.ttf", 105, 1),
    ("brand-v3-text.webp", "#b7a2ff", "#271840", "DejaVuSerif-Bold.ttf", 456, -1),
    ("brand-v3-long.webp", "#ffd395", "#392044", "DejaVuSans-Bold.ttf", 350, 1),
)


def _wrap(draw, text, font, width):
    lines = []
    line = ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if line and draw.textlength(candidate, font=font) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return "\n".join(lines)


def render_scene(ffmpeg, directory, index, scene, audio, photo, subtitles):
    artwork, accent, shade, title_font, top, direction = SCENES[index % len(SCENES)]
    background_file = directory / f"visual-{index}.jpg"
    overlay_file = directory / f"type-{index}.png"
    with Image.open(ART / artwork) as source:
        background = ImageOps.fit(source.convert("RGB"), SIZE, centering=(.67, .5))
    background = Image.blend(background, Image.new("RGB", SIZE, shade), .23)
    if photo is not None:
        framed = ImageOps.contain(photo, (452, 480))
        offset = ((SIZE[0] - framed.width) // 2, 190 if top > 330 else 375)
        background.paste(framed, offset)
    background.save(background_file, quality=91)

    overlay = Image.new("RGBA", SIZE)
    draw = ImageDraw.Draw(overlay)
    label = ImageFont.truetype(str(FONT / "DejaVuSans-Bold.ttf"), 20)
    heading = ImageFont.truetype(str(FONT / title_font), 46)
    caption = ImageFont.truetype(str(FONT / "DejaVuSans.ttf"), 24)
    title = _wrap(draw, scene["title"], heading, 410)
    bottom = top + 90 + 58 * (title.count("\n") + 1)
    draw.rounded_rectangle((26, top, 514, bottom), radius=26, fill=(13, 9, 32, 225))
    draw.rounded_rectangle((46, top + 25, 98, top + 31), radius=3, fill=accent)
    draw.text((118, top + 15), f"SCENE {index + 1:02d}", font=label, fill=accent)
    draw.multiline_text((46, top + 55), title, font=heading, fill="#fff8ef", spacing=5)
    if subtitles and scene["narration"]:
        words = _wrap(draw, scene["narration"], caption, 412)
        caption_top = 887 - (words.count("\n") + 1) * 31 - 22
        draw.rounded_rectangle((26, caption_top, 514, 887), radius=20, fill=(12, 8, 28, 226))
        draw.multiline_text((50, caption_top + 13), words, font=caption, fill="#fff8ef", spacing=5)
    overlay.save(overlay_file)

    seconds = scene["duration_seconds"]
    video = directory / f"part-{index}.mp4"
    # The artwork moves independently while headings and captions stay legible.
    x = "iw/2-iw/zoom/2" + ("+on/12" if direction > 0 else "-on/12")
    visual = (
        f"[0:v]scale=1080:1920,zoompan=z='1.035+0.00055*on':x='{x}':y='ih/2-ih/zoom/2':"
        f"d={seconds * 24}:s=540x960:fps=24[bg];"
        f"[bg][1:v]overlay,fade=t=in:d=0.2,fade=t=out:st={seconds - .2}:d=0.2,format=yuv420p[v]"
    )
    ffmpeg("-filter_complex_threads", 1, "-i", background_file, "-i", overlay_file, "-i", audio,
           "-filter_complex", visual, "-map", "[v]", "-map", "2:a", "-t", seconds,
           "-c:v", "libx264", "-threads", 2, "-preset", "veryfast", "-c:a", "aac", video)
    return video
