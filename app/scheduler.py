import datetime as dt
import os
import time


def enqueue_due(db):
    default = os.getenv("SCHEDULE_ENABLED", "true").lower() == "true"
    if not db.setting("schedule_enabled", default):
        return
    interval = int(db.setting("interval_hours", int(os.getenv("POST_INTERVAL_HOURS", "12"))))
    if interval not in (12, 24):
        raise ValueError("Post interval must be 12 or 24 hours")
    slot = int(time.time() // (interval * 3600))
    for kind in ("tech", "quran"):
        db.enqueue(f"scheduled-{kind}-{interval}-{slot}", kind)


def research_due(db):
    if db.setting("research_requested", False):
        return True
    last = db.setting("last_research_attempt", 0)
    return time.time() - last >= int(os.getenv("NEWS_INTERVAL_MINUTES", "30"))*60


def research_once(db, agent, telegram):
    if not research_due(db):
        return
    db.set_setting("last_research_attempt", time.time())
    db.set_setting("research_requested", False)
    try:
        agent.research()
        db.set_setting("research_error", None)
    except Exception as error:
        db.set_setting("research_error", type(error).__name__)
        telegram.notify("تعذر البحث عن الأخبار", type(error).__name__)


def create_scheduler(db, agent, telegram):
    from apscheduler.schedulers.background import BackgroundScheduler

    scheduler = BackgroundScheduler(timezone=os.getenv("TIMEZONE", "Africa/Algiers"))
    scheduler.add_job(enqueue_due, "interval", minutes=1, args=[db], id="posts",
                      max_instances=1, coalesce=True, misfire_grace_time=300,
                      next_run_time=dt.datetime.now(dt.timezone.utc))
    scheduler.add_job(research_once, "interval", minutes=1, args=[db, agent, telegram], id="news",
                      max_instances=1, coalesce=True, misfire_grace_time=300,
                      next_run_time=dt.datetime.now(dt.timezone.utc))
    return scheduler
