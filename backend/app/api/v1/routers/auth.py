"""Auth endpoints. TODO(sprint): implement — see docs/architecture/03-api-design.md."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    summary="Register organization + owner (US-01)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def post_auth_0() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-01 not implemented yet")


@router.post("/login", summary="Log in (US-02)", status_code=status.HTTP_501_NOT_IMPLEMENTED)
def post_auth_1() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-02 not implemented yet")


@router.post(
    "/refresh", summary="Rotate refresh token (US-02)", status_code=status.HTTP_501_NOT_IMPLEMENTED
)
def post_auth_2() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-02 not implemented yet")


@router.post("/logout", summary="Log out (US-02)", status_code=status.HTTP_501_NOT_IMPLEMENTED)
def post_auth_3() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-02 not implemented yet")


@router.post(
    "/password-reset/request",
    summary="Request password reset (US-02)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def post_auth_4() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-02 not implemented yet")


@router.post(
    "/password-reset/confirm",
    summary="Confirm password reset (US-02)",
    status_code=status.HTTP_501_NOT_IMPLEMENTED,
)
def post_auth_5() -> None:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "US-02 not implemented yet")
