# 🏠 Homie

Personal home dashboard: smart-home devices today; planned are a greeting/weather
view, budget and monthly-cost stats, todo integration (add/delete), and a voice
assistant called **Lilly** backed by an AI model that can act inside the app.
Everything device-related stays LAN/localhost-only. Architecture and API details
live in [README.md](README.md), [backend/README.md](backend/README.md) and
[frontend/README.md](frontend/README.md) - don't duplicate them here.

## 🚀 Run

Postgres first (`docker-compose.yml`, once), then two terminals (frontend on
**8000**, backend on **8001**; Vite proxies `/api` and `/ws` to the backend, so the
frontend only uses relative URLs):

```bash
docker compose up -d   # Postgres (data/schema persist in a Docker volume)
cd backend && source .venv/bin/activate && uvicorn app.main:app --reload --port 8001
cd frontend && npm run dev
```

Deployment (NAS): one Docker image (`Dockerfile`, backend serving the built frontend) plus
Postgres and a backup container, see [deploy/README.md](deploy/README.md). A push to `main`
runs the checks and publishes the image to GHCR (`.github/workflows/image.yml`), which is
**public**: `.dockerignore` is an allowlist, keep it that way.

## 🧰 Toolchain

- Backend: Python **3.12** (Homebrew, not the macOS system 3.9) in `backend/.venv`,
  FastAPI + uvicorn. Deps pinned in `backend/requirements.txt`.
- Frontend: Node **24** (Homebrew `node@24`), React + TypeScript + Vite.
- Python: Ruff for lint + format (config in `backend/pyproject.toml`), Pylance
  `standard` type checking. Ruff and pytest are in `backend/requirements-dev.txt`.
- Frontend: oxlint for linting (`npm run lint`), Prettier for formatting
  (`npm run format` / `format:check`). No ESLint on purpose.
- Editor settings live in `.vscode/` and are committed.

## 📐 Conventions

- Device state goes through `backend/app/devices/registry.py`; anything that drives a
  device (a real integration like `app/devices/tuya.py`, or a future mock for a type with
  no hardware yet) calls into it. A device with no driver registered writes state directly;
  one with a driver (`register_driver`) has its writes routed through it first, and the
  registry stores whatever the hardware actually confirmed, not the raw request. Keep the
  API and frontend unaware of which kind they're talking to. There's no seeded mock data
  anymore (removed once the first real devices landed) - `registry.seed([])` if nothing's
  configured yet.
- Auth: one shared PIN (`HOMIE_PIN`, `app/auth.py`). New routers go into the `protected`
  router in `app/main.py`, never straight onto `app`; a test checks that nothing else is
  open. Personal files are found through `CONFIG_DIR` in `app/config.py`, not by path.
- New domains (todos, budget, voice) get their own router in `backend/app/api/`
  and their own module beside `devices/`.
- `frontend/src/types.ts` mirrors the backend Pydantic models; update both together.
- Frontend layout: `layouts/` (app shell), `pages/` (one folder per screen),
  `components/` (reusable), `hooks/`, `styles/tokens.css` (theme). One folder per
  component/page with its own CSS Module; import via the `@/` alias. A new screen
  = a page folder + a route in `router.tsx` + an entry in `components/NavRail/navItems.ts`.
- Todo privacy: only lists named in `MS_TODO_LISTS` (in the gitignored `.env`) are
  fetched; the rest of the user's lists never leave Microsoft. Keep that allowlist
  in the fetch path, don't filter after fetching. The one exception is the opt-in
  cleanup (`MS_TODO_CLEANUP_DAYS`, `app/todos/cleanup.py`), which reads only ids and
  completion times of all lists, never titles, and is off unless the user enables it.
  Never run it with `--delete` (or enable it) without the user's explicit go-ahead.
- Costs: monthly utilities/subscription costs live in Postgres (`docker-compose.yml`,
  a local container; real spending, never seeded with fixtures), managed by Alembic
  migrations in `backend/migrations/` and entered through the Stats screen (no
  spreadsheet import, on purpose). The connection URL is `DATABASE_URL` in `.env`
  (defaults in `app/config.py` to the local `docker-compose.yml` instance, so a fresh
  checkout needs no `.env` entry for it). Amounts are whole forints and may be negative
  (credits); a missing entry means no data, not 0; totals are always computed, never
  stored. An entry's amount can itself be missing (a metered item's quantity logged
  before the bill arrives) - but amount and quantity are never both missing at once
  (`EntryIn` rejects that), and a plain-count item (`unit = "1"`) always needs an
  amount, since its quantity is just a fixed 1, not something actually measured.
  Sections and items are listed per year (`cost_section_years` /
  `cost_item_years`) but keep one identity across years, so removing one only affects
  that year. Sections have a chart color (a key from `backend/app/costs/colors.py`,
  mapped to `--color-chart-<key>` in `tokens.css` - keep both in sync, and re-run the
  dataviz palette validator when changing the palette). Units (kWh, m3) belong to the
  item; the quantity and an optional note (up to 500 characters) belong to the entry
  (one month). Never write test data into the real database - use a temp SQLite
  database (`create_db_engine(tmp_path)`, no server needed) or mocked responses, and
  don't print the user's real cost figures or item names. The database was reset to
  empty on 2026-09-28 (both the pre-Postgres SQLite copy and the live Postgres data
  were deliberately deleted) - the user is re-entering everything through the Stats
  screen from scratch.
