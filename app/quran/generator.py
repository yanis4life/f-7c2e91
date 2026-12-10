import hashlib
import json
import math
import os

from PIL import Image, ImageDraw, ImageOps

from app.net import checked, download, https_url
from app.tech.generator import rtl_text


def validate_entry(entry):
    if not isinstance(entry, dict):
        raise ValueError("Invalid Quran entry")
    surah, ayah = entry["surah"], entry["ayah"]
    if not isinstance(surah, int) or not 1 <= surah <= 114 or not isinstance(ayah, int) or not 1 <= ayah <= 286:
        raise ValueError("Invalid ayah reference")
    if entry["id"] != f"{surah:03}{ayah:03}":
        raise ValueError("Quran entry ID must match ayah reference")
    if not entry["words"] or " ".join(w["text"] for w in entry["words"]) != entry["text"]:
        raise ValueError("Word text does not match Uthmani text")
    previous = 0.0
    for word in entry["words"]:
        if not isinstance(word["text"], str) or not word["text"].strip():
            raise ValueError("Invalid Quran word")
        start, end = float(word["start"]), float(word["end"])
        if not math.isfinite(start) or not math.isfinite(end) or not previous <= start < end:
            raise ValueError("Invalid word timestamps")
        previous = end
    for key in ("audio_sha256", "background_sha256"):
        digest = entry[key]
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Asset SHA256 is required")
    https_url(entry["background_url"])
    return entry


class QuranGenerator:
    def __init__(self, settings, client, theme, db):
        self.settings, self.client, self.theme, self.db = settings, client, theme, db

    def select(self):
        url, = self.settings.require("QURAN_MANIFEST_URL")
        https_url(url)
        entries = checked(self.client.get(url)).json()["entries"]
        with self.db.connect() as conn:
            used = {row[0] for row in conn.execute("SELECT content_key FROM jobs WHERE content_key IS NOT NULL")}
        for entry in entries:
            validate_entry(entry)
            if "quran:" + entry["id"] not in used:
                return entry
        raise ValueError("No unused verified Quran entries")

    def generate(self, entry, directory, output):
        import numpy as np
        from moviepy import AudioFileClip, VideoClip

        validate_entry(entry)
        canonical = checked(self.client.get(
            f'https://api.quran.com/api/v4/verses/by_key/{entry["surah"]}:{entry["ayah"]}',
            params={"fields": "text_uthmani"},
        )).json()["verse"]["text_uthmani"]
        if canonical != entry["text"]:
            raise ValueError("Uthmani text differs from canonical Quran source")
        reciter = os.getenv("QURAN_RECITER", "Alafasy_128kbps")
        if not reciter.replace("_", "").isalnum():
            raise ValueError("Invalid EveryAyah reciter directory")
        audio = download(self.client, f'https://everyayah.com/data/{reciter}/{entry["id"]}.mp3',
                         directory / "recitation.mp3")
        background = download(self.client, entry["background_url"], directory / "background.jpg")
        for path, field in ((audio, "audio_sha256"), (background, "background_sha256")):
            with path.open("rb") as asset:
                digest = hashlib.file_digest(asset, "sha256").hexdigest()
            if digest != entry[field]:
                raise ValueError("Quran asset hash mismatch; timings cannot be trusted")
        base = ImageOps.fit(Image.open(background).convert("RGB"), (1080, 1920))
        with AudioFileClip(str(audio)) as voice:
            duration = voice.duration
            if not 20 <= duration <= 60 or entry["words"][-1]["end"] > duration + 0.05:
                raise ValueError("Quran duration or alignment exceeds bounds")
            with VideoClip(lambda t: np.asarray(self.frame(base, entry, t, duration)),
                           duration=duration) as clip:
                clip.with_audio(voice).write_videofile(
                    str(output), fps=24, codec="libx264", audio_codec="aac", threads=2,
                    ffmpeg_params=["-pix_fmt", "yuv420p", "-movflags", "+faststart"], logger=None)
        return output

    def frame(self, base, entry, t, duration):
        c = self.theme.colors
        scale = 1 + 0.07 * t / duration
        image = ImageOps.fit(base.resize((int(1080*scale), int(1920*scale))), (1080, 1920))
        shade = Image.new("RGB", image.size, c["bg_main"])
        image = Image.blend(image, shade, 0.48)
        d = ImageDraw.Draw(image)
        font = self.theme.font("arabic", 68)
        small = self.theme.font("arabic", 40)
        lines, line, width = [], [], 0
        for word in entry["words"]:
            word_width = d.textlength(word["text"], font=font, direction="rtl") + 22
            if width + word_width > 890 and line:
                lines.append(line)
                line, width = [], 0
            line.append((word, word_width))
            width += word_width
        if line:
            lines.append(line)
        if len(lines) > 10:
            raise ValueError("Ayah exceeds screen bounds")
        y = 900 - len(lines)*60
        for line in lines:
            x = 540 + sum(w for _, w in line)/2
            for word, width in line:
                active = word["start"] <= t < word["end"]
                if active:
                    d.rounded_rectangle((x-width, y-4, x, y+100), 8, fill=c["accent_green"])
                rtl_text(d, (x-11, y), word["text"], font,
                         c["text_on_accent"] if active else c["text_primary"], anchor="ra")
                x -= width
            y += 120
        rtl_text(d, (540, 1670), f'سورة {entry["surah"]} ـ الآية {entry["ayah"]}', small, c["text_primary"])
        return image


def manifest_example():
    return json.dumps({"entries": []})
