# API Reference

## `HandballAPI`

`HandballAPI` is the main entry point. It inherits from `KinexonAPI` (which handles authentication and the underlying `httpx` client).

### Construction

```python
from kinexon_handball_api.handball import HandballAPI

api = HandballAPI(
    base_url="https://hbl-cloud.kinexon.com",
    api_key="<API_KEY_KINEXON>",
    username_basic="<USERNAME_KINEXON_SESSION>",
    password_basic="<PASSWORD_KINEXON_SESSION>",
    # optional, only for the two-step login with the web app:
    # username_main="<USERNAME_KINEXON_MAIN>",
    # password_main="<PASSWORD_KINEXON_MAIN>",
    timeout=10.0,           # optional, default 10.0
    verify_ssl=True,        # optional, default True
    connect_on_init=True,   # optional, default True (authenticates immediately)
)
```

See [authentication.md](authentication.md) for the two ways to log in.

Errors, all importable from `kinexon_handball_api`:

| Error | Meaning |
|---|---|
| `AuthenticationError` | A login was rejected; `step` is `"basic"`, `"main"` or `"api_key"` |
| `KinexonHTTPError` | Error status of the server, with `status_code`, `path` and `body` |
| `ExportError` | A compressed export is not a usable zip file |
| `EmptyExportError` | A compressed export is empty: the server has no data |

All are subclasses of `APIRequestError`. Calls through the generated client, such as `get_team_players`, raise `UnexpectedStatus` instead of `KinexonHTTPError`.

Use as a context manager to ensure the HTTP client is closed:

```python
with HandballAPI(...) as api:
    players = api.get_team_players(team_id=12345)
```

---

### `get_team_ids(season=None)`

Returns team IDs from `config/teams.yaml`.

```python
teams = api.get_team_ids()          # uses current_season from config
teams = api.get_team_ids("2024-25") # specific season
# [{"id": 12345, "name": "Team Name"}, ...]
```

Also available as a standalone function:

```python
from kinexon_handball_api.fetchers import fetch_team_ids, get_available_seasons, get_current_season

teams = fetch_team_ids("2025-26")
seasons = get_available_seasons()   # ["2024-25", "2025-26"]
current = get_current_season()      # "2025-26"
```

---

### `get_sessions_for_team(team_id, start, end)`

Returns sessions and phases for a team within a date range.

```python
from datetime import datetime

sessions = api.get_sessions_for_team(
    team_id=12345,
    start=datetime(2025, 9, 1),
    end=datetime(2025, 12, 31),
)

# Accepts ISO strings too:
sessions = api.get_sessions_for_team(12345, "2025-09-01", "2025-12-31")
```

---

### `get_team_players(team_id)`

Returns the current roster for a team.

```python
players = api.get_team_players(team_id=12345)
```

---

### `get_events_for_session(event_type, players, session_id)`

Returns event data for a session.

```python
events = api.get_events_for_session(
    event_type="detected_shot_handball",  # default
    players="in-entity",                  # default
    session_id="<session_uuid>",
)
```

Common `event_type` values: `detected_shot_handball`, `acceleration`, `jump`, `change_of_direction`.

---

### `get_available_metrics_and_events()`

Returns all metric and event types the API supports.

```python
metrics = api.get_available_metrics_and_events()
```

---

### `get_positions_csv(session_id, update_rate, group_by_ts, players)`

Returns position data as a CSV string (buffered in memory).

```python
csv_str = api.get_positions_csv(
    session_id="<session_uuid>",
    update_rate=20,       # Hz, default 20
    group_by_ts=True,     # default True
    players=None,         # filter by player IDs (comma-separated string), default all
)
```

---

### `download_positions_csv_via_custom(session_id, ...)`

Downloads position data via streaming. Suitable for large sessions. Returns `bytes`.

```python
data = api.download_positions_csv_via_custom(
    session_id="<session_uuid>",
    update_rate=20,
    compress_output=False,
    use_local_frame_imu=False,
    center_origin=False,
    group_by_timestamp=False,
    players=None,
    max_bytes=None,       # stop after N bytes (useful for sampling)
    chunk_size=1048576,   # 1 MB chunks, default
    show_progress=True,   # tqdm progress bar, default True
    timeout=None,         # override instance timeout
)
```

---

### `download_inertial_csv_via_custom(session_id, ...)`

Downloads the inertial (IMU) export of a session via streaming. Returns `bytes`.
Same parameters as the positions download, without `center_origin` and
`group_by_timestamp`. Columns: `ts in ms`, `formatted local time`,
`game time in s`, sensor and player ids, `x/y/z in m`, `heart rate in bpm`,
`rr interval in ms`, `accelerometer x/y/z`, `gyroscope x/y/z` and the
orientation quaternion (`quaternion 1/i/j/k`). With `use_local_frame_imu=True`
the accelerometer is given in the sensor's own frame.

```python
sample = api.download_inertial_csv_via_custom("3478", max_bytes=200_000)
```

---

### `download_export_to_file(kind, session_id, path, ...)`

Streams a `"positions"` or `"inertial"` export straight to `path` and returns
the number of bytes written. The file is written as `<path>.part` and renamed
when complete, so a full game (~160 MB of positions) is never held in memory
and an interrupted download leaves no partial file.

