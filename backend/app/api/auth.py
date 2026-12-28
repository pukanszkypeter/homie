from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from ..auth import SESSION_COOKIE, SESSION_SECONDS, PinAuth, PinLocked

router = APIRouter(prefix="/api/auth", tags=["auth"])


class AuthStatus(BaseModel):
    is_signed_in: bool


class PinIn(BaseModel):
    pin: str = Field(max_length=64)


@router.get("", response_model=AuthStatus)
async def get_auth(request: Request) -> AuthStatus:
    auth: PinAuth = request.app.state.auth
    return AuthStatus(is_signed_in=auth.is_valid(request.cookies.get(SESSION_COOKIE)))


@router.post("", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def sign_in(body: PinIn, request: Request, response: Response) -> None:
    auth: PinAuth = request.app.state.auth
    if not auth.is_required:
        return
    try:
        token = auth.sign_in(body.pin)
    except PinLocked as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many wrong PINs - try again in {exc.retry_after} seconds",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong PIN")
    # Not marked Secure: Homie is served over plain HTTP on the LAN, where browsers would
    # then never send it back.
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict"
    )
