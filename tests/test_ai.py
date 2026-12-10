import json

import httpx
import pytest

from app.ai import Agent
from app.config import Settings
from app.db import Database


def completed(result, search=False, cited=True):
    output = [{"type": "message", "content": [{"type": "output_text", "text": json.dumps(result),
               "annotations": [{"type": "url_citation", "url": "https://example.org/news"}] if cited else []}]}]
    if search:
        output.insert(0, {"type": "web_search_call"})
    return {"status": "completed", "output": output}


def test_responses_headers_stream_format_and_requested_model(tmp_path):
    settings = Settings(ai_key="test")
    db = Database(tmp_path/"state.sqlite")

    def handler(request):
        assert str(request.url) == "https://api.xingchiapi.com/v1/responses"
        assert request.headers["x-api-key"] == "test"
        payload = json.loads(request.content)
        assert payload["model"] == "gpt-6.1-sol"
        assert payload["stream"] is True
        assert payload["store"] is False
        assert payload["input"][0]["content"][0]["type"] == "input_text"
        body = json.dumps({"type": "response.completed", "response": completed({"ok": True})})
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              text=f"event: response.completed\ndata: {body}\n\ndata: [DONE]\n\n")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert Agent(settings, client, db).respond("test") == {"ok": True}


@pytest.mark.parametrize("search,cited", [(False, True), (True, False)])
def test_news_requires_actual_search_and_cited_source(tmp_path, search, cited):
    settings = Settings(ai_key="test")
    db = Database(tmp_path/"state.sqlite")
    result = {"item": {"source_url": "https://example.org/news"}}
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(
        200, json=completed(result, search, cited)
    ))) as client:
        with pytest.raises((RuntimeError, ValueError)):
            Agent(settings, client, db).respond("news", search=True)
