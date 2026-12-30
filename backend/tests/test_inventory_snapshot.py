from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

import app.services.inventory_snapshot_service as snapshot_module
from app.models.assembly import Assembly
from app.models.assembly_item import AssemblyItem
from app.models.inventory_snapshot import InventorySnapshot, InventorySnapshotItem
from app.models.part import Part
from app.services.app_setting_service import AppSettingService
from app.services.data_reset_service import RESET_ALL_PHRASE, DataResetService
from app.services.inventory_snapshot_service import (
    InventorySnapshotService,
    due_reminder_target,
    due_snapshot_date,
    parse_months,
    parse_reminder_days,
)

_JST = timezone(timedelta(hours=9))


def _jst(*args: int) -> datetime:
    return datetime(*args, tzinfo=_JST).astimezone(timezone.utc)


@pytest.mark.parametrize(
    ("now", "months", "expected"),
    [
        (_jst(2030, 12, 31, 23, 59), {12}, None),
        (_jst(2031, 1, 1, 0, 0), {12}, date(2030, 12, 31)),
        (_jst(2031, 1, 3, 23, 59), {12}, date(2030, 12, 31)),
        (_jst(2031, 1, 4, 0, 0), {12}, None),
        (_jst(2031, 1, 1, 0, 0), {6}, None),
        (_jst(2031, 1, 1, 0, 0), set(), None),
        (_jst(2032, 3, 1, 0, 0), {2}, date(2032, 2, 29)),
    ],
)
def test_due_snapshot_date(now, months, expected):
    assert due_snapshot_date(now, months) == expected


@pytest.mark.parametrize(
    ("now", "months", "days", "expected"),
    [
        (_jst(2030, 12, 24, 8, 59), {12}, 7, None),
        (_jst(2030, 12, 24, 9, 0), {12}, 7, date(2030, 12, 31)),
        (_jst(2030, 12, 31, 23, 59), {12}, 7, date(2030, 12, 31)),
        (_jst(2031, 1, 1, 0, 0), {12}, 7, None),
        (_jst(2030, 12, 31, 12, 0), set(), 7, None),
        # 2月は28日しかないため、28日前は前月末にあたる
        (_jst(2031, 1, 31, 9, 0), {2}, 28, date(2031, 2, 28)),
        (_jst(2031, 1, 31, 8, 59), {2}, 28, None),
        # 年をまたぐ対象月
        (_jst(2030, 12, 31, 12, 0), {1}, 28, None),
        (_jst(2031, 1, 3, 9, 0), {1}, 28, date(2031, 1, 31)),
    ],
)
def test_due_reminder_target(now, months, days, expected):
    assert due_reminder_target(now, months, days) == expected


@pytest.mark.parametrize("value", ["0", "13", "abc", "1,13"])
def test_parse_months_rejects_invalid(value):
    with pytest.raises(ValueError):
        parse_months(value)


@pytest.mark.parametrize("value", ["", "0", "29", "abc"])
def test_parse_reminder_days_rejects_invalid(value):
    with pytest.raises(ValueError):
        parse_reminder_days(value)


async def _seed(session) -> tuple[Part, Assembly]:
    screw = Part(name="ネジ", stock=10, reserved=2, unit_cost=5, group="金物", colors=["ブラック"])
    case = Part(name="ケース", stock=-3, reserved=0)
    unit = Assembly(name="ユニット", stock=4, reserved=1, unit_cost=100)
    session.add_all([screw, case, unit])
    await session.flush()
    session.add(AssemblyItem(assembly_id=unit.id, material_part_id=screw.id, quantity=2))
    await session.commit()
    return screw, unit


