from concurrent.futures import ThreadPoolExecutor

import pytest

from app.db import Database


def test_queue_deduplicates_and_claims_atomically(tmp_path):
    db = Database(tmp_path/"state.sqlite")
    assert db.enqueue("one", "tech")
    assert not db.enqueue("one", "tech")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: db.claim(), range(4)))
    assert sum(result is not None for result in results) == 1


def test_recovery_does_not_repeat_ambiguous_publish(tmp_path):
    db = Database(tmp_path/"state.sqlite")
    for key in ("a", "b", "c", "d"):
        db.enqueue(key, "tech")
    db.update("a", status="generating")
    db.update("b", status="uploading")
    db.update("c", status="publishing", container_id="123")
    db.update("d", status="publish_requested", container_id="456")
    db.recover()
    assert db.get("a")["status"] == "queued"
    assert db.get("b")["status"] == "review"
    assert db.get("c")["status"] == "queued"
    assert db.get("d")["status"] == "publish_requested"


def test_checkpoints_only_after_commit(tmp_path):
    db = Database(tmp_path/"state.sqlite")
    snapshots = []
    db.on_write = lambda: snapshots.append(db.get("one")["status"])
    db.enqueue("one", "quran")
    assert snapshots == ["queued"]
    db.get("one")
    assert snapshots == ["queued"]
    with pytest.raises(ValueError):
        db.update("one", password="bad")


def test_bounded_retry_respects_backoff_and_excludes_review(tmp_path):
    db = Database(tmp_path/"state.sqlite")
    db.enqueue("one", "tech")
    assert db.claim()["attempts"] == 0
    db.update("one", status="failed", retry_after=10**12)
    assert db.claim() is None
    db.update("one", retry_after=0)
    assert db.claim()["attempts"] == 1
    db.update("one", status="failed")
    assert db.claim()["attempts"] == 2
    db.update("one", status="failed")
    assert db.claim() is None
    db.update("one", status="review", attempts=0)
    assert db.claim() is None
