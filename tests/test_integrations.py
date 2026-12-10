import json
from unittest.mock import Mock

import httpx
import pytest

from app.instagram import Instagram
from app.net import RemoteError
from app.notify import Telegram
from app.storage import Storage


def test_instagram_create_poll_publish_and_auth():
    seen = []
    statuses = iter(["IN_PROGRESS", "FINISHED"])

    def handler(request):
        seen.append(request)
        assert request.headers["authorization"] == "Bearer test"
        assert "access_token" not in str(request.url)
        if request.url.path.endswith("/media"):
            assert b"media_type=REELS" in request.content
            return httpx.Response(200, json={"id": "container"})
        if request.method == "GET":
            return httpx.Response(200, json={"status_code": next(statuses)})
        assert request.url.path.endswith("/media_publish")
        return httpx.Response(200, json={"id": "media"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        instagram = Instagram(client, "account", "test", sleep=lambda _: None)
        container = instagram.create_container("https://cdn.example/a.mp4", "caption")
        assert instagram.wait_ready(container) == "FINISHED"
        assert instagram.publish(container) == "media"
    assert len(seen) == 4


@pytest.mark.parametrize("status", ["ERROR", "EXPIRED", "IN_PROGRESS"])
def test_instagram_poll_failure_never_publishes(status):
    with httpx.Client(transport=httpx.MockTransport(
        lambda _: httpx.Response(200, json={"status_code": status})
    )) as client:
        instagram = Instagram(client, "account", "test", sleep=lambda _: None)
        with pytest.raises((RuntimeError, TimeoutError)):
            instagram.wait_ready("container", attempts=2)


def test_storage_upload_then_real_public_get(tmp_path):
    path = tmp_path/"a.mp4"
    path.write_bytes(b"\x00\x00\x00\x18ftypisom"+b"0"*100)
    s3 = Mock()
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(
        206, headers={"Content-Type": "video/mp4"}, content=path.read_bytes()
    ))) as client:
        storage = Storage(s3, "videos", "https://cdn.example", client)
        assert storage.upload_video(path, "reels/a.mp4") == "https://cdn.example/reels/a.mp4"
    assert s3.upload_file.call_args.kwargs["ExtraArgs"]["ContentType"] == "video/mp4"


def test_storage_rejects_html_disguised_as_video():
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(
        200, headers={"content-type": "video/mp4"}, content=b"<html>access denied</html>"
    ))) as client:
        storage = Storage(Mock(), "videos", "https://cdn.example", client)
        with pytest.raises(ValueError):
            storage.verify_public("https://cdn.example/bad.mp4")
        with pytest.raises(ValueError):
            storage.verify_public("http://cdn.example/bad.mp4")


def test_rich_payload_and_method_not_found_only_fallback():
    requests = []

    def handler(request):
        body = json.loads(request.content)
        requests.append((request.url.path, body))
        if request.url.path.endswith("sendRichMessage"):
            assert body["rich_message"]["is_rtl"]
            assert "parse_mode" not in body
            return httpx.Response(404, json={"ok": False, "error_code": 404,
                                            "description": "Method not found"})
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        Telegram(client, "test").send_rich(7125289523, "<h2>Test</h2><p>Body &amp; text</p>")
    assert requests[-1][1]["text"] == "Test\nBody &amp; text\n"
    assert requests[-1][1]["parse_mode"] == "HTML"
    assert "rich_message" not in requests[-1][1]


def test_rich_does_not_fallback_for_authorization_error():
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(
        403, json={"ok": False, "error_code": 403, "description": "Forbidden"}
    ))) as client:
        with pytest.raises(RemoteError, match="403"):
            Telegram(client, "test").send_rich(7125289523, "<p>Test</p>")
