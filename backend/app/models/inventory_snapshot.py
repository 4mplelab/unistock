import enum
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class InventorySnapshotItemType(str, enum.Enum):
    PART = "part"
    ASSEMBLY = "assembly"


class InventorySnapshot(Base):
    """月末時点の在庫の記録。1つの対象日につき1件だけ保存する。"""

    __tablename__ = "inventory_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # どの日の終わりの在庫か(日本時間)。実際に取得した時刻はtaken_at
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True)
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    items: Mapped[list["InventorySnapshotItem"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="InventorySnapshotItem.id"
    )


class InventorySnapshotItem(Base):
    """月末在庫の明細。後から部品/中間品が変更・削除されても当時の内容が残るよう、
    参照(FK)ではなくその時点の値を写して持つ。"""

    __tablename__ = "inventory_snapshot_items"
    __table_args__ = (
        CheckConstraint("item_type IN ('part', 'assembly')", name="ck_inventory_snapshot_items_item_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("inventory_snapshots.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_type: Mapped[str] = mapped_column(String(10), nullable=False)
    # 当時の部品/中間品のid(削除されている場合もある)
    item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    sku: Mapped[str | None] = mapped_column(String(100))
    group: Mapped[str | None] = mapped_column(String(100))
    colors: Mapped[list[str] | None] = mapped_column(ARRAY(String(50)))
    stock: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved: Mapped[int] = mapped_column(Integer, nullable=False)
    # 部品は単価(未入力はNone)、中間品は材料と追加費用を合わせた原価
    unit_cost: Mapped[int | None] = mapped_column(Integer)
