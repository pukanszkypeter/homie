"""Serves the built frontend, so the packaged app is one process on one address."""

from __future__ import annotations

from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope


class FrontendFiles(StaticFiles):
    """Static files, with index.html for the client-side routes (/devices, /stats, ...)."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            # A missing API route or asset must stay a 404, not turn into a page.
            if exc.status_code != 404 or path.startswith(("api/", "assets/")):
                raise
            response = await super().get_response("index.html", scope)
        # Vite puts a content hash in the names under assets/, so those never change;
        # everything else is revalidated, so an update shows up on the next load.
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        )
        return response
