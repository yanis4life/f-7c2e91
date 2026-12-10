import html
import logging
import secrets
import time

from app.notify import btn


def keyboard(*rows):
    return {"inline_keyboard": list(rows)}


class Bot:
    def __init__(self, telegram, db, agent, stop):
        self.telegram, self.db, self.agent, self.stop = telegram, db, agent, stop

    def home(self):
        return keyboard(
            [btn("انشر الآن", "post", "post"), btn("الحالة", "status", "status")],
            [btn("إيقاف الجدولة", "pause", "pause", "danger"),
             btn("تفعيل الجدولة", "resume", "resume", "success")],
            [btn("ابحث عن أخبار", "research", "search"), btn("الإعدادات", "settings", "settings")],
            [btn("معاينة آخر فيديو", "preview", "preview"), btn("إعادة محاولة آمنة", "retry", "retry")],
        )

    def allowed(self, update):
        query = update.get("callback_query")
        message = query.get("message", {}) if query else update.get("message", {})
        sender = query.get("from", {}) if query else message.get("from", {})
        return (sender.get("id") == self.telegram.owner_id
                and message.get("chat", {}).get("id") == self.telegram.owner_id
                and message.get("chat", {}).get("type") == "private")

    def say(self, text, markup=None, media=None):
        return self.telegram.send_rich(self.telegram.owner_id, text, markup or self.home(), media)

    def handle(self, update):
        if not self.allowed(update):
            return
        query = update.get("callback_query")
        if query:
            self.telegram.api("answerCallbackQuery", callback_query_id=query["id"])
            action = query.get("data", "")
        else:
            action = update["message"].get("text", "/start").strip().split()
            action = action[0] if action else "/start"
        if action == "post":
            self.say("<h2>اختر نوع الفيديو</h2>", keyboard(
                [btn("تقني", "type:tech", "tech"), btn("قرآني", "type:quran", "quran")],
                [btn("إلغاء", "cancel", "cancel", "danger")]))
        elif action.startswith("type:"):
            kind = action.split(":", 1)[1]
            if kind not in ("tech", "quran"):
                return
            nonce = secrets.token_hex(8)
            self.db.set_setting("pending_post", {"kind": kind, "nonce": nonce, "expires": time.time()+1800})
            label = "تقني" if kind == "tech" else "قرآني"
            self.say(f"<h2>تأكيد النشر</h2><p>إنشاء ونشر فيديو {label} الآن؟</p>", keyboard(
                [btn("تأكيد النشر", "confirm:"+nonce, "confirm", "success"),
                 btn("إلغاء", "cancel", "cancel", "danger")]))
        elif action.startswith("confirm:"):
            pending = self.db.setting("pending_post")
            if not pending or pending["expires"] < time.time() or pending["nonce"] != action[8:]:
                self.say("<p>انتهى التأكيد أو استُخدم سابقا.</p>")
                return
            created = self.db.enqueue("manual-"+pending["nonce"], pending["kind"])
            self.db.set_setting("pending_post", None)
            self.say("<p>أضيف الفيديو إلى طابور النشر.</p>" if created else "<p>الطلب موجود بالفعل.</p>")
        elif action in ("cancel", "/cancel"):
            self.db.set_setting("pending_post", None)
            self.say("<p>أُلغي الطلب.</p>")
        elif action in ("pause", "resume"):
            self.db.set_setting("schedule_enabled", action == "resume")
            self.say("<p>تم تفعيل الجدولة.</p>" if action == "resume" else "<p>تم إيقاف الجدولة.</p>")
        elif action in ("status", "/status"):
            rows = "".join(f'<tr><td>{html.escape(r["kind"])}</td><td>{html.escape(r["status"])}</td></tr>'
                           for r in self.db.recent())
            active = "مفعّلة" if self.db.setting("schedule_enabled", True) else "متوقفة"
            self.say(f'<h2>الحالة</h2><p>الجدولة {active}</p><table>{rows}</table>')
        elif action == "research":
            self.db.set_setting("research_requested", True)
            self.say("<p>أضيف طلب البحث إلى الطابور.</p>")
        elif action == "settings":
            interval = self.db.setting("interval_hours", 12)
            self.say(f"<h2>الإعدادات</h2><p>كل نوع ينشر مرة كل {interval} ساعة.</p>", keyboard(
                [btn("كل 12 ساعة", "interval:12", "settings"),
                 btn("كل 24 ساعة", "interval:24", "settings")],
                [btn("رجوع", "home", "back")]))
        elif action in ("interval:12", "interval:24"):
            self.db.set_setting("interval_hours", int(action.split(":")[1]))
            self.say("<p>تم تحديث موعد النشر.</p>")
        elif action == "preview":
            url = self.db.setting("last_video_url")
            if not url:
                self.say("<p>لا يوجد فيديو مكتمل بعد.</p>")
            else:
                self.say('<h2>آخر فيديو</h2><video src="tg://video?id=preview"/>', media=[
                    {"id": "preview", "media": {"type": "video", "media": url}}])
        elif action == "retry":
            with self.db.connect() as conn:
                count = conn.execute("UPDATE jobs SET status='queued', attempts=0, retry_after=0 WHERE status='failed' "
                                     "AND container_id IS NULL").rowcount
            self.say(f"<p>أعيدت جدولة {count} طلبات آمنة. الطلبات الغامضة تحتاج مراجعة Meta.</p>")
        else:
            self.say("<h2>لوحة الإدارة</h2><p>إنشاء الفيديوهات ومتابعة النشر.</p>")

    def run(self):
        while not self.stop.is_set():
            try:
                offset = self.db.setting("telegram_offset", 0)
                updates = self.telegram.api("getUpdates", offset=offset, timeout=30,
                                            allowed_updates=["message", "callback_query"])
                for update in updates:
                    try:
                        self.handle(update)
                    except Exception as error:
                        logging.error("Bot update failed: %s", type(error).__name__)
                        if self.allowed(update):
                            self.say("<p>تعذر تنفيذ الطلب. تحقق من حالة الخدمات.</p>")
                    self.db.set_setting("telegram_offset", update["update_id"]+1)
            except Exception as error:
                logging.error("Telegram polling failed: %s", type(error).__name__)
                self.stop.wait(10)
