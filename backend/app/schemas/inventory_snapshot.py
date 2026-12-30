from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, computed_field


class InventorySnapshotRead(BaseModel):
    id: int
    snapshot_date: date
    taken_at: datetime
    part_count: int
    assembly_count: int
    # 在庫×単価の合計(円)。単価が未入力の部品は0円として計算する
    total_amount: int
    negative_stock_count: int
    missing_cost_count: int


class InventorySnapshotItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_type: str
    item_id: int
    name: str
    sku: str | None
    group: str | None
    colors: list[str] | None
    stock: int
    reserved: int
    unit_cost: int | None

    @computed_field
    @property
    def amount(self) -> int | None:
        return self.stock * self.unit_cost if self.unit_cost is not None else None


class InventorySnapshotDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    snapshot_date: date
    taken_at: datetime
    items: list[InventorySnapshotItemRead]
