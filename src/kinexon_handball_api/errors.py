"""Errors raised by the Kinexon API wrapper."""

from __future__ import annotations

import re
from typing import Literal

import httpx

LoginStep = Literal["basic", "main", "api_key"]

_API_KEY_IN_URL = re.compile(r"(apiKey=)[^&\s\"'<>]+")
_MAX_BODY_IN_MESSAGE = 500


def hide_api_key(text: str) -> str:
    """Replace the value of every ``apiKey`` URL parameter in ``text``."""
    return _API_KEY_IN_URL.sub(r"\1***", text)


class APIRequestError(Exception):
    """Exception raised for request errors."""


class AuthenticationError(APIRequestError):
    """A login was rejected; ``step`` says which one.

    ``"basic"``: HTTP Basic Auth, ``"main"``: login of the web app,
    ``"api_key"``: the API key.
    """

    def __init__(self, message: str, step: LoginStep) -> None:
        super().__init__(message)
        self.step = step


class KinexonHTTPError(APIRequestError, RuntimeError, httpx.HTTPStatusError):
    """The server answered with an error status.

    It is also a ``RuntimeError`` and an ``httpx.HTTPStatusError``, because the
    wrapper raised those before. The message never contains the API key, unlike
    the one of ``httpx``, which quotes the full URL.
    """

    def __init__(self, response: httpx.Response) -> None:
        try:
            body = response.read().decode(errors="replace")
        except (httpx.HTTPError, httpx.StreamError):
            body = ""
        self.status_code = response.status_code
        self.path = response.request.url.path
        self.body = hide_api_key(body)
        message = f"{self.path}: HTTP {self.status_code}"
        if self.body:
            message += f": {self.body[:_MAX_BODY_IN_MESSAGE]}"
        httpx.HTTPStatusError.__init__(
            self, message, request=response.request, response=response
        )


class ExportError(APIRequestError, RuntimeError):
    """An export arrived, but is not usable."""


class EmptyExportError(ExportError):
    """The server has no data for the export."""
