"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    assistant,
    auth,
    dashboard,
    evaluations,
    external_projects,
    health,
    incidents,
    investigations,
    monitoring_notifications,
    optimization,
    remediation,
    runtimes,
    sandbox,
    settings,
    tools,
    verification_memory,
    workspaces,
)
from app.mcp.server import router as mcp_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(workspaces.router)
api_v1_router.include_router(dashboard.router)
api_v1_router.include_router(evaluations.router)
api_v1_router.include_router(runtimes.router)
api_v1_router.include_router(optimization.router)
api_v1_router.include_router(assistant.router)
api_v1_router.include_router(monitoring_notifications.router)
api_v1_router.include_router(external_projects.router)
api_v1_router.include_router(incidents.router)
api_v1_router.include_router(investigations.router)
api_v1_router.include_router(remediation.router)
api_v1_router.include_router(verification_memory.router)
api_v1_router.include_router(sandbox.router)
api_v1_router.include_router(tools.router)
api_v1_router.include_router(mcp_router)
api_v1_router.include_router(settings.router)
