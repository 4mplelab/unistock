import logging
from datetime import datetime, timezone

from app.database import AsyncSessionLocal
from app.services.inventory_snapshot_service import InventorySnapshotService
from app.services.scheduler import scheduler

logger = logging.getLogger(__name__)

JOB_ID = "inventory-snapshot"


async def run_inventory_snapshot_job() -> None:
    now = datetime.now(timezone.utc)
    # お知らせの失敗で在庫の保存まで止めないよう、別々に扱う
    async with AsyncSessionLocal() as session:
        try:
            snapshot = await InventorySnapshotService(session).capture_if_due(now)
            if snapshot is not None:
                logger.info("月末在庫を保存しました: %s", snapshot.snapshot_date)
        except Exception:  # noqa: BLE001
            logger.exception("月末在庫の保存中にエラーが発生しました")
            await session.rollback()
    async with AsyncSessionLocal() as session:
        try:
            await InventorySnapshotService(session).send_reminder_if_due(now)
        except Exception:  # noqa: BLE001
            logger.exception("月末在庫のお知らせの送信中にエラーが発生しました")
            await session.rollback()


def start_inventory_snapshot_scheduler() -> None:
    # 月が替わった瞬間(日本時間0:00ちょうど)に取得できるよう、intervalではなく毎時0分起点の
    # cronで動かす。失敗・停止中だった場合は次の5分後に取り直す
    scheduler.add_job(
        run_inventory_snapshot_job,
        "cron",
        minute="*/5",
        id=JOB_ID,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60,
    )


def shutdown_inventory_snapshot_scheduler() -> None:
    if scheduler.get_job(JOB_ID):
        scheduler.remove_job(JOB_ID)