- Tuya devices (LEDs, Ledvance Smart+ lamps - both controlled through the Tuya app) are
  integrated locally, not through Tuya's cloud API or SmartThings' cloud-to-cloud bridge -
  see `app/devices/tuya.py`. Each device's `device_id` and `local_key` are a one-time pull
  from Tuya's IoT developer console (create a free project, "Link Tuya App Account" to scan
  a QR code from the phone app, then read the values off the linked device); after that,
  every read/write is a direct LAN call, no cloud involved. Devices are configured in the
  gitignored `backend/tuya_devices.json` (copy `tuya_devices.example.json`), one entry per
  device with a `dps` map from Homie's state keys (`is_on`, `brightness`, `color_temp`) to
  that device's Tuya data-point indices - these vary by product (DP "1" is a near-universal
  switch, but a bulb's brightness/color DPs depend on its category), so don't trust the
  example file's numbers for a different device. A key whose DP uses a non-1-100 native
  range (10-1000 is common) needs a matching `brightness_range`/`color_temp_range` in the
  config so `TuyaDriver` can convert both ways - leave it unset for a DP that's already ~0-100.
  Not every light has a `color_temp` DP; a Tuya "single_color" fixture (brightness-only, no
  physical color-mixing hardware) still accepts and reports one if you add it, since the Tuya
  app shows the same generic slider regardless of what the fixture can actually do - flag
  that in the config's `notes` (surfaced in the UI next to the control) rather than omitting
  the DP outright, which is a legitimate reason to write one. `set_multiple_values`/`status`
  calls are blocking, so `TuyaDriver` runs them via `asyncio.to_thread` rather than in the
  event loop. Samsung gear (AC done, TV/speaker not yet - see open decisions) is the
  deliberate exception to LAN-only, via SmartThings' cloud API (`app/devices/smartthings.py`).
  Auth is OAuth, not a Personal Access Token - PATs cap out at 24h with no way to extend (a
  Dec 2024 Samsung policy change), which doesn't work for an unattended poller. One-time
  setup: install the SmartThings CLI (`npm install -g @smartthings/cli`), `smartthings login`,
  then `smartthings apps:create` -> OAuth-In app, `classifications: ["CONNECTED_SERVICE"]`
  (not `AUTOMATION` - that's for SmartApps installed via the mobile app's routine flow, not a
  plain OAuth client, and silently 403s on `/oauth/authorize` if you pick it by mistake).
  Redirect URI **must be a real public HTTPS URL** - SmartThings' `/oauth/authorize` rejects
  `localhost` outright (confirmed by SmartThings staff on their community forum, not a bug on
  our end). `smartthings_login.py` uses `https://httpbin.org/get` for this, since it's only a
  one-time code capture, not a real running service - open the printed authorize URL, approve,
  then copy the `code` value out of httpbin's echoed JSON and paste it when the script asks.
  Scopes: `r:devices:* x:devices:* r:locations:*` (`l:devices` is documentation-only cruft -
  SmartThings staff confirmed on their forum it's unsupported and `r:devices:*` already covers
  listing; registering it causes `/oauth/authorize` to fail with an opaque `server_error`).
  No target URL needed (nothing
  pushes to us - the poller only pulls). Put the resulting client id/secret in `.env` as
  `SMARTTHINGS_CLIENT_ID`/`SMARTTHINGS_CLIENT_SECRET`, then sign in once:
  `.venv/bin/python -m app.devices.smartthings_login`. After that, `SmartThingsTokenProvider`
  refreshes itself indefinitely as long as it's used at least every 29 days - trivial, since
  the poller runs at least once a day. Since 2026-12-15 Samsung answers 402 to accounts
  without a paid API plan; the driver then retries hourly. Devices are configured the same shape as Tuya's, in the
  gitignored `backend/smartthings_devices.json` (copy `smartthings_devices.example.json`) -
  just `id`/`name`/`room`/`type`/`smartthings_id` (find the id via `GET /v1/devices`).
