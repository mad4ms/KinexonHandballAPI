# Authentication

`KinexonAPI` supports two ways to log in to the main API. `connect()` runs `authenticate()` automatically.

| Given | Login | API key is sent as |
|---|---|---|
| no `username_main` and `password_main` | Basic Auth and API key | URL parameter `apiKey` |
| `username_main` and `password_main` | Basic Auth and web app (two-step) | header `api-key` |

## Main API: Basic Auth and API Key

```python
api = HandballAPI(
    base_url="https://hbl-cloud.kinexon.com",
    username_basic="<USERNAME_KINEXON_SESSION>",
    password_basic="<PASSWORD_KINEXON_SESSION>",
    api_key="<API_KEY_KINEXON>",
)
```

The API specification describes the key as the URL parameter `apiKey`. Without the login of the web app, the server redirects requests that carry the key only as a header to `/login`.

`authenticate()` checks both with one request to `/public/v1/statistics/list`.

A key in the URL can end up in logs. The wrapper therefore removes it from its error messages and from the request log of `httpx`. `response.request.url` still contains it.

### Rejected Logins

Both ways raise `AuthenticationError`, a subclass of `APIRequestError`. Its `step` says what was rejected: `"basic"`, `"main"` or `"api_key"`.

## Main API: Two-Step Login

`KinexonAPI.authenticate()` also supports the login of the web app.

### Step 1 — Session-level Basic Auth

An HTTP GET is made to `ENDPOINT_KINEXON_SESSION` with HTTP Basic Auth credentials (`USERNAME_KINEXON_SESSION` / `PASSWORD_KINEXON_SESSION`). This establishes a session cookie on the underlying `httpx.Client`.

```
GET https://hbl-cloud.kinexon.com/
Authorization: Basic <base64(username:password)>
```

Accepted status codes: `200`, `204`, or a redirect. Anything else raises `AuthenticationError`.

### Step 2 — JSON Main Login

A POST is made to `ENDPOINT_KINEXON_MAIN` with a JSON body containing the main credentials (`USERNAME_KINEXON_MAIN` / `PASSWORD_KINEXON_MAIN`).

```
POST https://hbl-cloud.kinexon.com/checklogin
Content-Type: application/json

{
  "login": {
    "username": "<main_username>",
    "password": "<main_password>"
  }
}
```

A `200` response completes authentication. The session cookie from Step 1 is retained by the shared `httpx.Client`.

### API Key Injection

With the two-step login, all requests include the `api-key` header, which is injected by the `kinexon_client.Client` constructor:

```python
Client(
    base_url=self.base_url,
    headers={"api-key": self.api_key},
    ...
)
```

The `API_KEY_KINEXON` value is passed directly. The generated client adds this header to every request automatically.

### Required Environment Variables

The variables with `MAIN` are only needed for the two-step login.

| Variable | Description |
|---|---|
| `API_KEY_KINEXON` | Static API key for the `api-key` header |
| `USERNAME_KINEXON_SESSION` | Username for Step 1 Basic Auth |
| `PASSWORD_KINEXON_SESSION` | Password for Step 1 Basic Auth |
| `ENDPOINT_KINEXON_SESSION` | URL for Step 1 GET request |
| `USERNAME_KINEXON_MAIN` | Username for Step 2 JSON POST |
| `PASSWORD_KINEXON_MAIN` | Password for Step 2 JSON POST |
| `ENDPOINT_KINEXON_MAIN` | URL for Step 2 POST request |
| `ENDPOINT_KINEXON_API` | Base URL for all API calls (no trailing `/public/v1`) |

Load these from a `.env` file using `python-dotenv`:

```python
from dotenv import load_dotenv
load_dotenv()
```

### Re-authentication

`KinexonAPI` does not automatically re-authenticate on session expiry. If a session expires mid-use, call `api.authenticate()` explicitly to re-run both steps, or create a new `HandballAPI` instance.

---

## Statistics Center API: JWT Login

`StatisticsCenterAPI` uses a separate JWT-based flow against a different service.

### Login

```python
sc = StatisticsCenterAPI(username="<user>", password="<pass>", ...)
jwt = sc.login()
```

This POSTs to `{interfaces_api_url}/auth/login`:

```
POST https://hbl.kinexon.com/statistics-center/interfaces-api/auth/login
Content-Type: application/json

{"name": "<username>", "password": "<password>"}
```

The response JSON is expected to contain a `jwt` key. The token is cached on the instance (`sc._jwt`). Subsequent calls to `login()` return the cached token unless `force_refresh=True` is passed.

### Authenticated Requests

All REST calls to the Statistics Center include the JWT as a Bearer token:

```
Authorization: Bearer <jwt>
Content-Type: application/json
```

### WebSocket Authentication

The WebSocket connection (via `python-socketio`) passes the JWT in the connection headers:

```python
sio_client.connect(
    ws_url,
    headers={"Authorization": f"Bearer {token}"},
    transports=["polling", "websocket"],
)
```
