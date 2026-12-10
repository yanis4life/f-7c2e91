import threading
from unittest.mock import Mock

from app.bot import Bot
from app.db import Database

OWNER = 7125289523


def update(action, owner=OWNER, chat=OWNER):
    return {"update_id": 1, "callback_query": {"id": "cb", "data": action,
            "from": {"id": owner}, "message": {"chat": {"id": chat, "type": "private"}}}}


def make_bot(tmp_path):
    telegram = Mock(owner_id=OWNER)
    db = Database(tmp_path/"state.sqlite")
    return Bot(telegram, db, Mock(), threading.Event()), db, telegram


def test_unauthorized_users_and_group_chats_cannot_change_state(tmp_path):
    bot, db, telegram = make_bot(tmp_path)
    bot.handle(update("pause", owner=1))
    bot.handle(update("pause", chat=-1234))
    assert db.setting("schedule_enabled") is None
    telegram.api.assert_not_called()
    telegram.send_rich.assert_not_called()


def test_post_requires_type_and_single_use_confirmation(tmp_path):
    bot, db, telegram = make_bot(tmp_path)
    bot.handle(update("post"))
    assert db.recent() == []
    bot.handle(update("type:tech"))
    pending = db.setting("pending_post")
    assert db.recent() == []
    bot.handle(update("confirm:wrong"))
    assert db.recent() == []
    bot.handle(update("confirm:"+pending["nonce"]))
    bot.handle(update("confirm:"+pending["nonce"]))
    assert len(db.recent()) == 1
    assert db.recent()[0]["kind"] == "tech"


def test_cancel_and_expiry(tmp_path):
    bot, db, _ = make_bot(tmp_path)
    bot.handle(update("type:quran"))
    pending = db.setting("pending_post")
    pending["expires"] = 0
    db.set_setting("pending_post", pending)
    bot.handle(update("confirm:"+pending["nonce"]))
    assert not db.recent()
    bot.handle(update("cancel"))
    assert db.setting("pending_post") is None


def test_every_home_button_has_catalog_icon_and_style(tmp_path):
    from app.notify import ICONS
    bot, _, _ = make_bot(tmp_path)
    buttons = [button for row in bot.home()["inline_keyboard"] for button in row]
    assert len(buttons) == 8
    for button in buttons:
        assert button["style"] in {"primary", "success", "danger"}
        assert button["icon_custom_emoji_id"] in ICONS.values()
