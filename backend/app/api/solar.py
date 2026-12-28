from __future__ import annotations

from fastapi import APIRouter, Request

from ..solar.models import SolarResponse

router = APIRouter(prefix="/api/solar", tags=["solar"])


@router.get("", response_model=SolarResponse)
async def get_solar(request: Request) -> SolarResponse:
    return request.app.state.solar.get()
