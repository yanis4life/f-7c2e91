from unittest.mock import Mock

import pytest

from app.config import Settings
from app.db import Database
from app.pipeline import Pipeline


def setup_pipeline(tmp_path, monkeypatch):
    monkeypatch.setenv("INSTAGRAM_USER_ID", "test")
    monkeypatch.setenv("INSTAGRAM_ACCESS_TOKEN", "test")
    db = Database(tmp_path/"state.sqlite")
    db.enqueue("one", "tech")
    instagram = Mock()
    instagram.create_container.return_value = "container"
    instagram.wait_ready.return_value = "FINISHED"
    instagram.publish.return_value = "media"
    storage = Mock()
    storage.upload_video.return_value = "https://example.org/video.mp4"
    monkeypatch.setattr("app.pipeline.Instagram", lambda *args: instagram)
    monkeypatch.setattr("app.pipeline.Storage.from_env", lambda *args: storage)
    telegram = Mock()
    pipeline = Pipeline(Settings(data_dir=tmp_path), Mock(), db, Mock(), telegram)
    pipeline.build = Mock(return_value=(tmp_path/"video.mp4", "caption"))
    return pipeline, db, instagram, telegram


def test_ambiguous_publish_is_never_automatically_retried(tmp_path, monkeypatch):
    pipeline, db, instagram, _ = setup_pipeline(tmp_path, monkeypatch)
    instagram.publish.side_effect = TimeoutError()
    assert pipeline.run_one()
    assert db.get("one")["status"] == "review"
    assert db.get("one")["container_id"] == "container"
    db.recover()
    assert not pipeline.run_one()
    instagram.publish.assert_called_once()
    instagram.status.return_value = "PUBLISHED"
    pipeline.reconcile()
    assert db.get("one")["status"] == "published"
    instagram.publish.assert_called_once()


def test_crash_after_publish_checkpoint_retains_container(tmp_path, monkeypatch):
    pipeline, db, instagram, _ = setup_pipeline(tmp_path, monkeypatch)
    db.update("one", status="publish_requested", container_id="container")
    db.recover()
    assert not pipeline.run_one()
    instagram.publish.assert_not_called()


def test_resume_finished_container_does_not_regenerate_or_upload(tmp_path, monkeypatch):
    pipeline, db, instagram, _ = setup_pipeline(tmp_path, monkeypatch)
    db.update("one", status="publishing", container_id="container", video_url="https://example.org/a.mp4")
    db.recover()
    assert pipeline.run_one()
    pipeline.build.assert_not_called()
    instagram.create_container.assert_not_called()
    assert db.get("one")["media_id"] == "media"


@pytest.mark.parametrize("error", [TimeoutError(), RuntimeError()])
def test_processing_failure_does_not_send_publish(tmp_path, monkeypatch, error):
    pipeline, db, instagram, _ = setup_pipeline(tmp_path, monkeypatch)
    instagram.wait_ready.side_effect = error
    pipeline.run_one()
    assert db.get("one")["status"] == "failed"
    instagram.publish.assert_not_called()
