import httpx
import pytest

from fintessera import drive_collection, intake
from tests.test_accounting import OTHER, PREP, READ, client, url


PATH = "/documents/drive/imports"
TOKEN = "contract-fixture-token"
FILE = "fixturePDF001"
RAW = b"%PDF-1.4\nSynthetic parsed invoice"


@pytest.fixture
def provider(monkeypatch):
    state = {"version": "1", "downloads": 0, "transient": False, "change": False, "scope": drive_collection.FILE_SCOPE,
             "authorized": True, "audience": "fixture-client"}
    monkeypatch.setenv("FINTESSERA_DRIVE_CLIENT_ID", "fixture-client")
    monkeypatch.setattr(intake, "extract_local", lambda raw, media: [
        {"page": 1, "method": "text", "lines": ["Invoice number: SYN-1", "Invoice total: 25.00"]},
    ])

    def handler(request):
        if request.url.host == "oauth2.googleapis.com":
            assert request.method == "POST" and request.url.query == b""
            assert b"access_token=" in request.content
            if not state["authorized"]:
                return httpx.Response(400, json={"error": "invalid_token"})
            return httpx.Response(200, json={"aud": state["audience"], "scope": state["scope"], "expires_in": "1800"})
        assert request.url.host == "www.googleapis.com" and request.method == "GET"
        assert request.headers["Authorization"] == "Bearer " + TOKEN
        file_id = request.url.path.rsplit("/", 1)[-1]
        if file_id == "blocked":
            return httpx.Response(403)
        if request.url.params.get("alt") == "media":
            state["downloads"] += 1
            if state["transient"]:
                state["transient"] = False
                return httpx.Response(503)
            if state["change"]:
                state["version"] = str(int(state["version"]) + 1)
            return httpx.Response(200, content=RAW)
        return httpx.Response(200, json={"id": file_id, "version": state["version"], "size": str(len(RAW)),
                                       "modifiedTime": "2026-07-03T10:00:00.000Z", "mimeType": "application/pdf",
                                       "trashed": False, "capabilities": {"canDownload": True}})

    monkeypatch.setattr(drive_collection, "oauth_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    return state


def test_drive_incremental_import_reuses_document_content_and_preserves_provenance(client, provider):
    request = {"file_id": FILE, "access_token": TOKEN}
    provider["transient"] = True
    saved = client.post(PATH, headers=PREP, json=request)
    assert saved.status_code == 201, saved.text
    first = saved.json()
    assert first["status"] == "imported" and provider["downloads"] == 2
    assert TOKEN not in saved.text
    replay = client.post(PATH, headers=PREP, json=request)
    assert replay.json() == {**first, "status": "unchanged"} and provider["downloads"] == 2
    provider["version"] = "2"
    provider["change"] = True
    assert client.post(PATH, headers=PREP, json=request).status_code == 409
    assert len(client.get(PATH, headers=READ).json()) == 1
    provider["change"] = False
    new_version = client.post(PATH, headers=PREP, json=request).json()
    assert new_version["version"] == "3" and new_version["review_id"] == first["review_id"]
    assert new_version["sha256"] == first["sha256"]
    assert len(client.get(PATH, headers=READ).json()) == 2
    assert client.get(PATH, headers=OTHER).json() == []


def test_drive_requires_scoped_authorization_even_when_the_file_was_seen(client, provider):
    request = {"file_id": FILE, "access_token": TOKEN}
    assert client.post(PATH, headers=READ, json=request).status_code == 403
    assert client.post(PATH, headers=PREP, json={**request, "file_id": "blocked"}).status_code == 403
    assert client.post(PATH, headers=PREP, json={**request, "file_id": "../invalid"}).status_code == 422
    provider["audience"] = "other-client"
    assert client.post(PATH, headers=PREP, json=request).status_code == 403
    provider["audience"] = "fixture-client"
    provider["scope"] += " https://www.googleapis.com/auth/drive.readonly"
    assert client.post(PATH, headers=PREP, json=request).status_code == 403
    provider["scope"] = drive_collection.FILE_SCOPE
    assert client.post(PATH, headers=PREP, json=request).status_code == 201
    provider["authorized"] = False
    expired = client.post(PATH, headers=PREP, json=request)
    assert expired.status_code == 401 and TOKEN not in expired.text

