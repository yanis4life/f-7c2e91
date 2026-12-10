from app.db import Database
from app.scheduler import enqueue_due


def test_scheduled_slot_is_idempotent_and_pause_works(tmp_path):
    db = Database(tmp_path/"state.sqlite")
    enqueue_due(db)
    enqueue_due(db)
    assert len(db.recent()) == 2
    db.set_setting("schedule_enabled", False)
    enqueue_due(db)
    assert len(db.recent()) == 2
