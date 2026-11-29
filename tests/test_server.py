import json
import stat

import pytest
from fastapi.testclient import TestClient

import server
from text_to_video import config

OURS = {"x-text-to-video": "1"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "OUTPUT", tmp_path / "output")
    monkeypatch.setattr(server, "ENV", tmp_path / ".env")
    folder = tmp_path / "output" / "demo"
    folder.mkdir(parents=True)
    (folder / "script.json").write_text(json.dumps({
        "title": "Demo", "lang": "en", "scenes": [{"narration": "Hi", "image_query": "sea"}]}))
    (folder / "reel.mp4").write_bytes(b"0123456789")
    (tmp_path / "secret.mp4").write_bytes(b"secret")
    return TestClient(server.app, base_url="http://localhost")


def test_lists_projects(client):
    (p,) = client.get("/api/projects").json()
    assert p["id"] == "demo" and p["videos"]["reel"] and not p["videos"]["wide"]


def test_saves_a_script(client):
    body = {"title": "New", "scenes": [{"narration": "Hello", "image_query": "hill"}]}
    assert client.put("/api/projects/demo/script", json=body, headers=OURS).status_code == 200
    saved = client.get("/api/projects/demo").json()
    assert saved["title"] == "New" and saved["lang"] == "en"


def test_other_websites_cannot_make_changes(client):
    assert client.delete("/api/job").status_code == 403
    assert client.put("/api/settings/key", json={"key": "x" * 30}).status_code == 403


def test_other_host_names_are_refused(client):
    assert client.get("/api/status", headers={"host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("path", [
    "/media/demo/script.json", "/media/demo/..%2f..%2fsecret.mp4", "/media/..%2f/secret.mp4",
    "/media/demo/missing.mp4", "/api/projects/.."])
def test_only_project_media_is_served(client, path):
    r = client.get(path)
    assert b"secret" not in r.content and r.status_code in (404, 405)


def test_media_can_be_read_in_parts(client):
    r = client.get("/media/demo/reel.mp4", headers={"range": "bytes=2-4"})
    assert r.status_code == 206 and r.content == b"234"


def test_bad_keys_change_nothing(client):
    for path in ("/api/settings/key", "/api/settings/providers/openai"):
        assert client.put(path, json={"key": "a\nEVIL=1"}, headers=OURS).status_code == 400
    assert not server.ENV.exists()


def test_settings_file_is_private(client, monkeypatch):
    monkeypatch.setenv("TEXT_TO_VIDEO_TEST", "")
    server.save_env("TEXT_TO_VIDEO_TEST", "value")
    assert stat.S_IMODE(server.ENV.stat().st_mode) == 0o600


def test_saved_key_is_never_sent_to_the_page(client, monkeypatch):
    monkeypatch.setattr(config, "UNSPLASH_KEY", "unsplash-secret-key-9999")
    monkeypatch.setenv("TEXT_TO_VIDEO_OPENAI_KEY", "openai-secret-key-8888")
    monkeypatch.setattr(server, "installed_models", lambda: [])
    monkeypatch.setattr(server, "online_models", lambda p: ([], ""))
    text = client.get("/api/settings").text
    assert "9999" in text and "8888" in text and "secret-key" not in text
