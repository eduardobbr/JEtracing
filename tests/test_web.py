"""Testes da interface web."""

import glob
import io
import os

import pytest

pytest.importorskip("flask")
from jetracing.web.app import app  # noqa: E402

from .conftest import EXAMPLES  # noqa: E402


@pytest.fixture
def client():
    """Cliente de testes do Flask."""
    return app.test_client()


def upload(client, name, data):
    """Envia um arquivo."""
    return client.post("/api/upload", data={"file": (io.BytesIO(data), name)})


@pytest.mark.parametrize("path", sorted(glob.glob(EXAMPLES + "/*")))
def test_upload_and_generate_every_sample(client, path):
    with open(path, "rb") as handle:
        sent = upload(client, os.path.basename(path), handle.read()).get_json()
    assert sent["success"]
    made = client.post("/api/generate", json={"shapes": sent["shapes"]}).get_json()
    if path.endswith("sample_wing_template.json"):
        assert "se tocam" in made["error"]  # As linhas deste exemplo se cruzam.
        return
    assert made["success"] and "G1 X" in made["gcode"]
    assert len(made["contours"]) == len(sent["shapes"])


def test_index(client):
    page = client.get("/")
    assert page.status_code == 200 and ".dxf" in page.get_data(as_text=True)


def test_old_payload_still_works(client):
    body = {
        "shapes": {"circles": [{"cx": 0, "cy": 0, "radius": 5}]},
        "feed_rate": 150,
        "units": "in",
    }
    assert "G20" in client.post("/api/generate", json=body).get_json()["gcode"]


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        {},
        {"shapes": []},
        {"shapes": [{"type": "circle"}]},
        {"shapes": [1]},
        {"shapes": [], "settings": {"feed_rate": "x"}},
        {"shapes": [], "settings": 5},
    ],
)
def test_invalid_requests_return_message(client, body):
    response = client.post("/api/generate", json=body)
    assert response.status_code == 400 and response.get_json()["error"]


def test_bad_uploads(client):
    assert client.post("/api/upload").status_code == 400
    assert upload(client, "../../x.exe", b"MZ").status_code == 400
    assert "DWG" in upload(client, "x.dwg", b"AC1027").get_json()["error"]


def test_debug_is_never_enabled(monkeypatch):
    from jetracing.web import app as module

    seen = {}
    monkeypatch.setattr(module.app, "run", lambda **kw: seen.update(kw))
    module.run()
    assert seen["debug"] is False and seen["host"] == "127.0.0.1"


def test_brand_assets(client):
    assert client.get("/brand/logo.png").mimetype == "image/png"
    assert client.get("/brand/nada.png").status_code == 404
    assert client.get("/brand/../app.py").status_code == 404
