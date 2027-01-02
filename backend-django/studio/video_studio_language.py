"""Template output language follows the requested script, independent of UI locale."""
import re
import shutil
import subprocess
import tempfile
from PIL import Image
from pathlib import Path

SCRIPTS = {"ta": ("Tamil", "஀", "௿"), "te": ("Telugu", "ఀ", "౿"), "hi": ("Devanagari", "ऀ", "ॿ")}
# Published TTS catalogue, https://elevenlabs.io/docs/help-center/other/what-languages-do-you-support
NAMES = {
    "ace": "Acehnese",
    "af": "Afrikaans",
    "am": "Amharic",
    "gcf": "Antillean Creole",
    "ar": "Arabic",
    "hy": "Armenian",
    "as": "Assamese",
    "ast": "Asturian",
    "az": "Azerbaijani",
    "ban": "Balinese",
    "bci": "Baoulé",
    "ba": "Bashkir",
    "eu": "Basque",
    "be": "Belarusian",
    "bn": "Bengali",
    "bew": "Betawi",
    "bhb": "Bhili",
    "bik": "Bikol",
    "bs": "Bosnian",
    "bg": "Bulgarian",
    "my": "Burmese",
    "yue": "Cantonese",
    "ca": "Catalan",
    "ceb": "Cebuano",
    "ny": "Chichewa",
    "hr": "Croatian",
    "cs": "Czech",
    "da": "Danish",
    "doi": "Dogri",
    "nl": "Dutch",
    "en": "English",
    "et": "Estonian",
    "ee": "Ewe",
    "fan": "Fang",
    "fil": "Filipino",
    "fi": "Finnish",
    "fr": "French",
    "ff": "Fula (Pulaar)",
    "gl": "Galician",
    "ka": "Georgian",
    "de": "German",
    "el": "Greek",
    "gu": "Gujarati",
    "ha": "Hausa",
    "he": "Hebrew",
    "hi": "Hindi",
    "hu": "Hungarian",
    "is": "Icelandic",
    "ilo": "Ilocano",
    "id": "Indonesian",
    "ga": "Irish",
    "it": "Italian",
    "jam": "Jamaican Creole",
    "ja": "Japanese",
    "jv": "Javanese",
    "kab": "Kabyle",
    "kam": "Kamba",
    "kn": "Kannada",
    "ks": "Kashmiri",
    "kk": "Kazakh",
    "km": "Khmer",
    "rw": "Kinyarwanda",
    "kok": "Konkani",
    "ko": "Korean",
    "ky": "Kyrgyz",
    "lo": "Lao",
    "lv": "Latvian",
    "ln": "Lingala",
    "lt": "Lithuanian",
    "lg": "Luganda",
    "luy": "Luhya",
    "lb": "Luxembourgish",
    "mk": "Macedonian",
    "mak": "Makasar",
    "mg": "Malagasy",
    "ms": "Malay",
    "ml": "Malayalam",
    "mt": "Maltese",
    "zh": "Mandarin Chinese",
    "mi": "Māori",
    "mr": "Marathi",
    "mn": "Mongolian",
    "mfe": "Morisyen",
    "ne": "Nepali",
    "no": "Norwegian",
    "oc": "Occitan",
    "or": "Odia",
    "ryu": "Okinawan",
    "pap": "Papiamento",
    "ps": "Pashto",
    "fa": "Persian",
    "pl": "Polish",
    "pt": "Portuguese",
    "pa": "Punjabi",
    "ro": "Romanian",
    "ru": "Russian",
    "sas": "Sasak",
    "sr": "Serbian",
    "sn": "Shona",
    "sd": "Sindhi",
    "si": "Sinhala",
    "sk": "Slovak",
    "sl": "Slovenian",
    "so": "Somali",
    "ckb": "Sorani Kurdish",
    "es": "Spanish",
    "suk": "Sukuma",
    "su": "Sundanese",
    "sw": "Swahili",
    "sv": "Swedish",
    "tg": "Tajik",
    "ta": "Tamil",
    "tt": "Tatar",
    "te": "Telugu",
    "th": "Thai",
    "bo": "Tibetan",
    "ti": "Tigrinya",
    "tn": "Tswana",
    "tr": "Turkish",
    "uk": "Ukrainian",
    "ur": "Urdu",
    "ug": "Uyghur",
    "uz": "Uzbek",
    "vi": "Vietnamese",
    "cy": "Welsh",
    "wo": "Wolof",
    "yo": "Yoruba",
    "zza": "Zaza",
    "zu": "Zulu"
}
V3 = frozenset("af ar hy as ast az be bn bs bg my yue ca ceb ny hr cs da nl en et fil fi fr gl ka de el gu ha he hi hu is id ga it ja jv kn kk ky ko lv ln lt lb mk ms ml mt zh mi mr mn ne no oc or ps fa pl pt pa ro ru sr sd sk sl so es sw sv tg ta te th tr uk ur uz vi cy yo".split())


def checked_language(value):
    from .errors import Problem
    if not isinstance(value, str) or (value and value not in NAMES):
        raise Problem("Choose a supported voiceover language.")
    return value


