from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.inventory_snapshot import InventorySnapshotDetail, InventorySnapshotRead
from app.services.auth_service import require_auth
from app.services.inventory_snapshot_service import InventorySnapshotNotFoundError, InventorySnapshotService

router = APIRouter(
    prefix="/api/inventory-snapshots", tags=["inventory-snapshots"], dependencies=[Depends(require_auth)]
)


@router.get("", response_model=list[InventorySnapshotRead])
async def list_inventory_snapshots(session: AsyncSession = Depends(get_db)) -> list[InventorySnapshotRead]:
    return await InventorySnapshotService(session).list_snapshots()


@router.get("/{snapshot_id}", response_model=InventorySnapshotDetail)
async def get_inventory_snapshot(
    snapshot_id: int, session: AsyncSession = Depends(get_db)
) -> InventorySnapshotDetail:
    try:
        return await InventorySnapshotService(session).get_snapshot(snapshot_id)
    except InventorySnapshotNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.get("/{snapshot_id}/export")
async def export_inventory_snapshot(snapshot_id: int, session: AsyncSession = Depends(get_db)) -> Response:
    try:
        snapshot_date, csv_content = await InventorySnapshotService(session).export_csv(snapshot_id)
    except InventorySnapshotNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return Response(
        # 表計算ソフトで開いても文字化けしないよう、BOM付きにする
        content=csv_content.encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=month-end-inventory-{snapshot_date.isoformat()}.csv"},
    )
