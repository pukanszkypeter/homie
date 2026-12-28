# ⚙️ Homie backend

FastAPI service that exposes smart-home devices over REST and pushes live
state changes over a WebSocket. Devices are real hardware - see
[Devices](#-devices) below.

## 🔧 Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp locations.example.json locations.json
```

Edit `locations.json` to list the places for the weather card, as
`{"name": ..., "latitude": ..., "longitude": ...}` entries; the first one is the
home city. The file is gitignored because your home location is personal data.
Without it the app still runs and `/api/weather` returns no locations. Coordinates
can be looked up with Open-Meteo's geocoding API
(`https://geocoding-api.open-meteo.com/v1/search?name=<city>`).

### 🗄️ Costs database (Postgres)

`docker compose up -d` (from the repo root) starts a local Postgres container -
schema and data persist in a Docker volume between restarts. The app connects to
it with the URL in `Settings.database_url` (`app/config.py`), which already matches
`docker-compose.yml`'s defaults, so nothing needs setting in `.env` for local dev.
Point `DATABASE_URL` at a different Postgres instead (e.g. the NAS, once that's
where it runs) by setting it there. The backend runs pending Alembic migrations
itself on startup (`app/costs/db.py`); a new schema change is a new file in
`migrations/versions/`.

### 📝 Microsoft To Do (optional)

The todos come from your real Microsoft To Do (personal account) through the
Microsoft Graph API. One-time setup:

1. In [Microsoft Entra](https://entra.microsoft.com) → *App registrations* →
   *New registration*: any name, supported account types **Personal Microsoft
   accounts only**, no redirect URI.
2. On the app: *Authentication* → *Allow public client flows* = **Yes**;
   *API permissions* → Microsoft Graph → Delegated → `Tasks.ReadWrite` and
   `Tasks.ReadWrite.Shared` (the latter is needed for lists shared with others).
   No client secret is needed.
3. `cp .env.example .env` and set `MS_CLIENT_ID` to the app's *Application
   (client) ID*, and `MS_TODO_LISTS` to the names of the lists to show
   (comma-separated). Only those lists are ever fetched; all your other lists
   stay private, and nothing is shown if it's empty. `.env` is gitignored.
4. Sign in once: `.venv/bin/python -m app.todos.login`, then open the shown
   link on any device and enter the code. A running backend picks the sign-in
   up within a minute.

**Cleaning up old completed tasks.** Microsoft To Do never removes completed tasks
by itself. `MS_TODO_CLEANUP_DAYS=30` in `.env` makes the backend delete tasks
completed more than 30 days ago, from **all** your lists (including ones not in
`MS_TODO_LISTS`; only ids and completion times are read, never titles), once a day,
at most 500 per run. It is permanent, and in shared lists it removes the items for
everyone. Preview or run it by hand first:

```bash
.venv/bin/python -m app.todos.cleanup --days 30           # dry run, counts only
.venv/bin/python -m app.todos.cleanup --days 30 --delete  # really delete
```

Deleting a completed instance of a recurring task is safe: its next occurrence is a
separate open task.

**Due dates and your timezone.** To Do stores a due date as local midnight but reports
it in UTC (midnight on the 27th in UTC+2 arrives as the 26th at 22:00), so the backend
converts it into your timezone to find the right day. It uses this machine's timezone
by default; set `TIMEZONE` (an IANA name like `Europe/London`) in `.env` on a server
that runs in UTC, such as a NAS.

Sign-in tokens are stored in `.msal_token_cache.json` (owner-only, gitignored) -
treat it like a password. Without `MS_CLIENT_ID` the app still runs and the
todo widgets show that To Do isn't set up.

## 🚀 Running

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --port 8001
```

Serves on http://localhost:8001, on this machine only. The frontend dev server
forwards `/api` and `/ws` here, so there is no CORS setup.

Tests and linting (both also run on GitHub for every push):

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
```

### 🔒 PIN

With `HOMIE_PIN` set (6-12 digits), everything except `/api/auth` and `/api/health` needs
a session, REST and WebSocket alike. Signing in sets a cookie that lasts 180 days;
changing the PIN signs every device out. After 5 wrong PINs, sign-in locks for 30 seconds,
doubling up to 15 minutes. Without a PIN there is no gate, which is only fine on
localhost - the Docker image refuses to start that way.

## 📡 API

- `GET /api/health` - liveness check.
- `GET /api/auth` - `{"is_signed_in": bool}`; always true when no PIN is set.
- `POST /api/auth` - sign in with `{"pin": "..."}`. `204` sets the session cookie, `401` is a
  wrong PIN, `429` means locked (see `Retry-After`).
- `GET /api/devices` - list all devices.
- `GET /api/devices/{device_id}` - fetch one device.
- `PATCH /api/devices/{device_id}` - partial state update, e.g.
  `{"state": {"is_on": true}}`. Only keys listed in
  `WRITABLE_STATE_KEYS` (see [app/devices/models.py](app/devices/models.py))
  are accepted per device type. The write goes to the device first and the reply is
  the state the hardware confirmed; an unreachable device answers `502`.
- `GET /api/solar` - the latest solar reading: `status` (`ok`, `asleep`, `loading`,
  `not_configured`), `power_w`, `today_kwh`, `total_kwh`, `temperature_c` and
  `updated_at`. `asleep` means the inverter isn't answering, which is normal at night;
  `today_kwh` is `null` until the inverter has answered on the current day.
- `GET /api/todos` - your Microsoft To Do lists with their open tasks (each with an
  optional `due_date` and an `is_recurring` flag), plus a
  `status` (`ok`, `loading`, `sign_in_required`, `not_configured`, `unavailable`).
  Served from a cache refreshed every 60 seconds.
- `POST /api/todos/lists/{list_id}/tasks` - add a task, body `{"title": "..."}`.
- `PATCH /api/todos/lists/{list_id}/tasks/{task_id}` - complete a task, body
  `{"is_completed": true}`. Returns the task. A recurring task comes back **open
  again with its next due date** (Microsoft advances it in place and keeps the
  finished occurrence as a separate completed task); a plain task comes back completed.
- `DELETE /api/todos/lists/{list_id}/tasks/{task_id}` - delete a task. Unknown
  list or task ids return 404; if To Do can't be used right now they return 503.
  Only open tasks are cached, so completed tasks can't be reopened or deleted here.
- `GET /api/weather` - current conditions and a 4-day forecast for every
  configured location, plus when it was last refreshed. Coordinates are not
  included. Served from a cache refreshed every 15 minutes (retried every minute
  while failing, keeping the previous data meanwhile).
- `/api/costs/...` - the monthly cost data. Sections and items are listed **per
  year** (a subscription can exist in 2025 and be gone in 2026) but keep one identity
  across years, so an item's history stays continuous. `GET /years/{year}` returns
  that year's grid with section, month and year totals computed on the fly.
  `POST /years/{year}/sections` and `/items` add to a year (an item may have a `unit`
  such as `kWh`; re-adding an existing item in another year reuses it), and
  `DELETE /years/{year}/sections/{id}` / `/items/{id}` remove them from that year only,
  along with that year's months. `POST /years/{year}/structure` with `{"copy_from": Y}`
  copies another year's sections and items (never the amounts). `POST /years/{year}/sections/{id}/move`
  and `/items/{id}/move` with `{"direction": "up" | "down"}` swap a section or item with
  its neighbor among what that year lists (the order is shared by all years). `DELETE
  /years/{year}` removes everything in a year (permanent; other years are untouched).
  `PATCH /sections/{id}` renames a section or changes its chart `color` (one of nine
  palette keys, see `app/costs/colors.py`; new sections get the least-used color) for
  all years, and `PATCH /items/{id}` likewise renames an item or changes its `unit` -
  nothing converts already-stored quantities, so the frontend warns before doing that.
  `PUT /items/{id}/entries/{YYYY-MM}` saves a month (`amount_huf`, whole forints,
  negative for credits, an optional `quantity` for items with a unit, and an optional
  `note` up to 500 characters; the item must be listed in that year) and `DELETE`
  clears it; a month without an entry means "no data", not 0. `GET /items/{id}/series`
  is the history across years with the price per unit, and `GET /summary` the latest
  month, the change and a 12-month trend.
- `WS /ws` - subscribe to device state changes. The server pushes a message
  on every update (from a `PATCH` or from a poller); the client doesn't
  need to send anything.

## 🗂️ Structure

- `app/main.py` - app setup, the routes behind the PIN, lifespan (seeds the registry with the configured
  devices, registers their drivers, then starts the device pollers and the weather
  refresher on startup).
- `app/auth.py`, `app/api/auth.py` - the PIN check, sessions and lockout, and its routes.
- `app/activity.py` - polling only while someone is using Homie: any REST request behind the
  PIN counts as use for 2 minutes. After that the pollers wait for the next one, except the
  inverter (every 15 minutes, for the day's production) and the Microsoft and SmartThings
  sign-ins (once a day, so they don't expire).
- `app/logs.py` - what gets logged: failed requests only, and a problem once when it starts.
- `app/frontend.py` - serves the built frontend when `HOMIE_FRONTEND_DIR` is set (Docker).
- `app/api/devices.py` - REST routes.
- `app/api/weather.py`, `app/api/todos.py` - the weather and todo routes.
- `app/api/costs.py` - the cost routes.
- `app/costs/` - the costs domain on Postgres: `tables.py` (SQLAlchemy models),
  `models.py` (Pydantic), `service.py` (queries and totals), `db.py` (engine,
  sessions, running migrations at startup). The schema is versioned with Alembic in
  `migrations/`; a new schema change = a new file in `migrations/versions/`. The
  database itself is a Docker volume (`docker-compose.yml`, real spending) - back it
  up with `pg_dump`, e.g. `docker exec homie-db pg_dump -U homie homie > backup.sql`.
  `create_db_engine` also accepts a filesystem path instead of a URL, which creates a
  throwaway SQLite database there - useful in tests, since it needs no server.
- `app/config.py` - settings read from the gitignored `.env`, and where the personal
  files live (`HOMIE_CONFIG_DIR`, by default this folder).
- `app/todos/` - the Microsoft To Do domain: `models.py`, `auth.py` (sign-in
  and token cache via MSAL), `client.py` (Graph API calls), `service.py`
  (cache, refresh loop, id validation), `login.py` (the one-time sign-in command),
  `cleanup.py` (old completed tasks: dry-run command and the daily job).
- `app/solar/` - solar production from a GoodWe inverter, read over the LAN with the
  `goodwe` library: `models.py`, `service.py` (cache plus the 30-second poll). Set the
  inverter's address as `GOODWE_HOST` in `.env`; the route is `app/api/solar.py`.
- `app/weather/` - the weather domain: `models.py` (Pydantic models),
  `locations.py` (loads `locations.json`), `client.py` (Open-Meteo requests and
  parsing, all locations in one call), `service.py` (cache plus the background
  refresh loop).
- `app/api/ws.py` - WebSocket route.
- `app/devices/models.py` - `Device` / `DeviceUpdate` Pydantic models and
  the per-type writable-state-key allowlist.
- `app/devices/registry.py` - in-memory device store. This is the seam
  between the API and whatever actually drives a device: it handles reads,
  validated writes, and fanning out updates to WebSocket subscribers. A device
  with a registered driver has its writes routed through that driver, and the
  registry stores what the hardware confirmed.
- `app/devices/tuya.py` - lights, controlled directly on the LAN (no cloud):
  config loading, the driver and its poller.
- `app/devices/smartthings.py` - Samsung air conditioners and a soundbar through
  the SmartThings cloud API: config loading, the driver (one command/status mapping
  per device type) and its poller. `smartthings_auth.py` holds the OAuth token
  cache and refresh, `smartthings_login.py` is the one-time sign-in command.

## 💡 Devices

Configured in two gitignored files, each with a committed example to copy:
`tuya_devices.json` and `smartthings_devices.json`. With neither present the API
serves an empty device list. The one-time setup (a Tuya device's id and local key;
the SmartThings OAuth app, its client id/secret in `.env` and
`.venv/bin/python -m app.devices.smartthings_login`) is described in
[../CLAUDE.md](../CLAUDE.md). State is not persisted - it is re-read from the
hardware after a restart.

## 🙏 Data sources

Weather data by [Open-Meteo.com](https://open-meteo.com/) (free for non-commercial
use, attribution required - the weather card shows it). Todos through the
[Microsoft Graph](https://learn.microsoft.com/graph/api/resources/todo-overview) To Do API.

## 📋 Not built yet

- Persistence for devices (costs already use Postgres).
- Per-user profiles: there is one shared PIN.
