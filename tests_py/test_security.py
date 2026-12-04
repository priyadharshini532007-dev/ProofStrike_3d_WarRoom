"""HTTP hardening (app/security.py): headers, bounded and type-checked uploads, form validation, rate limits."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.security import RateLimit, is_image
from tests_py.test_api import FakeDetector, FakeLLM, png


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr("app.corrections.CORR_DIR", tmp_path / "corr")
    c = TestClient(create_app(tmp_path / "store", llm=FakeLLM(), detector_factory=FakeDetector))
    assert c.post("/api/session", json={"name": "tester"}).status_code == 200
    return c


def upload(client, data: bytes, **form):
    return client.post("/api/runs", files={"screenshot": ("s.png", data, "image/png")},
                       data={"th_level": "13", **form})


def test_security_headers_on_api(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store"


def test_session_cookie_flags(tmp_path, monkeypatch):
    monkeypatch.setenv("PROOFSTRIKE_SECURE_COOKIES", "1")
    c = TestClient(create_app(tmp_path / "s2", llm=FakeLLM(), detector_factory=FakeDetector))
    cookie = c.post("/api/session", json={"name": "x"}).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" in cookie


def test_upload_must_really_be_an_image(client):
    assert upload(client, b"GIF89a not an image at all").status_code == 415
    assert is_image(png()) and not is_image(b"<script>")


def test_oversize_upload_is_refused(client):
    big = png() + b"\0" * (15 * 1024 * 1024)
    assert upload(client, big).status_code == 413


@pytest.mark.parametrize("form", [{"taps": "not json"}, {"taps": "[[1,2]]"}, {"account": "[1,2]"}, {"th_level": "99"}])
def test_bad_form_fields_are_422_not_500(client, form):
    assert upload(client, png(), **form).status_code == 422


def test_runs_need_a_session(tmp_path):
    c = TestClient(create_app(tmp_path / "s3", llm=FakeLLM(), detector_factory=FakeDetector))
    assert upload(c, png(), taps=json.dumps([[0, 0], [10, 0]])).status_code == 401


def test_rate_limit_returns_429(tmp_path):
    from fastapi import FastAPI
    app = FastAPI()
    app.add_middleware(RateLimit, writes_per_min=3, runs_per_min=3)

    @app.post("/x")
    def x():
        return {"ok": True}

    c = TestClient(app)
    codes = [c.post("/x").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3:] == [429, 429]
    assert int(c.post("/x").headers["retry-after"]) >= 1
