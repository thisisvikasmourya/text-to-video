import os

import pytest

from text_to_video import llm, providers
from text_to_video.images import photo_path
from text_to_video.render import _chunks


def test_script_is_read_from_plain_lines():
    title, scenes = llm._parse(
        "TITLE: Bees\n**SCENE 1:** Hello there.\nIMAGE: bee on flower\nnoise\n"
        "SCENE: Goodbye.\nIMAGE: sunset")
    assert title == "Bees"
    assert scenes == [{"narration": "Hello there.", "image_query": "bee on flower"},
                      {"narration": "Goodbye.", "image_query": "sunset"}]


def test_scene_without_image_is_left_out():
    assert llm._parse("TITLE: x\nSCENE: one\nSCENE: two\nIMAGE: a cat")[1] == [
        {"narration": "two", "image_query": "a cat"}]


@pytest.mark.parametrize("text", ["one", "one two three four five six", "Hi, all. This is it."])
def test_captions_keep_every_word(text):
    assert " ".join(_chunks(text, 5)) == text


def test_photo_name_changes_with_the_scene(tmp_path):
    scene = {"narration": "a", "image_query": "b"}
    first = photo_path(tmp_path, "reel", 1, scene)
    assert first == photo_path(tmp_path, "reel", 1, dict(scene))
    assert first != photo_path(tmp_path, "reel", 1, {**scene, "narration": "c"})


def test_model_names():
    assert providers.split("qwen3:14b") == ("ollama", "qwen3:14b")
    assert providers.split("custom::qwen3:14b") == ("custom", "qwen3:14b")


@pytest.mark.parametrize("url", [
    "http://example.com/v1", "ftp://example.com", "https://user:pass@example.com",
    "https://example.com/?a=1", "http://localhost.example.com", "nonsense"])
def test_unsafe_addresses_are_refused(url):
    with pytest.raises(providers.ModelError):
        providers.clean_url(url)


def test_addresses_are_tidied():
    assert providers.clean_url(" https://example.com/v1/ ") == "https://example.com/v1"
    assert providers.clean_url("http://localhost:1234/v1/chat/completions") == "http://localhost:1234/v1"


class Answer:
    headers = {}

    def __init__(self, status, data):
        self.status_code, self.ok, self.data, self.text = status, status < 400, data, str(data)

    def json(self):
        return self.data


@pytest.fixture
def post(monkeypatch):
    """Replaces the network. Give it the answers; it returns the requests."""
    monkeypatch.setitem(os.environ, "TEXT_TO_VIDEO_OPENAI_KEY", "secret-key-1234")
    monkeypatch.setitem(os.environ, "TEXT_TO_VIDEO_ANTHROPIC_KEY", "secret-key-1234")
    monkeypatch.setattr(providers.time, "sleep", lambda s: None)

    def use(*answers):
        sent, left = [], list(answers)
        monkeypatch.setattr(providers.requests, "post", lambda url, **kw: (
            sent.append((url, kw)), left.pop(0) if len(left) > 1 else left[0])[1])
        return sent
    return use


CLAUDE = Answer(200, {"content": [{"type": "thinking", "thinking": "x"},
                                  {"type": "text", "text": "hi"}]})
OPENAI = Answer(200, {"choices": [{"message": {"content": "hi"}}]})


def test_claude_request(post):
    sent = post(CLAUDE)
    assert providers.chat("anthropic", "m", "hello", [b"\xff\xd8"]) == "hi"
    url, kw = sent[0]
    assert url == "https://api.anthropic.com/v1/messages"
    assert kw["headers"]["x-api-key"] == "secret-key-1234"
    assert [c["type"] for c in kw["json"]["messages"][0]["content"]] == ["image", "text"]
    assert kw["allow_redirects"] is False


def test_openai_request(post):
    sent = post(OPENAI)
    assert providers.chat("openai", "m", "hello") == "hi"
    assert sent[0][0] == "https://api.openai.com/v1/chat/completions"
    assert sent[0][1]["headers"] == {"Authorization": "Bearer secret-key-1234"}


def test_rate_limit_is_tried_again(post):
    sent = post(Answer(429, {"error": {"message": "slow down"}}), OPENAI)
    assert providers.chat("openai", "m", "hello") == "hi"
    assert len(sent) == 2


@pytest.mark.parametrize("answer", [
    Answer(401, {"error": {"message": "bad key secret-key-1234"}}),
    Answer(429, {"error": {"message": "x", "code": "insufficient_quota"}})])
def test_lasting_problems_stop_at_once_and_hide_the_key(post, answer):
    sent = post(answer)
    with pytest.raises(providers.ModelError) as e:
        providers.chat("openai", "m", "hello")
    assert len(sent) == 1 and "secret-key" not in str(e.value)


def test_missing_key(monkeypatch):
    monkeypatch.delenv("TEXT_TO_VIDEO_GEMINI_KEY", raising=False)
    with pytest.raises(providers.ModelError, match="not connected"):
        providers.chat("gemini", "m", "hello")
