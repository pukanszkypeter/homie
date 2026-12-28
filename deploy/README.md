# 📦 Running Homie on a home server

Three containers on a NAS or any other machine with Docker: the app (backend and frontend
in one image), Postgres, and a nightly database backup. Open it at `http://<server>:8000`.

**Keep it on the home network.** Don't forward its port in the router: it is plain HTTP
behind a single PIN. For access from elsewhere, use a VPN into your home network.

## 🔧 Setup

Make a folder on the server (e.g. `/volume1/docker/homie` on a Synology) with:

```
homie/
├── docker-compose.yml   # the one from this folder
├── .env                 # secrets and settings, see below
├── backups/             # empty; the database backups land here
└── config/              # personal config, copied from backend/ on the dev machine
    ├── locations.json
    ├── tuya_devices.json
    ├── smartthings_devices.json
    ├── .msal_token_cache.json
    └── .smartthings_token_cache.json
```

Everything in `config/` is optional; a missing file turns that feature off. The two
`.…_token_cache.json` files are sign-ins: treat them like passwords, and don't put the
folder anywhere it gets shared.

`.env` holds everything from [backend/.env.example](../backend/.env.example) except
`DATABASE_URL`, plus:

```bash
HOMIE_PIN=              # required, 6-12 digits
POSTGRES_PASSWORD=      # required; letters and digits only, e.g. from: openssl rand -hex 24
TIMEZONE=Europe/London  # yours - the container runs in UTC
PUID=1000               # your user on the server; `id` shows both numbers.
PGID=1000               # config/ and backups/ must belong to it
HOMIE_PORT=8000         # optional, if 8000 is taken
```

Set `POSTGRES_PASSWORD` before the first start: Postgres only reads it when it creates the
database. Then:

```bash
docker compose up -d
```

## 🚚 Moving existing data over

On the old machine, stop the backend, then dump the development database:

```bash
docker exec homie-db pg_dump -Fc -U homie homie > homie.dump
```

Copy `homie.dump` to the server's folder and restore it **before the app's first start**,
while the database is still empty:

```bash
docker compose up -d --wait db
docker compose exec -T db pg_restore -U homie -d homie --no-owner --exit-on-error < homie.dump
docker compose up -d
```

Once the server runs, don't run a second copy with the same SmartThings sign-in and Tuya
devices: refreshing the SmartThings token in one copy can sign the other one out, and many
Tuya devices accept one local connection at a time.

## 🔄 Updating

Every push to `main` is checked and published as a new image by
[the workflow](../.github/workflows/image.yml). To install it:

```bash
docker compose pull && docker compose up -d
```

Database migrations run by themselves at startup. To go back, replace `latest` in
`docker-compose.yml` with the commit hash of an earlier version; after a release that
changed the database, also restore a backup from before it.

## 💾 Backups

`backups/` gets a dump at startup and then every 24 hours, kept for 30 days. They sit on the
same disks as the database, so copy the folder somewhere else too.

To restore one, replacing what's in the database now:

```bash
docker compose stop app backup
docker compose exec -T db dropdb -U homie homie
docker compose exec -T db createdb -U homie homie
docker compose exec -T db pg_restore -U homie -d homie --no-owner --exit-on-error < backups/<file>.dump
docker compose up -d
```
