import pytest
from httpx import AsyncClient, ASGITransport
from main import app
from config import settings

API_KEY = settings.INTERNAL_API_KEY or "qalorai-secret-key-123"


@pytest.mark.asyncio
async def test_health_endpoints():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        resp = await ac.get("/health/liveness")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"

        resp_ready = await ac.get("/health/readiness")
        assert resp_ready.status_code == 200
        assert resp_ready.json()["status"] == "ready"


@pytest.mark.asyncio
async def test_security_auth_required():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Missing API Key -> 401
        resp = await ac.post("/ai/chat", json={"message": "1 apple"})
        assert resp.status_code == 401

        resp2 = await ac.post("/chat", json={"message": "1 apple"})
        assert resp2.status_code == 401


@pytest.mark.asyncio
async def test_chat_stream_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        headers = {"X-Internal-API-Key": API_KEY}
        payload = {
            "message": "how many calories in 100g banana?",
            "language": "en"
        }
        resp = await ac.post("/ai/chat/stream", json=payload, headers=headers)
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
