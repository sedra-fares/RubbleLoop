"""Tests for the shared frontend API client."""

import io
import json

from urllib.error import HTTPError, URLError

import pytest

from frontend import api_client
from frontend.api_client import APIClient, APIError


class FakeResponse:
    """Provide a JSON response without a running server."""

    def __init__(self, payload):
        self.payload = io.BytesIO(
            json.dumps(payload).encode("utf-8")
        )

    def __enter__(self):
        return self.payload

    def __exit__(self, *args):
        self.payload.close()


def test_default_api_url(monkeypatch):
    monkeypatch.delenv(
        "RUBBLELOOP_API_URL",
        raising=False,
    )

    client = APIClient()

    assert client.base_url == "http://127.0.0.1:8000"


def test_environment_api_url(monkeypatch):
    monkeypatch.setenv(
        "RUBBLELOOP_API_URL",
        "http://localhost:9000/",
    )

    client = APIClient()

    assert client.base_url == "http://localhost:9000"


def test_health(monkeypatch):
    def fake_urlopen(request, timeout):
        assert request.full_url == (
            "http://127.0.0.1:8000/health"
        )

        assert request.get_method() == "GET"

        return FakeResponse({"status": "ok"})

    monkeypatch.setattr(
        api_client,
        "urlopen",
        fake_urlopen,
    )

    client = APIClient("http://127.0.0.1:8000")

    assert client.health() == {"status": "ok"}


def test_api_info(monkeypatch):
    expected = {
        "name": "RubbleLoop API",
        "version": "0.1.0",
    }

    monkeypatch.setattr(
        api_client,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(expected),
    )

    assert APIClient().info() == expected


def test_layer_availability(monkeypatch):
    expected = {
        "gaza_boundary": True,
        "osm_roads_gaza": False,
    }

    monkeypatch.setattr(
        api_client,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(expected),
    )

    assert APIClient().layers() == expected


def test_query_parameters(monkeypatch):
    def fake_urlopen(request, timeout):
        assert request.full_url == (
            "http://127.0.0.1:8000/"
            "areas/localities?governorate_code=2455"
        )

        return FakeResponse([])

    monkeypatch.setattr(
        api_client,
        "urlopen",
        fake_urlopen,
    )

    client = APIClient("http://127.0.0.1:8000")

    result = client.get(
        "/areas/localities",
        {
            "governorate_code": "2455",
            "unused": None,
        },
    )

    assert result == []


@pytest.mark.parametrize("status", [404, 422, 503])
def test_http_error(monkeypatch, status):
    def fake_urlopen(request, timeout):
        body = io.BytesIO(
            b'{"detail": "Test API error."}'
        )

        raise HTTPError(
            request.full_url,
            status,
            "Request failed",
            {},
            body,
        )

    monkeypatch.setattr(
        api_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(APIError) as error:
        APIClient().health()

    assert error.value.status_code == status
    assert str(error.value) == "Test API error."


def test_connection_error(monkeypatch):
    def fake_urlopen(request, timeout):
        raise URLError("Connection refused")

    monkeypatch.setattr(
        api_client,
        "urlopen",
        fake_urlopen,
    )

    with pytest.raises(APIError, match="Unable to connect"):
        APIClient().health()


def test_invalid_json(monkeypatch):
    monkeypatch.setattr(
        api_client,
        "urlopen",
        lambda *args, **kwargs: io.BytesIO(
            b"not valid JSON"
        ),
    )

    with pytest.raises(APIError, match="invalid JSON"):
        APIClient().health()