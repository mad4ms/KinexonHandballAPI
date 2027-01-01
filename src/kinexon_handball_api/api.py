"""Kinexon API client wrapper with authentication."""

import logging
from types import TracebackType
from typing import Any

import httpx

from kinexon_handball_api._generated.kinexon_client import Client
from kinexon_handball_api.errors import (
    APIRequestError,
    AuthenticationError,
    KinexonHTTPError,
    hide_api_key,
)

__all__ = ["APIRequestError", "KinexonAPI"]


class _HideApiKey(logging.Filter):
    """Keep the API key out of the request log of httpx, which quotes full URLs."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if "apiKey=" in message:
            record.msg, record.args = hide_api_key(message), None
        return True


_HIDE_API_KEY = _HideApiKey()


class KinexonAPI:
    """
    API-key authenticated wrapper for Kinexon API.
    Provides low-level setup for generated kinexon_client.* functions.

    There are two ways to log in:

    - Basic Auth and API key. The key is sent as the URL parameter ``apiKey``, as
      the API specification says. Used when no ``username_main`` and
      ``password_main`` are given.
    - Basic Auth and the login of the web app (two-step login).
    """

    def __init__(  # noqa: PLR0913
        self,
        base_url: str,
        username_basic: str,
        password_basic: str,
        username_main: str | None = None,
        password_main: str | None = None,
        endpoint_session: str | None = None,
        endpoint_main: str | None = None,
        api_key: str = "",
        timeout: float = 10.0,
        verify_ssl: bool = True,
        connect_on_init: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.verify_ssl = verify_ssl

        self.username_basic = username_basic
        self.password_basic = password_basic
        self.username_main = username_main
        self.password_main = password_main
        self.endpoint_session = endpoint_session or f"{self.base_url}/"
        self.endpoint_main = endpoint_main or f"{self.base_url}/checklogin"
        self.uses_main_login = bool(username_main or password_main)
        if not self.uses_main_login and not api_key:
            raise ValueError("Provide api_key, or username_main and password_main.")

        self.client: Client | None = None
        if connect_on_init:
            self.connect()

    def connect(self) -> None:
        headers: dict[str, str] = {}
        httpx_args: dict[str, Any] = {}
        if self.uses_main_login:
            headers["api-key"] = self.api_key
        else:
            # The server ignores the header; without the login of the web app it
            # accepts the key only in the URL. httpx adds it to every request.
            httpx_args["params"] = {"apiKey": self.api_key}
            logging.getLogger("httpx").addFilter(_HIDE_API_KEY)
        self.client = Client(
            base_url=self.base_url,
            headers=headers,
            timeout=httpx.Timeout(self.timeout),
            verify_ssl=self.verify_ssl,
            raise_on_unexpected_status=True,
            httpx_args=httpx_args,
        )

        self.authenticate()

    def _get_httpx_client(self) -> httpx.Client:
        if self.client is None:
            raise APIRequestError("Client not initialized. Call connect() first.")
        return self.client.get_httpx_client()

    def authenticate(self) -> bool:
        """Log in, or check the login again. Raises ``AuthenticationError``."""
        client = self._get_httpx_client()
        client.auth = httpx.BasicAuth(
            self.username_basic,
            self.password_basic,
        )
        if self.uses_main_login:
            return self._authenticate_two_step(client)
        return self._authenticate_api_key(client)

    def _authenticate_api_key(self, client: httpx.Client) -> bool:
        """Check Basic Auth and API key with one small request."""
        resp = client.get(f"{self.base_url}/public/v1/statistics/list")
        if resp.status_code == httpx.codes.UNAUTHORIZED:
            raise AuthenticationError("Basic Auth login failed: 401", "basic")
        if resp.is_redirect or resp.status_code == httpx.codes.FORBIDDEN:
            raise AuthenticationError(
                f"API key was rejected: {resp.status_code}", "api_key"
            )
        if not resp.is_success:
            raise KinexonHTTPError(resp)
        return True

    def _authenticate_two_step(self, client: httpx.Client) -> bool:
        """
        1) Persist Basic Auth on the session and GET the session endpoint.
        2) POST JSON (nested 'login') to the main endpoint.
        """
        logger = logging.getLogger(__name__)
        ok_status = 200

        # Step 1: Session-level Basic Auth
        resp = client.get(self.endpoint_session)
        if resp.status_code not in {200, 204} and not resp.is_redirect:
            raise AuthenticationError(
                f"Session login failed: {resp.status_code} {resp.text}", "basic"
            )
        logger.info("Session-level authentication successful.")

        # Step 2: Main login
        payload = {
            "login": {
                "username": self.username_main,
                "password": self.password_main,
            }
        }
        resp = client.post(self.endpoint_main, json=payload)
        if resp.status_code != ok_status:
            raise AuthenticationError(
                f"Main login failed: {resp.status_code} {resp.text}", "main"
            )
        logger.info("Main authentication successful.")

        return True

    def close(self) -> None:
        if self.client is None:
            return
        self.client.get_httpx_client().close()

    def __enter__(self) -> "KinexonAPI":
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def make_custom_request(  # noqa: PLR0913
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        data: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        stream: bool = False,
        timeout: float | None = None,
    ) -> httpx.Response:
        """
        Low-level custom request via the authenticated httpx.Client.
        Raises KinexonHTTPError for an error status, except with stream=True.
        If stream=True, returns an open Response with streaming enabled.
        Caller is responsible for closing the response (resp.close()).
        """
        client = self._get_httpx_client()

        # Prepend base URL if relative
        if not (url.startswith("http://") or url.startswith("https://")):
            url = f"{self.base_url.rstrip('/')}/{url.lstrip('/')}"

        req = client.build_request(
            method=method,
            url=url,
            params=params,
            headers=headers,
            data=data,
            json=json,
            timeout=timeout or self.timeout,
        )

        # stream=True -> no context manager here; caller must close resp
        resp = client.send(req, stream=stream)
        # For non-streaming, raise immediately so caller gets a ready-to-use object
        if not stream and not resp.is_success:
            raise KinexonHTTPError(resp)
        return resp
