"""Shared fixtures: authenticated TestClient (valid DEMO login)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient
import main


def login_token(c, email="officer@metrisure.in", password=None):
    if password is None:
        password = os.getenv("DEMO_PASSWORD", "metrisure123")
    r = c.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture()
def apiclient():
    c = TestClient(main.app)
    c.headers.update({"Authorization": f"Bearer {login_token(c)}"})
    return c
