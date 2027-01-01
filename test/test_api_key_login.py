"""Login with Basic Auth and API key, without the login of the web app."""

import io
import logging
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from kinexon_handball_api import (
    APIRequestError,
    AuthenticationError,
    EmptyExportError,
    ExportError,
    KinexonHTTPError,
)
from kinexon_handball_api.handball import HandballAPI

KEY = "secret-key-123"
Handler = Callable[[httpx.Request], httpx.Response]
Serve = Callable[[Handler], list[httpx.Request]]


@pytest.fixture
def serve(monkeypatch: pytest.MonkeyPatch) -> Serve:
    """Answer all requests with a handler; the check of the login succeeds."""

    def install(handler: Handler) -> list[httpx.Request]:
        seen: list[httpx.Request] = []

        def handle(_: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
            seen.append(request)
            if request.url.path.endswith("/statistics/list"):
                return httpx.Response(200, json=[])
            return handler(request)

        monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
        return seen

    return install


def _api() -> HandballAPI:
    return HandballAPI("https://example.test", "user", "pass", api_key=KEY)


def _login_answers(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    def handle(_: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, headers={"Location": "/login"})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)


def test_key_is_sent_in_the_url_of_every_request(serve: Serve) -> None:
    seen = serve(lambda request: httpx.Response(200, json=[]))
    api = _api()
    api.get_events("sprint", "1")
    api.get_player_statistics(5, "1", fields=["a", "b"])
    api.get_available_metrics_and_events()
    assert all(r.url.params["apiKey"] == KEY for r in seen)
    assert seen[2].url.params["fields"] == "a,b"
    assert all("api-key" not in r.headers for r in seen)
    assert all(r.headers["Authorization"].startswith("Basic ") for r in seen)
    assert {r.method for r in seen} == {"GET"}


@pytest.mark.parametrize(
    ("status", "step"), [(401, "basic"), (302, "api_key"), (403, "api_key")]
)
def test_rejected_login_names_the_step(
    monkeypatch: pytest.MonkeyPatch, status: int, step: str
) -> None:
    _login_answers(monkeypatch, status)
    with pytest.raises(AuthenticationError) as info:
        _api()
    assert info.value.step == step
    assert isinstance(info.value, APIRequestError)


def test_server_error_is_no_rejected_login(monkeypatch: pytest.MonkeyPatch) -> None:
    _login_answers(monkeypatch, 503)
    with pytest.raises(KinexonHTTPError) as info:
        _api()
    assert info.value.status_code == 503  # noqa: PLR2004


def test_key_or_main_login_is_required() -> None:
    with pytest.raises(ValueError, match="api_key"):
        HandballAPI("https://example.test", "user", "pass")


def test_two_step_login_keeps_the_header_and_has_default_endpoints(
    serve: Serve,
) -> None:
    seen = serve(lambda request: httpx.Response(200, json=[]))
    HandballAPI("https://example.test/", "u", "p", "main", "secret", api_key=KEY)
    assert [(r.method, r.url.path) for r in seen] == [
        ("GET", "/"),
        ("POST", "/checklogin"),
    ]
    assert all(r.headers["api-key"] == KEY for r in seen)
    assert all("apiKey" not in r.url.params for r in seen)


@pytest.mark.parametrize("old_type", [RuntimeError, httpx.HTTPStatusError])
def test_http_error_has_status_and_hides_the_key(
    serve: Serve, old_type: type[Exception]
) -> None:
    serve(lambda r: httpx.Response(400, text=f"invalid: {r.url}"))
    with pytest.raises(old_type) as info:
        _api().get_events("nope", "1")
    error = info.value
    assert isinstance(error, KinexonHTTPError)
    assert error.status_code == 400  # noqa: PLR2004
    assert error.path.startswith("/public/v1/events/nope/")
    assert KEY not in str(error) + repr(error) + error.body
    assert "invalid" in str(error)


def test_custom_request_error_hides_the_key(serve: Serve) -> None:
    serve(lambda request: httpx.Response(302, headers={"Location": "/login"}))
    with pytest.raises(httpx.HTTPStatusError) as info:
        _api().make_custom_request("GET", "/x", params={"a": 1})
    assert KEY not in str(info.value)
    assert info.value.response.status_code == 302  # noqa: PLR2004


def test_request_log_hides_the_key(
    serve: Serve, caplog: pytest.LogCaptureFixture
) -> None:
    serve(lambda request: httpx.Response(200, json=[]))
    with caplog.at_level(logging.INFO, logger="httpx"):
        _api().get_events("sprint", "1")
    assert "apiKey=***" in caplog.text
    assert KEY not in caplog.text


def _zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("csv_output.csv", "ts in ms;x in m\n1;0.5\n")
    return buffer.getvalue()


def test_compressed_export_is_saved_as_zip(serve: Serve, tmp_path: Path) -> None:
    seen = serve(lambda request: httpx.Response(200, content=_zip()))
    target = tmp_path / "game.zip"
    size = _api().download_export_to_file(
        "positions", "7", target, compress_output=True
    )
    assert size == target.stat().st_size
    assert zipfile.ZipFile(target).namelist() == ["csv_output.csv"]
    assert seen[-1].url.params["compressOutput"] == "true"
    assert seen[-1].url.params["apiKey"] == KEY


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"", EmptyExportError),
        (b"<html>", ExportError),
        (_zip()[:-30], ExportError),
        (_zip().replace(b"1;0.5", b"1;0.6"), ExportError),
    ],
)
def test_unusable_zip_leaves_no_file(
    serve: Serve, tmp_path: Path, content: bytes, expected: type[Exception]
) -> None:
    serve(lambda request: httpx.Response(200, content=content))
    with pytest.raises(expected):
        _api().download_export_to_file(
            "positions", "7", tmp_path / "game.zip", compress_output=True
        )
    assert not list(tmp_path.iterdir())
