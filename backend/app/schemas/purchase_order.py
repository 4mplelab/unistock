from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from app.models.purchase_order import PurchaseType

_JST = timezone(timedelta(hours=9))


def _assume_jst(value: datetime) -> datetime:
    """時差の指定が無い日時(「2026-01-31」のような日付だけの指定を含む)は日本時間とみなす。"""
    return value.replace(tzinfo=_JST) if value.tzinfo is None else value


def _empty_to_none(value: str | None) -> str | None:
    return value or None


OrderedAt = Annotated[datetime, AfterValidator(_assume_jst)]
SupplierText = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None, AfterValidator(_empty_to_none)
]


class PurchaseOrderCreate(BaseModel):
    part_id: int
    shop_id: int
    quantity: int = Field(gt=0)
    note: str | None = Field(default=None, max_length=255)
    expected_delivery_date: date | None = Field(default=None)
    order_url: str | None = Field(default=None, max_length=2048)
    # 未指定なら現在時刻を使う
    ordered_at: OrderedAt | None = None
    amount: int | None = Field(default=None, ge=0)
    supplier: SupplierText = None
    supplier_order_no: SupplierText = None
    # 未指定ならBOMから自動で決める
    purchase_type: PurchaseType | None = None


class PurchaseOrderUpdate(BaseModel):
    """送られてきた項目だけを変更する(nullを送った項目は空にする)。"""

    note: str | None = Field(default=None, max_length=255)
    expected_delivery_date: date | None = None
    ordered_at: OrderedAt | None = None
    amount: int | None = Field(default=None, ge=0)
    supplier: SupplierText = None
    supplier_order_no: SupplierText = None
    purchase_type: PurchaseType | None = None

    @model_validator(mode="after")
    def _reject_null_for_required(self) -> "PurchaseOrderUpdate":
        for field in ("ordered_at", "purchase_type"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field}は空にできません")
        return self


class PurchaseOrderUrlUpdate(BaseModel):
    order_url: str | None = Field(default=None, max_length=2048)


class PurchaseOrderReceiveInput(BaseModel):
    # 未指定なら現在時刻を使う
    received_at: datetime | None = Field(default=None)


class PurchaseOrderRead(BaseModel):
    id: int
    part_id: int
    part_name: str
    shop_id: int
    quantity: int
    status: str
    ordered_at: datetime
    received_at: datetime | None
    expected_delivery_date: date | None
    note: str | None
    order_url: str | None
    amount: int | None
    supplier: str | None
    supplier_order_no: str | None
    purchase_type: str
    created_at: datetime


class PurchaseOrderListRead(BaseModel):
    items: list[PurchaseOrderRead]
    total: int
    # highlight指定時、その発注が含まれるページ番号(1始まり)。フロントエンドが
    # 自分でページを計算しなくても該当ページへ自動的に合わせられるようにする
    page: int = 1


class LeadTimeSummaryRead(BaseModel):
    # status=receivedの発注について、発注日(ordered_at)から入荷日(received_at)までの
    # 経過日数(四捨五入)を実績値として並べたもの。件数が少ない運用規模を想定し、
    # ヒストグラムのビン分けはバックエンドでは行わずフロントエンドに任せる
    lead_times_days: list[int]


class ReorderNeededRead(BaseModel):
    id: int
    name: str
    sku: str | None
    stock: int
    reserved: int
    available: int
    reorder_threshold: int
    purchase_url: str | None
    has_open_order: bool
    group: str | None
    colors: list[str] | None
    tags: list[str] | None
