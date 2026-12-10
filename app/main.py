import argparse
import fcntl
import logging
import signal
import threading
import time
from pathlib import Path

import httpx

from app.ai import Agent
from app.bot import Bot
from app.config import Settings
from app.db import Database
from app.notify import Telegram
from app.pipeline import Pipeline
from app.scheduler import create_scheduler, enqueue_due, research_once


def runtime(settings, client, cloud=False):
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    lock = (settings.data_dir / "service.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    state = None
    if cloud:
        from app.cloud import CloudState
        state = CloudState(settings)
        state.restore()
    db = Database(settings.data_dir / "state.sqlite")
    if state:
        db.on_write = state.save
    db.recover()
    agent = Agent(settings, client, db)
    telegram = Telegram(client, settings.telegram_token)
    return db, agent, telegram, Pipeline(settings, client, db, agent, telegram), lock


def main():
    from dotenv import load_dotenv
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for name in ("httpx", "httpcore", "apscheduler"):
        logging.getLogger(name).setLevel(logging.WARNING)
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["serve", "tick", "mock", "frame", "doctor"])
    parser.add_argument("--cloud", action="store_true")
    parser.add_argument("--post", choices=["tech", "quran"])
    parser.add_argument("--output", type=Path, default=Path("output/mock.mp4"))
    parser.add_argument("--duration", type=float, default=8)
    parser.add_argument("--poll-seconds", type=int, default=0)
    args = parser.parse_args()
    settings = Settings()
    if args.command in ("mock", "frame"):
        from app.tech.generator import TechRenderer, Theme
        renderer = TechRenderer(Theme(settings.theme_path, settings.font_dir), duration=args.duration)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        if args.command == "frame":
            renderer.frame(7.8).save(args.output)
        else:
            renderer.render(args.output)
        return
    if args.command == "doctor":
        required = ["TELEGRAM_BOT_TOKEN", "AI_API_KEY", "ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID",
                    "INSTAGRAM_USER_ID", "INSTAGRAM_ACCESS_TOKEN", "S3_ACCESS_KEY_ID",
                    "S3_SECRET_ACCESS_KEY", "S3_BUCKET", "S3_PUBLIC_BASE_URL", "QURAN_MANIFEST_URL"]
        settings.require(*required)
        print("Configuration names present; external account access is not verified")
        return
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    with httpx.Client(timeout=40, follow_redirects=False) as client:
        db, agent, telegram, pipeline, lock = runtime(settings, client, args.cloud)
        bot = Bot(telegram, db, agent, stop)
        try:
            if args.command == "tick":
                if args.poll_seconds and telegram.enabled:
                    deadline = time.monotonic() + min(120, args.poll_seconds)
                    while time.monotonic() < deadline:
                        updates = telegram.api("getUpdates", offset=db.setting("telegram_offset", 0),
                                                timeout=10, allowed_updates=["message", "callback_query"])
                        for update in updates:
                            bot.handle(update)
                            db.set_setting("telegram_offset", update["update_id"]+1)
                if args.post:
                    import uuid
                    db.enqueue("dispatch-"+uuid.uuid4().hex, args.post)
                enqueue_due(db)
                research_once(db, agent, telegram)
                pipeline.reconcile()
                while pipeline.run_one():
                    pass
                return
            if not telegram.enabled:
                raise ValueError("Missing configuration: TELEGRAM_BOT_TOKEN")
            scheduler = create_scheduler(db, agent, telegram)
            scheduler.start()
            thread = threading.Thread(target=bot.run, daemon=True)
            thread.start()
            telegram.notify("الخدمة تعمل", "البحث والجدولة والإدارة جاهزة.")
            try:
                last_reconcile = 0.0
                while not stop.is_set():
                    try:
                        if time.monotonic()-last_reconcile >= 300:
                            pipeline.reconcile()
                            last_reconcile = time.monotonic()
                        if not pipeline.run_one():
                            stop.wait(2)
                    except Exception as error:
                        logging.error("Worker failed: %s", type(error).__name__)
                        stop.wait(10)
            finally:
                scheduler.shutdown(wait=True)
                stop.set()
                thread.join(timeout=45)
        finally:
            lock.close()


def entrypoint():
    try:
        main()
    except Exception as error:
        logging.error("Service stopped: %s", type(error).__name__)
        raise SystemExit(1) from None


if __name__ == "__main__":
    entrypoint()
