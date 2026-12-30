from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from app.models.assembly import Assembly
from app.models.assembly_item import AssemblyItem
from app.models.bom import BomItem
from app.models.part import Part
from app.models.shop import Shop
from app.schemas.purchase_order import PurchaseOrderCreate, PurchaseOrderUpdate
from app.services.purchase_order_service import (
    DuplicatePurchaseOrderError,
    PurchaseOrderService,
    list_bom_part_ids,
)


async def _seed(session) -> tuple[Shop, dict[str, Part]]:
    shop = Shop(name="ショップ", platform="manual")
    parts = {name: Part(name=name) for name in ("直接", "材料", "孫材料", "未使用中間品の材料", "BOM外")}
    outer, inner, unused = Assembly(name="外側"), Assembly(name="内側"), Assembly(name="未使用")
    session.add_all([shop, *parts.values(), outer, inner, unused])
    await session.flush()
    session.add_all(
        [
            BomItem(shop_id=shop.id, item_id="a", component_type="part", part_id=parts["直接"].id),
            BomItem(shop_id=shop.id, item_id="a", component_type="assembly", assembly_id=outer.id),
            BomItem(shop_id=shop.id, item_id="b", component_type="none"),
            AssemblyItem(assembly_id=outer.id, material_part_id=parts["材料"].id),
            AssemblyItem(assembly_id=outer.id, material_assembly_id=inner.id),
            AssemblyItem(assembly_id=inner.id, material_part_id=parts["孫材料"].id),
            AssemblyItem(assembly_id=unused.id, material_part_id=parts["未使用中間品の材料"].id),
        ]
    )
    await session.commit()
    return shop, parts


async def test_bom_part_ids_follow_nested_assemblies(db_session):
    _, parts = await _seed(db_session)
    assert await list_bom_part_ids(db_session) == {parts[n].id for n in ("直接", "材料", "孫材料")}


async def test_purchase_type_is_decided_at_order_time_and_can_be_overridden(db_session):
    shop, parts = await _seed(db_session)
    service = PurchaseOrderService(db_session)

    async def create(name: str, **kwargs):
        return await service.create_order(
            PurchaseOrderCreate(part_id=parts[name].id, shop_id=shop.id, quantity=1, **kwargs)
        )

    assert (await create("孫材料")).purchase_type == "stock"
    outside = await create("BOM外")
    assert outside.purchase_type == "prototype"
    assert (await create("BOM外", purchase_type="stock")).purchase_type == "stock"

    # 後からBOMに入っても、過去の発注は変わらない
    db_session.add(BomItem(shop_id=shop.id, item_id="c", component_type="part", part_id=parts["BOM外"].id))
    await db_session.commit()
    await db_session.refresh(outside)
    assert outside.purchase_type == "prototype"
    assert (await create("BOM外")).purchase_type == "stock"


async def test_duplicate_supplier_order_is_rejected_even_if_cancelled(db_session):
    shop, parts = await _seed(db_session)
    service = PurchaseOrderService(db_session)
    shop_id, part_id, other_id = shop.id, parts["直接"].id, parts["材料"].id

    def data(part: int, supplier: str | None = "購入先", no: str | None = "A-1"):
        return PurchaseOrderCreate(
            part_id=part, shop_id=shop_id, quantity=1, supplier=supplier, supplier_order_no=no
        )

    first_id = (await service.create_order(data(part_id))).id
    await service.cancel_order(first_id)
    with pytest.raises(DuplicatePurchaseOrderError, match=f"発注#{first_id}"):
        await service.create_order(data(part_id, supplier=" 購入先 "))

    # 別の部品・別の注文番号・注文番号なしは登録できる
    second_id = (await service.create_order(data(other_id))).id
    await service.create_order(data(part_id, no="A-2"))
    await service.create_order(data(part_id, no=None))
    await service.create_order(data(part_id, no=""))

    third_id = (await service.create_order(data(other_id, no="A-3"))).id
    with pytest.raises(DuplicatePurchaseOrderError, match=f"発注#{second_id}"):
        await service.update_order(third_id, PurchaseOrderUpdate(supplier_order_no="A-1"))


async def test_ordered_at_and_partial_update(db_session):
    shop, parts = await _seed(db_session)
    service = PurchaseOrderService(db_session)
    order = await service.create_order(
        PurchaseOrderCreate(
            part_id=parts["直接"].id,
            shop_id=shop.id,
            quantity=3,
            ordered_at="2030-01-31",
            amount=1200,
            supplier="購入先",
            expected_delivery_date="2030-02-10",
        )
    )
    # 日付だけの指定は日本時間の0:00
    assert order.ordered_at == datetime(2030, 1, 30, 15, 0, tzinfo=timezone.utc)

    order = await service.update_order(order.id, PurchaseOrderUpdate(amount=None, purchase_type="prototype"))
    assert (order.amount, order.purchase_type) == (None, "prototype")
    assert (order.supplier, order.expected_delivery_date) == ("購入先", date(2030, 2, 10))


@pytest.mark.parametrize("field", ["ordered_at", "purchase_type"])
def test_update_rejects_null_for_required_fields(field):
    with pytest.raises(ValidationError):
        PurchaseOrderUpdate(**{field: None})
