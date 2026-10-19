from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.core.database import get_db
from app.schemas.release import ReleaseCreate, ReleaseResponse, ReleaseUpdate
from app.services import release_service

admin_router = APIRouter(prefix="/api/admin/releases", tags=["release_admin"])


@admin_router.get("", response_model=list[ReleaseResponse])
async def list_releases(
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    return await release_service.list_releases(db)


@admin_router.post("", response_model=ReleaseResponse, status_code=201)
async def create_release(
    data: ReleaseCreate,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    try:
        return await release_service.create_release(db, data.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@admin_router.patch("/{release_id}", response_model=ReleaseResponse)
async def update_release(
    release_id: int,
    changes: ReleaseUpdate,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    release = await release_service.get_release(db, release_id)
    if not release:
        raise HTTPException(status_code=404, detail="Release not found")
    try:
        return await release_service.update_release(db, release, changes.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
