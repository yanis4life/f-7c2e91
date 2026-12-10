import math
import re
from pathlib import Path

import yaml
from PIL import Image, ImageColor, ImageDraw, ImageFont, features


class Theme:
    def __init__(self, path: Path, font_dir: Path, strict=True):
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        names = ("bg_main", "bg_card", "border_card", "text_primary", "text_muted", "accent_green",
                 "text_on_accent", "syntax_keyword", "syntax_string", "syntax_var")
        self.colors = {name: ImageColor.getrgb(raw["colors"][name]) for name in names}
        self.fonts = raw["fonts"]
        self.font_dir = font_dir
        self.strict = strict

    def font(self, kind, size):
        family = {"arabic": "NotoSansArabic", "quran": "AmiriQuran", **self.fonts}[kind]
        name = family.replace(" ", "") + ".ttf"
        path = self.font_dir / name
        if not path.exists():
            if self.strict:
                raise FileNotFoundError(f"Missing font: {name}; run scripts/fetch_assets.py")
            path = Path("/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf")
        return ImageFont.truetype(str(path), size)


def wrapped(text, draw, font, width):
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) > width and current:
            lines.append(current)
            current = word
        else:
            current = trial
    return lines + ([current] if current else [])


def rtl_text(draw, xy, text, font, fill, anchor="ma"):
    if not features.check("raqm"):
        raise RuntimeError("Pillow requires RAQM for correct Arabic shaping")
    draw.text(xy, text, font=font, fill=fill, anchor=anchor, direction="rtl", language="ar")


