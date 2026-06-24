"""Auth dependency for device push endpoints (single shared token, single-user)."""

from __future__ import annotations

from fastapi import Header, HTTPException

from tessera.config import get_settings


def require_device_token(x_device_token: str = Header(...)) -> None:
    if x_device_token != get_settings().device_token:
        raise HTTPException(status_code=401, detail="invalid device token")
