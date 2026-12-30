import enum
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PurchaseOrderStatus(str, enum.Enum):
    ORDERED = "ordered"
    RECEIVED = "received"
    CANCELLED = "cancelled"


class PurchaseType(str, enum.Enum):
    STOCK = "stock"  # 仕入(販売する商品の部品)
    PROTOTYPE = "prototype"  # 試作


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_purchase_orders_quantity"),
        CheckConstraint("amount IS NULL OR amount >= 0", name="ck_purchase_orders_amount"),
        CheckConstraint("purchase_type IN ('stock', 'prototype')", name="ck_purchase_orders_purchase_type"),
        # 購入先での1つの注文の同じ部品を、二重に登録しない(外部からの自動登録の重複防止)。
        # 取り消した発注が自動登録で復活しないよう、キャンセル済みも対象に含める
        Index(
            "ix_purchase_orders_unique_supplier_order",
            "supplier",
            "supplier_order_no",
            "part_id",
            unique=True,
            postgresql_where=text("supplier IS NOT NULL AND supplier_order_no IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    part_id: Mapped[int] = mapped_column(ForeignKey("parts.id"), nullable=False)
    # 部品自体は複数ショップで共有する在庫だが、「どの発注がどのショップの需要による
    # ものか」を明確に記録するため必須にする(将来のショップ別アクセス権限機能に向けて)。
    # 発注操作時はUIで選ばせず、ヘッダーで選択中のショップを自動的に使う
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=PurchaseOrderStatus.ORDERED.value)
    ordered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 任意入力。過ぎても自動で何かするわけではないが、ダッシュボード・発注管理での
    # 「納期超過」表示の基準に使う
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(255))
    # 実際に発注先(仕入れ先サイト等)で発注した後、その注文ページのURLを控えておくための
    # 参照用フィールド。発注(UniStock側の記録作成)とは別のタイミングで入力・更新される
    order_url: Mapped[str | None] = mapped_column(String(2048))
    # 実際に支払った金額(円)。未入力はNone(0円との区別のため)
    amount: Mapped[int | None] = mapped_column(Integer)
    supplier: Mapped[str | None] = mapped_column(String(100))
    # 購入先での注文番号。1回の買い物は部品ごとに複数の発注に分かれるため、同じ番号が並びうる
    supplier_order_no: Mapped[str | None] = mapped_column(String(100))
    # 同じ部品でも買う目的が変わるため、部品ではなく発注に持たせる。発注時に決めて保存し、
    # 後からBOMが変わっても過去の発注は変えない(purchase_order_service.default_purchase_type参照)
    purchase_type: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
