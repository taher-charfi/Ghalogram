import os
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="ghalogram-test-"))
os.environ.update({
    "DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    "SIGNING_KEY_PATH": str(_TMP / "key.pem"),
    "SIGNING_KEY_ID": "gh-test",
    "JWT_SECRET": "test-secret-not-for-production-0123456789",
    "REPORT_CONVERGENCE": "false",
    "BOOTSTRAP_DRAWS": "400",
    "MEDIA_DIR": str(_TMP / "media"),
    "ENVIRONMENT": "test",
    "IMAGERY_TILE_URL": "",          # no network in tests: row hints fall back to the outline
    "PHONE_VERIFICATION": "dev",
    "DETECTOR_MODEL": "",            # demo analyser: deterministic figures (tests/test_detector.py runs the real model)
})

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND.parent / "mock"))

from fastapi.testclient import TestClient  # noqa: E402

import generate_session as mock_wand  # noqa: E402
from app.cli import DEMO_PASSWORD, seed_demo  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client(capsys):
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    seed_demo()
    capsys.readouterr()
    with TestClient(app) as c:
        yield c


def login(client, email):
    r = client.post("/auth/token", data={"username": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def operator(client):
    return login(client, "amine@ghalogram.tn")


@pytest.fixture()
def admin(client):
    return login(client, "admin@ghalogram.tn")


def salah_bundle(seed=32):
    _, bundle, truth, _ = mock_wand.simulate(seed)       # Salah's orchard, ORC-NBL-0412
    return bundle, truth


def leila_bundle(seed=201):
    _, bundle, truth, _ = mock_wand.simulate(seed, orchard_id="ORC-NBL-0501", name="Leila's orchard",
                                             rows=18, vigour=0.95, variety="Thomson navel", origin=(36.681, 10.584))
    return bundle, truth
