from tests.test_accounting import OTHER, READ, client, upload, url


def test_inbox_derives_open_reviews_and_respects_scope(client):
    run = upload(client).json()
    result = client.get("/exceptions", headers=READ).json()
    assert any(row["kind"] == "approval" and row["reference"] == run["id"] for row in result)
    assert any(row["kind"] == "bank" and row["state"] == "Unmatched" for row in result)
    assert client.get("/exceptions", headers=OTHER).json() == []
