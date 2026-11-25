from fastapi import APIRouter

from ai_osm_platform.api.endpoints.v1 import router as v1_router

api_router = APIRouter()
api_router.include_router(v1_router, prefix="/api")
