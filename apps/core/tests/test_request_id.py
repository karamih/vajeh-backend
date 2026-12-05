def test_generates_request_id_when_missing(client):
    response = client.get("/api/v1/nope/")
    rid = response["X-Request-ID"]
    assert len(rid) == 32
    int(rid, 16)  # hex


def test_echoes_valid_incoming_request_id(client):
    response = client.get("/api/v1/nope/", headers={"X-Request-ID": "abc12345-test"})
    assert response["X-Request-ID"] == "abc12345-test"


def test_replaces_invalid_incoming_request_id(client):
    response = client.get("/api/v1/nope/", headers={"X-Request-ID": "bad id!"})
    assert response["X-Request-ID"] != "bad id!"
    assert len(response["X-Request-ID"]) == 32