class TechRenderer:
    width = 1080
    height = 1920

    def __init__(self, theme: Theme, story=None, captions=None, duration=24):
        self.theme = theme
        self.story = story or {
            "title": "ما هي واجهة API؟", "code": 'const name = "Ada";\nconsole.log(name);',
            "output": "Ada", "narration": "واجهة برمجة التطبيقات تربط البرامج ببعضها بطريقة منظمة.",
        }
        self.captions = captions or [{"start": 0, "end": duration,
                                      "text": "واجهة تربط البرامج ببعضها"}]
        self.duration = duration

    def pixel_character(self, draw, t):
        c = self.theme.colors
        unit, x, y = 15, 772, 1130 + int(math.sin(t * 2.2) * 5)
        grid = ["  XXXXXX  ", " XXXXXXXX ", " XXFFFFXX ", " XFQFFQFX ", " XFFFFFFX ",
                "  FFMMFF  ", "   FFFF   ", "  XGGGGX  ", " XGGGGGGX ", "XXGGGGGGXX",
                "FFGGGGGGFF", "  XXXXXX  ", "  XXX XX  ", "  XXX XX  "]
        mapping = {"X": c["border_card"], "F": c["text_primary"], "Q": c["bg_main"],
                   "G": c["bg_card"], "M": c["accent_green"]}
        for row, line in enumerate(grid):
            for col, value in enumerate(line):
                if value not in mapping:
                    continue
                color = mapping[value]
                if value == "M" and int(t * 7) % 3 == 0:
                    color = c["bg_main"]
                draw.rectangle((x+col*unit, y+row*unit, x+(col+1)*unit-1, y+(row+1)*unit-1), fill=color)

    def frame(self, t):
        c, theme = self.theme.colors, self.theme
        image = Image.new("RGB", (self.width, self.height), c["bg_main"])
        d = ImageDraw.Draw(image)
        heading, arabic = theme.font("heading", 24), theme.font("arabic", 64)
        mono = theme.font("code", 34)
        d.text((80, 112), "YANIS / NOTES", font=heading, fill=c["text_muted"])
        d.line((80, 170, 1000, 170), fill=c["border_card"], width=2)
        for index, line in enumerate(wrapped(self.story["title"], d, arabic, 880)[:2]):
            rtl_text(d, (540, 222 + index*92), line, arabic, c["text_primary"])
        d.rounded_rectangle((72, 445, 1008, 940), 28, fill=c["bg_card"],
                            outline=c["border_card"], width=3)
        d.text((112, 480), "example.js", font=theme.font("code", 23), fill=c["text_muted"])
        d.text((867, 480), "JS", font=theme.font("code", 23), fill=c["accent_green"])
        d.line((112, 535, 968, 535), fill=c["border_card"], width=2)
        code = self.story["code"]
        typing_end = min(7.0, self.duration * 0.38)
        visible = code[:int(len(code) * min(1, max(0, (t-0.6)/typing_end)))]
        for row, line in enumerate(visible.split("\n")[:6]):
            y = 570 + row * 45
            d.text((112, y), str(row+1), font=mono, fill=c["text_muted"])
            x = 176
            tokens = re.findall(r'"[^"\n]*"?|\b(?:const|let|var|log|function|return)\b|[A-Za-z_$][\w$]*|\s+|.', line)
            for token in tokens:
                key = "syntax_string" if token.startswith('"') else (
                    "syntax_keyword" if token in {"const", "let", "var", "log", "function", "return"}
                    else "syntax_var")
                d.text((x, y), token, font=mono, fill=c[key])
                x += d.textlength(token, font=mono)
        d.rounded_rectangle((704, 850, 968, 908), 12, fill=c["accent_green"])
        d.text((725, 862), "Run code", font=theme.font("heading", 26), fill=c["text_on_accent"])
        d.line((923, 889, 945, 867), fill=c["text_on_accent"], width=2)
        d.line((933, 867, 945, 867, 945, 879), fill=c["text_on_accent"], width=2)
        alpha = min(1, max(0, (t-typing_end-0.6)/0.8))
        if alpha:
            overlay = image.copy()
            out = ImageDraw.Draw(overlay)
            out.rounded_rectangle((72, 976, 1008, 1100), 20, fill=c["bg_card"],
                                  outline=c["border_card"], width=2)
            out.text((112, 994), "OUTPUT", font=theme.font("code", 20), fill=c["text_muted"])
            out.text((112, 1030), self.story["output"][:42], font=mono, fill=c["text_primary"])
            image = Image.blend(image, overlay, alpha)
            d = ImageDraw.Draw(image)
        self.pixel_character(d, t)
        d.text((88, 1228), "01 / EXPLAINED", font=heading, fill=c["text_muted"])
        d.rectangle((88, 1280, 224, 1284), fill=c["accent_green"])
        current = next((cap["text"] for cap in self.captions if cap["start"] <= t < cap["end"]), "")
        if current:
            font = theme.font("arabic", 51)
            lines = wrapped(current, d, font, 820)
            if len(lines) > 3:
                raise ValueError("Caption requires more than three lines")
            d.rounded_rectangle((72, 1480, 1008, 1768), 22, fill=c["bg_card"])
            for i, line in enumerate(lines):
                rtl_text(d, (540, 1504+i*77), line, font, c["text_primary"])
        d.text((80, 1805), "AR / TECHNOLOGY", font=heading, fill=c["text_muted"])
        d.line((80, 1789, 1000, 1789), fill=c["border_card"], width=2)
        return image

    def render(self, path: Path, audio_path=None, fps=24):
        import numpy as np
        from moviepy import AudioFileClip, VideoClip

        path.parent.mkdir(parents=True, exist_ok=True)
        with VideoClip(lambda t: np.asarray(self.frame(t)), duration=self.duration) as clip:
            audio = AudioFileClip(str(audio_path)) if audio_path else None
            try:
                final = clip.with_audio(audio) if audio else clip
                final.write_videofile(str(path), fps=fps, codec="libx264", audio_codec="aac",
                                      preset="medium", threads=2,
                                      ffmpeg_params=["-pix_fmt", "yuv420p", "-movflags", "+faststart"],
                                      logger=None)
            finally:
                if audio:
                    audio.close()
        return path