def requested_language(text):
    for code, label in [*NAMES.items(), ("zh", "Chinese"), ("mi", "Maori"), ("ff", "Fula"), ("ff", "Pulaar")]:
        if re.search(r"(?:^|\b(?:in |speak |language *[:=] *))" + re.escape(label) + r"(?!\w)", text, re.I):
            return code
    return ""


GREETINGS = {"en": "Happy birthday, {}!", "hi": "जन्मदिन मुबारक हो, {}!",
             "ta": "இனிய பிறந்தநாள் வாழ்த்துகள், {}!", "te": "పుట్టినరోజు శుభాకాంక్షలు, {}!"}


BIRTHDAY_LINES = {
    "ta": ("[name], இனிய பிறந்தநாள் வாழ்த்துகள்!", "இன்று உன் நாள்.", "உன் புன்னகை என்றும் மலரட்டும்.",
           "உன் கனவுகள் நனவாகட்டும்.", "அன்பும் மகிழ்ச்சியும் பெருகட்டும்.", "இனிய ஆண்டாக அமையட்டும்!"),
    "te": ("[name], పుట్టినరోజు శుభాకాంక్షలు!", "ఈ రోజు నీదే.", "నీ నవ్వు ఎప్పుడూ వికసించాలి.",
           "నీ కలలు నిజం కావాలి.", "ప్రతి రోజూ ఆనందంగా గడవాలి.", "ఈ ఏడాది నీకు శుభం కలగాలి!"),
    "hi": ("[name], जन्मदिन मुबारक हो!", "आज का दिन तुम्हारा है।", "तुम्हारी मुस्कान हमेशा बनी रहे।",
           "तुम्हारे सपने पूरे हों।", "हर पल खुशियों से भरा हो।", "आने वाला साल शानदार हो!"),
}


def language(text, *, brief=False):
    if brief and (explicit := requested_language(text)):
        return explicit
    # Script hints for legacy clients. Shared alphabets need the planner or an explicit choice.
    blocks = {
        "ar": (0x600, 0x6ff), "he": (0x590, 0x5ff), "ru": (0x400, 0x52f),
        "el": (0x370, 0x3ff), "ko": (0xac00, 0xd7af), "zh": (0x3400, 0x9fff),
        "th": (0xe00, 0xe7f), "bn": (0x980, 0x9ff), "gu": (0xa80, 0xaff),
        "pa": (0xa00, 0xa7f), "ml": (0xd00, 0xd7f), "kn": (0xc80, 0xcff),
        "si": (0xd80, 0xdff), "or": (0xb00, 0xb7f), "my": (0x1000, 0x109f),
        "ka": (0x10a0, 0x10ff), "hy": (0x530, 0x58f), "km": (0x1780, 0x17ff),
        "lo": (0xe80, 0xeff), "bo": (0xf00, 0xfff), "am": (0x1200, 0x137f),
    }
    if any(0x3040 <= ord(c) <= 0x30ff for c in text):
        return "ja"
    counts = {code: sum(start <= ord(c) <= end for c in text) for code, (start, end) in blocks.items()}
    counts.update({code: sum(start <= c <= end for c in text) for code, (_, start, end) in SCRIPTS.items()})
    counts["en"] = sum(c.isascii() and c.isalpha() for c in text)
    return max(counts, key=counts.get) if any(counts.values()) else "en"


def script_font(text):
    for script, start, end in SCRIPTS.values():
        if any(start <= c <= end for c in text):
            if Path("C:/Windows/Fonts/Nirmala.ttc").is_file():
                return Path("C:/Windows/Fonts/Nirmala.ttc")
            return Path("/usr/share/fonts/truetype/noto") / f"NotoSans{script}-Regular.ttf"
    return None


def speech_request(text, default_model, code=""):
    code = checked_language(code) or language(text)
    if code == "en":
        return {"text": text, "model_id": default_model}
    return {"text": text, "model_id": "eleven_v3" if code in V3 else "eleven_v4", "language_code": code}


PANGO = shutil.which("pango-view")


def needs_shaping(text):
    return PANGO and any(ord(c) > 255 and c.isalpha() for c in text)


def draw_shaped(layer, text, box, ink, *, caption=False):
    """Pango handles font fallback, grapheme breaks and bidirectional text."""
    x, y, width, height = box
    scale = max(1, min(layer.size) / (720 if layer.width == layer.height else 540))
    size = min(round((32 if caption else 84) * scale), max(10, height))
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "line.txt"
        output = Path(folder) / "line.png"
        source.write_text(" ".join(text.split()), encoding="utf8")
        for _ in range(3):
            face = "Noto Sans" if caption else "Noto Sans Bold"
            subprocess.run([PANGO, "--no-display", "--pixels", "--margin=2", "--align=center",
                            "--background=transparent", f"--foreground={ink}", f"--font={face} {size}",
                            f"--width={width - 4}", "--wrap=word-char", f"--output={output}", str(source)],
                           check=True, timeout=8, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with Image.open(output) as result:
                bitmap = result.convert("RGBA")
            if bitmap.height <= height or size <= 10:
                break
            size = max(10, int(size * (height / bitmap.height) ** .6))
        bitmap.thumbnail((width, height), Image.Resampling.LANCZOS)
        layer.alpha_composite(bitmap, (x + (width - bitmap.width)//2, y + (height - bitmap.height)//2))
