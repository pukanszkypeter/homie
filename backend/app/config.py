from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import tzlocal
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
# Where the personal, gitignored files live (device lists, locations, sign-in caches). In
# Docker this is a folder mounted from the host, so they stay out of the image.
CONFIG_DIR = Path(os.environ.get("HOMIE_CONFIG_DIR") or BACKEND_DIR)
# The built frontend to serve; unset in development, where Vite serves it.
FRONTEND_DIR = os.environ.get("HOMIE_FRONTEND_DIR")
SESSION_SECRET_FILE = CONFIG_DIR / ".session_secret"
TOKEN_CACHE_FILE = CONFIG_DIR / ".msal_token_cache.json"
SMARTTHINGS_TOKEN_CACHE_FILE = CONFIG_DIR / ".smartthings_token_cache.json"


class Settings(BaseSettings):
    """Secrets and personal config, read from backend/.env (gitignored)."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,  # a rejected PIN must not end up in the log
    )

    # 6-12 digits, asked for once per browser. Empty turns the gate off, which is only fine
    # while the server listens on localhost - the Docker image sets homie_require_pin, so
    # it refuses to start without one.
    homie_pin: str = ""
    homie_require_pin: bool = False

    # Matches docker-compose.yml's defaults, so a fresh checkout works with no .env
    # entry once `docker compose up -d` is running. Override if the Postgres this
    # points at isn't the local dev one (e.g. the NAS later).
    database_url: str = "postgresql+psycopg://homie:homie@localhost:5432/homie"

    # OAuth client for the SmartThings cloud API - the LAN-only rule's deliberate exception
    # for Samsung gear (AC, TV, speaker). A Personal Access Token was used at first, but
    # those cap out at 24h with no way to extend (a Dec 2024 Samsung policy change), which
    # doesn't work for an unattended poller - this is an OAuth-In app instead (one-time
    # browser sign-in via `python -m app.devices.smartthings_login`, see backend/README.md),
    # refreshed automatically after that. Empty disables the integration.
    smartthings_client_id: str = ""
    smartthings_client_secret: str = ""

    # Address of a GoodWe solar inverter on the LAN (read locally, no cloud) - give it a DHCP
    # reservation in the router so this stays valid. Empty disables the integration.
    goodwe_host: str = ""

    ms_client_id: str = ""
    # Comma-separated names of the To Do lists to show. Empty means none: lists that
    # aren't named are never fetched, so private lists stay private.
    ms_todo_lists: str = ""

    # IANA name, e.g. "Europe/London". Decides which calendar day a due date falls on.
    # Empty means this machine's timezone (set it explicitly on a server that runs in UTC).
    timezone: str = ""

    # Delete completed tasks older than this many days from ALL lists, daily. 0 = off.
    ms_todo_cleanup_days: int = 0

    @field_validator("homie_pin")
    @classmethod
    def _check_pin(cls, pin: str) -> str:
        if pin and not (pin.isascii() and pin.isdigit() and 6 <= len(pin) <= 12):
            raise ValueError("HOMIE_PIN must be 6-12 digits")
        return pin

    @property
    def tzinfo(self) -> dt.tzinfo:
        return ZoneInfo(self.timezone) if self.timezone else tzlocal.get_localzone()

    @property
    def todo_list_names(self) -> list[str]:
        return [name.strip() for name in self.ms_todo_lists.split(",") if name.strip()]