- Solar: a GoodWe inverter is read directly on the LAN (`app/solar/`, the `goodwe` library,
  UDP port 8899 - no cloud), address in `.env` as `GOODWE_HOST`. It is data only, shown on
  Home, deliberately not a device on the Devices screen (there's nothing to control). The
  inverter powers its WiFi dongle from the panels, so it leaves the network every night -
  "not answering" is reported as `asleep`, never as an error, and its DHCP-assigned address
  can change unless reserved in the router. There is no energy meter on it: only production
  is real; the library's `house_consumption` and meter fields are placeholders, don't show
  them. The library's broadcast discovery (`search_inverters`) doesn't work from macOS on
  this network - connect by address.
- Todos: Microsoft To Do is the source of truth (accessible everywhere, shared lists
  with other people); Homie is a wall view plus quick add/complete/delete, not a
  replacement. The backend caches open tasks only and validates list/task ids against
  that cache (Graph returns 400 for unknown list ids and silently succeeds for some
  unknown task ids, so it can't be trusted for 404s).
- Recurring tasks: completing one does NOT create a new task. Microsoft advances the
  same task (same id) in place, reopened with the next due date, and stores the finished
  occurrence as a separate completed task. Trust the PATCH reply's status/due date, not
  the fact that we asked for "completed". Deleting only completed instances is safe.
- Due dates: Graph returns them in UTC as the user's local midnight, so always convert
  to the `TIMEZONE` setting (default: the machine's) before taking the date. Don't slice
  the string. Test date logic with values around midnight and DST changes.
- **Never run mutating requests against the user's real data except scratch tasks you
  create yourself** (title them "Homie ..." and delete them right after), on a
  non-shared list. Don't derive ids by editing real ones (that once produced an id
  identical to a real task's). Don't print the user's real task titles into the session;
  use counts. Verify with a scan that no scratch tasks are left behind.
- UI targets a wall tablet first (dark, glanceable, 64px touch targets) but must
  stay usable on phone/desktop; use theme tokens instead of hardcoded values.
- Commits: clear, present-tense messages. No semver, changelog, or GitHub Projects
  board - deliberately skipped. Don't commit unless asked.

## ⚠️ Public repo - keep it clean

The GitHub repo is **public** (used as a resume reference). Never commit real
secrets or real personal data (tokens, actual cost figures, real todo items).
Use synthetic data in the repo. Real credentials go in the gitignored `backend/.env`,
never in code. Personal config follows the same rule: the weather
places live in the gitignored `backend/locations.json` (home location is personal),
with a committed `locations.example.json`. Never put the user's real home location or
travel places in committed files, docs, or examples. The same goes for their real
todo list names/tasks.

Secrets live in `backend/.env` (read by `app/config.py`), the Microsoft sign-in cache
`backend/.msal_token_cache.json`, and the SmartThings sign-in cache
`backend/.smartthings_token_cache.json` (both hold refresh tokens - secrets, owner-only,
gitignored). Todos setup is in `backend/README.md`; SmartThings setup is above.

## 🔜 Open decisions / known gaps

- Lilly's brain: fully local model (Ollama/llama.cpp, matches the localhost ethos,
  weaker tool-calling) vs a cloud API (more reliable, leaves the LAN). Undecided.
- Device state has no persistence yet (resets on restart); the costs data already
  uses Postgres, so reuse that setup (`app/costs/db.py`, Alembic) when devices need it.
  Matters less for a real device than a mock one, though - the hardware itself is the
  source of truth, so persistence would mostly be about caching/history, not necessity.
- AC and speaker are built (`app/devices/smartthings.py`). TVs are skipped on purpose - a real
  capability check (not just assumed) found their input-source switching is basically useless
  over this API (only the built-in tuner ever shows up, no HDMI ports), there's no working
  ambient/light control on this hardware, and the user doesn't need Homie-driven TV switching
  anyway (the remote already does that). The speaker only exposes power/volume/mute - its
  input-source capability (`samsungvd.audioInputSource`) offers just a "next source" cycle
  command, not a direct set, and that cycle command is a confirmed no-op on this hardware
  (repeated live tests: ACCEPTED, zero state change) - so it's left out rather than built as a
  button that does nothing. Also found mid-build: this speaker's SmartThings connection had
  silently gone OFFLINE (health check, stale status for ~2 months) independent of the hardware
  actually working - if a speaker/TV ever looks unresponsive from Homie, check
  `GET /v1/devices/{id}/health` before assuming it's a Homie bug.
- No general scheduler; background work is an asyncio task started in the lifespan
  (`run_tuya_poller` in `app/devices/tuya.py`, and the weather refresher in
  `app/weather/service.py`). Follow that pattern until something needs real scheduling.
  Pollers wait with `Activity.wait_for_next` (`app/activity.py`), not a plain sleep, so they
  rest while nobody has Homie open; in the frontend, refresh with `pollWhileVisible`.
- Tests cover auth and frontend serving only (`backend/tests/`); add more when touching
  real logic (registry write validation, Graph/budget code).
- The PIN is served over plain HTTP, so Homie must stay on the LAN (or behind a VPN); never
  suggest port-forwarding it. Per-user profiles only when someone needs separate data.
