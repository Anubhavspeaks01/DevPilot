"""Root API router assembling feature routers under /api."""

from fastapi import APIRouter

from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.eval import router as eval_router
from app.api.health import router as health_router
from app.api.repositories import router as repositories_router
from app.api.tasks import router as tasks_router

api_router = APIRouter(prefix="/api")
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(repositories_router)
api_router.include_router(tasks_router)
api_router.include_router(dashboard_router)
api_router.include_router(eval_router)