```python
api.download_export_to_file("inertial", "3478", "data/3478_inertial.csv", timeout=1800)

# zip file with the CSV inside, checked before it gets its final name
api.download_export_to_file("positions", "3478", "data/3478.zip", compress_output=True, timeout=1800)
```

Kinexon builds an export on request: the first bytes arrive after ~20 s and a
full game takes several minutes. Run one export at a time.

---

### `get_events(event_type, time_entity_id, *, time_entity_type="session", players="in-entity")`

Events of one type for a session or a phase (e.g. one half), as plain dicts.
Some types are available beyond `get_available_metrics_and_events()`, for
example `change_of_orientation`.

### `get_event_counts(time_entity_id, *, time_entity_type="session", players="in-entity")`

Number of events per event type. Lists types the events endpoint may still
reject (e.g. `ball_action_handball`, `detected_1on1`).

### `get_sensor_assignment(session_id)`

Which sensor every player wore in a session, with the player record (number,
position, team, league id).

### `get_player_statistics(player_id, time_entity_id, *, time_entity_type="session", fields=None)`

All metrics (or the given `fields`) of one player for a session or a phase.
A session's phases (halves) are listed in `get_sessions_for_team(...)[i]["phases"]`.

### `get_session_categories(session_id)`

Category thresholds of a session (speed, acceleration, jump, ...).

---

### `make_custom_request(method, url, ...)` (inherited from `KinexonAPI`)

Low-level access to the authenticated `httpx.Client`. Use this for any endpoint not covered by the helpers above.

```python
resp = api.make_custom_request(
    "GET",
    "/public/v1/some/endpoint",
    params={"key": "value"},
    headers={"Accept": "application/json"},
    stream=False,
)
# resp is an httpx.Response — already raise_for_status()'d for non-streaming calls
data = resp.json()
```

If `stream=True`, the caller is responsible for closing the response:

```python
resp = api.make_custom_request("GET", "/...", stream=True)
try:
    for chunk in resp.iter_bytes():
        ...
finally:
    resp.close()
```

---

## `StatisticsCenterAPI`

Separate client for the Kinexon Statistics Center service.

### Construction

```python
from kinexon_handball_api import StatisticsCenterAPI

sc = StatisticsCenterAPI(
    username="<username>",
    password="<password>",
    interfaces_api_url="https://hbl.kinexon.com/statistics-center/interfaces-api",
    outputs_push_url="https://hbl.kinexon.com/statistics-center/outputs-push",
    timeout=10.0,
    verify_ssl=True,
)
```

### `login(force_refresh=False)`

Authenticates and returns the JWT. Cached on the instance after first call.

```python
jwt = sc.login()
```

### `get_games(season="")`

Returns all matches for the given season from `/games`. Returns `list[dict[str, Any]]`.

```python
games = sc.get_games(season="2025_2026")
for g in games:
    print(g.get("match_id"), g.get("date"), g.get("home_team"))
```

### `get_stats(match_id)`

Returns player statistics for a match from `/stats/{match_id}`. Returns `list[dict[str, Any]]`.

```python
stats = sc.get_stats("123456")
```

### `get_events(match_id, event_type="")`

Returns events for a match from `/events/{match_id}`. Returns `list[dict[str, Any]]`.

```python
events = sc.get_events("123456", event_type="shot")
```

### `get_games_via_websocket(season, timeout_s=10.0)`

Discovers matches for a season via the WebSocket matches stream. Returns `list[dict[str, Any]]`.

```python
games = sc.get_games_via_websocket("2025_2026")
```

### `list_endpoints(jwt=None)`

Returns all configured push endpoints.

```python
endpoints = sc.list_endpoints()
```

### `connect_websocket(...)`

Creates and connects a `python-socketio` client.

```python
def on_message(data):
    print("Received:", data)

def on_error(err):
    print("Error:", err)

sio = sc.connect_websocket(
    on_message=on_message,
    on_error=on_error,
    on_connect=lambda: print("Connected"),
    transports=["polling", "websocket"],  # default
)
```

### `subscribe(websocket_client, subscription_type, identifier, ...)`

Sends a subscription message over an active WebSocket connection.

```python
sc.subscribe(sio, subscription_type="matches", identifier="2025_26")
sc.subscribe(sio, subscription_type="stats", identifier="<match_id>")
sc.subscribe(sio, subscription_type="events", identifier="<match_id>", filter={"event": "shot"})
sc.subscribe(sio, subscription_type="live_events", identifier="<match_id>")
```

Supported `subscription_type` values: `matches`, `stats`, `events`, `live_events`.

---

## Using the Raw Generated Client

For endpoints not wrapped by `HandballAPI`, the generated client is directly accessible:

```python
from kinexon_client.api.statistics import get_public_v1_statistics_by_type_by_player_id_by_time_entity_range_type

resp = get_public_v1_statistics_by_type_by_player_id_by_time_entity_range_type.sync_detailed(
    client=api.client,
    statistic_type="speed_max",
    player_id="<player_id>",
    time_entity_range_type="session",
    # ... other params
)

if resp.status_code == 200:
    data = resp.parsed
```

All generated modules are under `src/kinexon_handball_api/_generated/kinexon_client/api/`. See that directory for the full list of available endpoints.
