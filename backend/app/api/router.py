"""Top-level API router aggregating every feature router."""
from __future__ import annotations

from fastapi import APIRouter

from app.api import accounts, auth, dashboard, resources, sync_tasks

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(accounts.router)
api_router.include_router(resources.router)
api_router.include_router(sync_tasks.router)
api_router.include_router(dashboard.router)
