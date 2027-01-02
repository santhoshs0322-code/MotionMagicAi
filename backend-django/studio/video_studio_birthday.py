"""Birthday cards with a shuffled, quote-stable set of local backgrounds."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from .video_studio_language import draw_shaped, needs_shaping, script_font

ART = Path(__file__).with_name("birthday")
STYLES = ("gold", "rose", "party")


def _paper(style, tile, size):
    # Preserve the original proportions of centrepieces on wide cards.
    with Image.open(ART / f"{style}.png") as sheet:
        side = sheet.width // 2
        x, y = tile % 2 * side, tile // 2 * side
        square = sheet.crop((x + 5, y + 5, x + side - 5, y + side - 5))
    w, h = size
    short = min(size)
    square = square.resize((short, short), Image.Resampling.LANCZOS)
    if w == h:
        return square
    if w > h and (style, tile) in CENTREPIECES:
        paper = ImageOps.fit(square, size).filter(ImageFilter.GaussianBlur(24))
        mask = Image.new("L", (short, 1), 255)
        for i in range(short // 6):
            mask.putpixel((i, 0), 1530 * i // short)
            mask.putpixel((short-1-i, 0), 1530 * i // short)
        paper.paste(square, ((w-h)//2, 0), mask.resize(square.size))
        return paper
    if w > h:
        square = square.transpose(Image.Transpose.TRANSPOSE)
    tall = max(size)
    paper = Image.new("RGB", (short, tall))
    edge = short * 2 // 5
    paper.paste(square.crop((0, 0, short, edge)))
    band = square.crop((0, edge, short, short - edge))
    paper.paste(band.resize((short, tall - 2 * edge)), (0, edge))
    paper.paste(square.crop((0, short - edge, short, short)), (0, tall - edge))
    return paper.transpose(Image.Transpose.TRANSPOSE) if w > h else paper


def _letter(layer, text, box, style, wrap, *, script=False, caption=False, ink=None):
    x, y, width, height = box
    draw = ImageDraw.Draw(layer)
    text = " ".join(text.split())
    if not text:
        return
    if script and any(ord(c) > 591 for c in text):
        script = False
    if needs_shaping(text):
        draw_shaped(layer, text, box, ink or ("#ffe1a0" if style == "gold" else "#462060"), caption=caption)
        return
    regional = script_font(text)
    face = regional or ART / ("greatvibes.ttf" if script else "fredoka.ttf")
    # Fit by actual ink bounds, including the flourishes of script letters.
    scale = max(1, min(layer.size) / (720 if layer.width == layer.height else 540))
    low, high = 1, min(height * 2, round((32 if caption else 164) * scale))
    best = None
    while low <= high:
        points = (low + high) // 2
        font = ImageFont.truetype(str(face), points)
        if not script and not regional:
            font.set_variation_by_axes([500 if caption else 650, 100])
        if points > 19 and any(draw.textlength(word, font=font) > width for word in text.split()):
            high = points - 1
            continue
        lines = wrap(draw, text, font, width)
        left, top, right, bottom = draw.multiline_textbbox((0, 0), lines, font=font, align="center")
        if right - left > width or bottom - top > height:
            high = points - 1
        else:
            best = (font, lines, left, top, right, bottom)
            low = points + 1
    if best is None:
        raise ValueError("Birthday text exceeds available space")
    font, lines, left, top, right, bottom = best
    pos = (x + (width - right - left) // 2, y + (height - top - bottom) // 2)
    if ink:
        draw.multiline_text(pos, lines, font=font, fill=ink, align="center",
                            stroke_width=int(script and font.size > 46 and not caption))
        return
    ink = {"gold": "#ffe1a0", "rose": "#871034", "party": "#462060"}[style]
    if caption:
        draw.multiline_text(pos, lines, font=font, fill=ink, align="center")
        return
    mask = Image.new("L", layer.size)
    ImageDraw.Draw(mask).multiline_text(pos, lines, font=font, fill=255, align="center",
                                       stroke_width=1 if script and font.size > 46 else 0)
    for offset in range(4, 0, -1):
        layer.paste("#813d09" if style == "gold" else "#ffffff",
                    (0, offset, layer.width, layer.height + offset), mask)
    if style == "gold":
        foil = Image.new("RGB", (1, layer.height))
        for row in range(layer.height):
            shine = abs((row - y) % 64 - 32) / 32
            foil.putpixel((0, row), (255, int(173 + 78 * shine), int(60 + 164 * shine)))
        layer.paste(foil.resize(layer.size), (0, 0), mask)
    elif style == "party" and not script:
        colors = ("#de125a", "#6927be", "#035e9b", "#ce4900")
        for line_no, line in enumerate(lines.splitlines()):
            start = x + (width - draw.textlength(line, font=font)) / 2
            for i, char in enumerate(line):
                px = start + draw.textlength(line[:i], font=font)
                py = pos[1] + line_no * (draw.textbbox((0, 0), "A", font=font)[3] + 4)
                draw.text((px, py), char, font=font, fill=colors[i % len(colors)])
    else:
        layer.paste(ink, (0, 0, *layer.size), mask)


CENTREPIECES = {("gold", 0), ("gold", 1), ("rose", 2), ("party", 1), ("party", 2)}


def compose(card, size, title, spoken, photo, wrap):
    style, tile = STYLES[card // 4], card % 4
    paper = _paper(style, tile, size)
    layer = Image.new("RGBA", size)
    w, h = size
    wide = w > h
    top, end = int(h * .18), int(h * .80)
    if (style, tile) in CENTREPIECES:
        end = int(h * (.74 if w < h else .60))
    margin = int(w * (.14 if wide else .17))
    left = margin
    if photo is not None:
        if w == h:
            top, end = int(h * .12), int(h * .73)
        diameter = int(min(w, h) * (.40 if wide else .32 if w == h else .50))
        centre = (margin + diameter // 2, (top + end) // 2) if wide else (w // 2, top + diameter // 2)
        px, py = centre[0] - diameter // 2, centre[1] - diameter // 2
        draw = ImageDraw.Draw(layer)
        for border, color in [(7, "#bb8235"), (4, "#fff3d8")]:
            draw.ellipse((px-border, py-border, px+diameter+border, py+diameter+border), fill=color)
        mask = Image.new("L", (diameter, diameter))
        ImageDraw.Draw(mask).ellipse((0, 0, diameter-1, diameter-1), fill=255)
        portrait = ImageOps.fit(photo.convert("RGB"), mask.size, centering=(.5, .3))
        layer.paste(portrait, (px, py), mask)
        if wide:
            left += diameter + 26
        else:
            top += diameter + 18
    width = w - left - margin
    if spoken and spoken.strip(" .!?").casefold() != title.strip(" .!?").casefold():
        caption_h = min(150, max(40, (end - top) // 3))
        _letter(layer, spoken, (left, end-caption_h, width, caption_h), style, wrap, caption=True)
        end -= caption_h + 10
    if title.startswith("Happy birthday, "):
        name = title.removeprefix("Happy birthday, ").removesuffix("!")
        split = int((end - top) * .58)
        _letter(layer, "Happy Birthday", (left, top, width, split), style, wrap, script=style != "party")
        _letter(layer, name, (left, top+split+8, width, end-top-split-8), style, wrap, script=style != "gold")
    else:
        _letter(layer, title, (left, top, width, end-top), style, wrap, script=style != "party" and len(title) < 32)
    return paper, layer
