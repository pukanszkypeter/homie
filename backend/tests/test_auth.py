from __future__ import annotations

import pytest
from fastapi import APIRouter, Depends, FastAPI, WebSocket
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from app import auth as auth_module
from app.api.auth import router as auth_router
from app.auth import PinAuth, PinLocked, require_session
from app.config import Settings
from app.frontend import FrontendFiles

PIN = "135790"
OPEN_PATHS = {"/api/auth", "/api/health"}


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = 1_000_000.0

        def time(self):
            return self.now

        monotonic = time

    clock = Clock()
    monkeypatch.setattr(auth_module, "time", clock)
    return clock


def make_client(auth: PinAuth) -> TestClient:
    app = FastAPI()
    app.state.auth = auth
    protected = APIRouter(dependencies=[Depends(require_session)])

    @protected.get("/api/private")
    async def private():
        return "private"

    @protected.websocket("/ws")
    async def ws(websocket: WebSocket):
        await websocket.accept()
        await websocket.send_text("private")

    app.include_router(auth_router)
    app.include_router(protected)
    return TestClient(app)


def test_everything_is_closed_until_signed_in(tmp_path):
    client = make_client(PinAuth(PIN, tmp_path / "secret"))
    assert client.get("/api/auth").json() == {"is_signed_in": False}
    assert client.get("/api/private").status_code == 401
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws"):
        pass

    assert client.post("/api/auth", json={"pin": "000000"}).status_code == 401
    assert client.get("/api/private").status_code == 401

    reply = client.post("/api/auth", json={"pin": PIN})
    assert reply.status_code == 204
    assert "HttpOnly" in reply.headers["set-cookie"]
    assert "samesite=strict" in reply.headers["set-cookie"].lower()
    assert client.get("/api/auth").json() == {"is_signed_in": True}
    assert client.get("/api/private").json() == "private"
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_text() == "private"


def test_no_pin_means_no_gate(tmp_path):
    client = make_client(PinAuth("", tmp_path / "secret"))
    assert client.get("/api/auth").json() == {"is_signed_in": True}
    assert client.get("/api/private").status_code == 200
    assert not (tmp_path / "secret").exists()


def test_lockout_blocks_even_the_right_pin_and_grows(tmp_path, clock):
    auth = PinAuth(PIN, tmp_path / "secret")
    for _ in range(5):
        assert auth.sign_in("000000") is None
    with pytest.raises(PinLocked):
        auth.sign_in(PIN)
    clock.now += 31
    assert auth.sign_in("000000") is None
    clock.now += 31
    with pytest.raises(PinLocked):  # the second lock is 60 s
        auth.sign_in(PIN)
    clock.now += 30
    assert auth.sign_in(PIN)


def test_lockout_is_reported_as_429(tmp_path):
    client = make_client(PinAuth(PIN, tmp_path / "secret"))
    for _ in range(5):
        client.post("/api/auth", json={"pin": "000000"})
    reply = client.post("/api/auth", json={"pin": PIN})
    assert reply.status_code == 429
    assert int(reply.headers["retry-after"]) > 0


def test_session_lifetime(tmp_path, clock):
    token = PinAuth(PIN, tmp_path / "secret").sign_in(PIN)
    assert PinAuth(PIN, tmp_path / "secret").is_valid(token)  # survives a restart
    assert not PinAuth("246802", tmp_path / "secret").is_valid(token)  # but not a new PIN
    clock.now += auth_module.SESSION_SECONDS + 1
    assert not PinAuth(PIN, tmp_path / "secret").is_valid(token)


@pytest.mark.parametrize("token", [None, "", ".", "x", "99999999999.", "99999999999.é", "é.é"])
def test_forged_sessions_are_rejected(tmp_path, token):
    assert not PinAuth(PIN, tmp_path / "secret").is_valid(token)


def test_secret_is_owner_only(tmp_path):
    PinAuth(PIN, tmp_path / "secret")
    assert (tmp_path / "secret").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("pin", ["12345", "abcdef", "1234567890123"])
def test_weak_pins_are_refused_without_echoing_them(pin):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, homie_pin=pin)
    assert pin not in str(error.value)


def test_real_app_has_no_open_routes_beyond_the_expected(tmp_path):
    from app.main import app

    app.state.auth = PinAuth(PIN, tmp_path / "secret")
    client = TestClient(app)  # not entered, so no lifespan: no database, no devices
    paths = app.openapi()["paths"]
    assert len(paths) > 10
    for path, operations in paths.items():
        if path in OPEN_PATHS:
            continue
        for method in operations:
            url = path.replace("{", "").replace("}", "")
            assert client.request(method, url).status_code == 401, f"{method} {path}"
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws"):
        pass


def test_frontend_fallback(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("the app")
    (tmp_path / "assets" / "a-hash.js").write_text("js")
    app = FastAPI()
    app.mount("/", FrontendFiles(directory=tmp_path, html=True))
    client = TestClient(app)
    assert client.get("/").text == client.get("/stats").text == "the app"
    assert client.get("/stats").headers["cache-control"] == "no-cache"
    assert "immutable" in client.get("/assets/a-hash.js").headers["cache-control"]
    assert client.get("/assets/old.js").status_code == 404
    assert client.get("/api/nope").status_code == 404
    assert client.get("/../secret").text == "the app"
