def test_rotation(user):
    old = user.cookies.get("day_refresh")
    assert user.get("/api/v1/me").json()["data"]["name"] == "小林"
    assert user.post("/api/v1/auth/refresh").status_code == 200
    assert user.cookies.get("day_refresh") != old
    assert user.post("/api/v1/auth/refresh", headers={"cookie": "day_refresh=" + old}).status_code == 401
    assert user.post("/api/v1/auth/logout").status_code == 200
    assert user.post("/api/v1/auth/refresh").status_code == 401
    assert (
        user.post(
            "/api/v1/auth/login", json={"email": "sky@example.com", "password": "test-pass-123"}
        ).status_code
        == 200
    )


def test_validation(client):
    assert client.get("/api/v1/me").status_code == 401
    assert client.post("/api/v1/auth/login", json={}).status_code == 422
    assert client.post("/api/v1/auth/login", content=b"x" * 140000).status_code == 413
    assert (
        client.post("/api/v1/auth/logout", headers={"origin": "https://other.invalid"}).status_code
        == 403
    )
