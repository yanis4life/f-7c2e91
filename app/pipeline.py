import json
import os
import shutil
import sqlite3
import time

from app.instagram import Instagram
from app.quran.generator import QuranGenerator
from app.storage import Storage
from app.tech.generator import TechRenderer, Theme
from app.tech.voice import heygen, synthesize


class Pipeline:
    def __init__(self, settings, client, db, agent, telegram):
        self.settings, self.client, self.db = settings, client, db
        self.agent, self.telegram = agent, telegram

    def build(self, job, directory):
        from moviepy import AudioFileClip, CompositeVideoClip, VideoFileClip

        theme = Theme(self.settings.theme_path, self.settings.font_dir)
        payload = json.loads(job["payload"])
        if not payload:
            if job["kind"] == "tech":
                payload = self.agent.story()
                key = payload["content_key"]
            else:
                payload = QuranGenerator(self.settings, self.client, theme, self.db).select()
                key = "quran:" + payload["id"]
            self.db.update(job["id"], content_key=key, payload=json.dumps(payload, ensure_ascii=False))
            if job["kind"] == "tech":
                self.agent.consumed(payload)
        output = directory / "video.mp4"
        if job["kind"] == "quran":
            QuranGenerator(self.settings, self.client, theme, self.db).generate(payload, directory, output)
            caption = f'القرآن الكريم | سورة {payload["surah"]}، الآية {payload["ayah"]}'
        else:
            audio, captions = synthesize(self.client, self.settings, payload["narration"], directory/"voice.mp3")
            with AudioFileClip(str(audio)) as voice:
                duration = voice.duration
            if not 20 <= duration <= 60:
                raise ValueError("Narration duration must be 20 to 60 seconds")
            TechRenderer(theme, payload, captions, duration).render(output, audio)
            if os.getenv("TECH_AVATAR", "pixel") == "heygen":
                avatar = heygen(self.client, self.settings, audio, directory/"avatar.mp4", time.sleep)
                combined = directory/"combined.mp4"
                with VideoFileClip(str(output)) as base, VideoFileClip(str(avatar)) as person:
                    inset = person.without_audio().resized(width=250).with_position((750, 1120))
                    with CompositeVideoClip([base, inset], size=base.size) as clip:
                        clip.with_duration(duration).write_videofile(
                            str(combined), fps=24, codec="libx264", audio_codec="aac", threads=2,
                            ffmpeg_params=["-pix_fmt", "yuv420p", "-movflags", "+faststart"], logger=None)
                output = combined
            caption = payload["title"]
            if payload.get("source_url"):
                caption += "\nالمصدر: " + payload["source_url"]
        return output, caption

    def run_one(self):
        job = self.db.claim()
        if not job:
            return False
        directory = self.settings.data_dir / "work" / job["id"]
        directory.mkdir(parents=True, exist_ok=True)
        try:
            user, token = self.settings.require("INSTAGRAM_USER_ID", "INSTAGRAM_ACCESS_TOKEN")
            instagram = Instagram(self.client, user, token, os.getenv("INSTAGRAM_GRAPH_VERSION", "v23.0"))
            container = job["container_id"]
            if not container:
                storage = Storage.from_env(self.settings, self.client)
                output, caption = self.build(job, directory)
                self.db.update(job["id"], status="uploading")
                url = storage.upload_video(output, f'reels/{job["id"]}.mp4')
                self.db.update(job["id"], video_url=url)
                container = instagram.create_container(url, caption)
                self.db.update(job["id"], container_id=container)
            self.db.update(job["id"], status="publishing")
            status = instagram.wait_ready(container)
            if status == "PUBLISHED":
                self.db.update(job["id"], status="published", error=None)
            else:
                self.db.update(job["id"], status="publish_requested")
                media_id = instagram.publish(container)
                self.db.update(job["id"], status="published", media_id=media_id, error=None)
            latest = self.db.get(job["id"])
            self.db.set_setting("last_video_url", latest["video_url"])
            self.telegram.notify("تم النشر", f'{job["kind"]}: {job["id"]}')
        except sqlite3.IntegrityError:
            self.db.update(job["id"], status="skipped", error="Content already reserved")
        except Exception as error:
            latest = self.db.get(job["id"])
            ambiguous = latest["status"] == "publish_requested"
            self.db.update(job["id"], status="review" if ambiguous else "failed",
                           error=type(error).__name__, retry_after=time.time()+60*(2**job["attempts"]))
            self.telegram.notify("تعذر النشر", f'{job["id"]}: {type(error).__name__}')
        finally:
            shutil.rmtree(directory, ignore_errors=True)
        return True

    def reconcile(self):
        with self.db.connect() as conn:
            jobs = [dict(row) for row in conn.execute(
                "SELECT * FROM jobs WHERE status IN ('review','publish_requested') AND container_id IS NOT NULL")]
        if not jobs:
            return
        user, token = self.settings.require("INSTAGRAM_USER_ID", "INSTAGRAM_ACCESS_TOKEN")
        instagram = Instagram(self.client, user, token, os.getenv("INSTAGRAM_GRAPH_VERSION", "v23.0"))
        for job in jobs:
            if instagram.status(job["container_id"]) == "PUBLISHED":
                self.db.update(job["id"], status="published", error=None)
                self.telegram.notify("تأكد نجاح النشر", job["id"])