async def test_capture_saves_once_and_keeps_values_at_that_time(db_session):
    screw, _ = await _seed(db_session)
    service = InventorySnapshotService(db_session)

    assert await service.capture_if_due(_jst(2030, 12, 31, 23, 55)) is None
    assert await service.capture_if_due(_jst(2031, 1, 1, 0, 0)) is not None

    # 保存後に在庫・名前・単価が変わっても、記録は変わらず、取り直しもしない
    screw.stock, screw.name, screw.unit_cost = 999, "別名", 1
    await db_session.commit()
    assert await service.capture_if_due(_jst(2031, 1, 1, 0, 5)) is None

    items = (await db_session.execute(select(InventorySnapshotItem))).scalars().all()
    assert {(i.item_type, i.name, i.stock, i.reserved, i.unit_cost) for i in items} == {
        ("part", "ネジ", 10, 2, 5),
        ("part", "ケース", -3, 0, None),
        ("assembly", "ユニット", 4, 1, 110),
    }

    [row] = await service.list_snapshots()
    assert row.snapshot_date == date(2030, 12, 31)
    assert (row.part_count, row.assembly_count) == (2, 1)
    assert (row.total_amount, row.negative_stock_count, row.missing_cost_count) == (490, 1, 1)

    snapshot_date, content = await service.export_csv(row.id)
    lines = content.splitlines()
    assert snapshot_date == date(2030, 12, 31)
    assert lines[0] == "種別,ID,名前,SKU,グループ,カラー,在庫,引当,単価,金額"
    assert f"部品,{screw.id},ネジ,,金物,ブラック,10,2,5,50" in lines
    assert len(lines) == 4


async def test_capture_follows_configured_months(db_session):
    await _seed(db_session)
    service = InventorySnapshotService(db_session)
    settings = AppSettingService(db_session)

    await settings.set("month_end_inventory.months", "")
    assert await service.capture_if_due(_jst(2031, 1, 1, 0, 0)) is None
    await settings.set("month_end_inventory.months", "6,12")
    assert await service.capture_if_due(_jst(2031, 6, 1, 0, 0)) is None
    snapshot = await service.capture_if_due(_jst(2031, 7, 1, 0, 0))
    assert snapshot.snapshot_date == date(2031, 6, 30)


async def test_reset_all_deletes_snapshots(db_session):
    await _seed(db_session)
    await InventorySnapshotService(db_session).capture_if_due(_jst(2031, 1, 1, 0, 0))
    await DataResetService(db_session).reset_all(RESET_ALL_PHRASE)
    assert (await db_session.execute(select(InventorySnapshot))).first() is None


async def test_reminder_waits_for_destination_and_is_sent_once_per_target(db_session, monkeypatch):
    sent = []

    async def fake_notify(session, category, message, shop_ids):
        sent.append(message)

    monkeypatch.setattr(snapshot_module, "notify", fake_notify)
    await _seed(db_session)
    service = InventorySnapshotService(db_session)
    settings = AppSettingService(db_session)

    # 通知がOFFの間は送信済みにしない
    assert not await service.send_reminder_if_due(_jst(2030, 12, 24, 9, 0))

    await settings.set("notification.email.enabled", "true")
    await settings.set("notification.email.to", "user@example.com")
    assert not await service.send_reminder_if_due(_jst(2030, 12, 24, 9, 5))
    await settings.set("notification.enabled.month_end_inventory.email", "true")

    assert await service.send_reminder_if_due(_jst(2030, 12, 24, 9, 10))
    assert not await service.send_reminder_if_due(_jst(2030, 12, 24, 9, 15))
    assert not await service.send_reminder_if_due(_jst(2030, 12, 31, 9, 0))

    # 次の対象月では改めて送る。日数の設定にも従う
    await settings.set("month_end_inventory.months", "1,12")
    await settings.set("month_end_inventory.reminder_days", "3")
    assert not await service.send_reminder_if_due(_jst(2031, 1, 28, 8, 59))
    assert await service.send_reminder_if_due(_jst(2031, 1, 28, 9, 0))

    assert len(sent) == 2
    assert sent[0].startswith("12/31までに") and sent[1].startswith("1/31までに")
    assert "- ケース: 在庫 -3" in sent[0]
    assert "単価が未入力の部品(金額は0円になります): 1件\n- ケース" in sent[0]


async def test_reminder_message_limits_item_names(db_session):
    db_session.add_all([Part(name=f"部品{i:02}", stock=-1, unit_cost=1) for i in range(25)])
    await db_session.commit()
    message = await InventorySnapshotService(db_session)._build_reminder_message(date(2030, 12, 31))
    assert "在庫がマイナスの部品・中間品: 25件" in message
    assert "- ほか5件" in message and "部品20" not in message
