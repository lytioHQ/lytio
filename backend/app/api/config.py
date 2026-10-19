from fastapi import APIRouter

from app.services.feature_flags import all_flags

router = APIRouter(prefix="/api/config", tags=["config"])


@router.get("/features")
async def features():
    return {"flags": all_flags()}
