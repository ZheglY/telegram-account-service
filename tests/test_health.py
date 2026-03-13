from fastapi.testclient import TestClient


def test_health():
    import app.main as main
    client = TestClient(main.app)
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "telegram_connected" in body
