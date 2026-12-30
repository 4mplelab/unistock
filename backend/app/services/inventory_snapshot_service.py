import calendar
import csv
import io
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.assembly import Assembly
from app.models.inventory_snapshot import (
    InventorySnapshot,
    InventorySnapshotItem,
    InventorySnapshotItemType,
)
from app.models.part import Part
from app.schemas.inventory_snapshot import InventorySnapshotDetail, InventorySnapshotRead
from app.services.app_setting_service import AppSettingService
from app.services.assembly_service import AssemblyService
from app.services.notification_service import has_destination, notify
from app.services.shop_service import ShopService

_JST = timezone(timedelta(hours=9))

MONTHS_KEY = "month_end_inventory.months"
REMINDER_DAYS_KEY = "month_end_inventory.reminder_days"
REMINDER_LAST_SENT_KEY = "month_end_inventory.reminder_last_sent"
REMINDER_CATEGORY = "month_end_inventory"
DEFAULT_MONTHS = "12"
DEFAULT_REMINDER_DAYS = "7"
MAX_REMINDER_DAYS = 28

# 月が替わってから、前月末の在庫としてまだ保存してよい日数。サーバーが止まっていた場合の
# 取り直し用で、これを過ぎた在庫は月末の在庫とは言えないため保存しない
_CAPTURE_GRACE_DAYS = 3
_REMINDER_TIME = time(9, 0)
# Webhookの文字数上限(Discordは2000文字)に収めるため、品目名を載せる件数を絞る
_REMINDER_MAX_ITEMS = 20

CSV_COLUMNS = ["種別", "ID", "名前", "SKU", "グループ", "カラー", "在庫", "引当", "単価", "金額"]
_ITEM_TYPE_LABEL = {
    InventorySnapshotItemType.PART.value: "部品",
    InventorySnapshotItemType.ASSEMBLY.value: "中間品",
}


class InventorySnapshotNotFoundError(Exception):
    pass


def parse_months(value: str) -> set[int]:
    """「6,12」形式の設定値を月の集合にする。空文字は「保存しない」。"""
    months = {int(m) for m in value.split(",") if m.strip()}
    if not months <= set(range(1, 13)):
        raise ValueError("月は1〜12で指定してください")
    return months


def parse_reminder_days(value: str) -> int:
    days = int(value)
    if not 1 <= days <= MAX_REMINDER_DAYS:
        raise ValueError(f"お知らせの日数は1〜{MAX_REMINDER_DAYS}で指定してください")
    return days


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def due_snapshot_date(now: datetime, months: set[int]) -> date | None:
    """今保存すべき月末在庫の対象日(前月の末日)。保存する時期・月でなければNone。"""
    today = now.astimezone(_JST).date()
    previous_month_end = today.replace(day=1) - timedelta(days=1)
    if today.day <= _CAPTURE_GRACE_DAYS and previous_month_end.month in months:
        return previous_month_end
    return None


def due_reminder_target(now: datetime, months: set[int], days_before: int) -> date | None:
    """お知らせを送る時期に入っている、次の対象日(月末)。まだ早ければNone。"""
    now_jst = now.astimezone(_JST)
    # days_beforeは最大28日なので、当月末と翌月末だけ見れば足りる
    this_month_end = _month_end(now_jst.year, now_jst.month)
    next_month_start = this_month_end + timedelta(days=1)
    for target in (this_month_end, _month_end(next_month_start.year, next_month_start.month)):
        if target.month not in months:
            continue
        send_at = datetime.combine(target - timedelta(days=days_before), _REMINDER_TIME, tzinfo=_JST)
        return target if send_at <= now_jst else None
    return None


def _item_label(item: Part | Assembly) -> str:
    details = [item.group, *(getattr(item, "colors", None) or [])]
    suffix = "・".join(d for d in details if d)
    return f"{item.name}({suffix})" if suffix else item.name


def _format_section(title: str, lines: list[str]) -> str:
    shown = [f"- {line}" for line in lines[:_REMINDER_MAX_ITEMS]]
    if len(lines) > _REMINDER_MAX_ITEMS:
        shown.append(f"- ほか{len(lines) - _REMINDER_MAX_ITEMS}件")
    return "\n".join([f"{title}: {len(lines)}件", *shown])


class InventorySnapshotService:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def capture_if_due(self, now: datetime) -> InventorySnapshot | None:
        """設定された月の末日の在庫がまだ保存されていなければ保存する。"""
        snapshot_date = due_snapshot_date(now, await self._get_months())
        if snapshot_date is None:
            return None
        existing = await self._session.execute(
            select(InventorySnapshot.id).where(InventorySnapshot.snapshot_date == snapshot_date)
        )
        if existing.first() is not None:
            return None
        return await self._capture(snapshot_date, now)

    async def _capture(self, snapshot_date: date, now: datetime) -> InventorySnapshot:
        parts = await self._list_parts()
        assemblies = await self._list_assemblies()
        assembly_costs = await AssemblyService(self._session).compute_costs()

        snapshot = InventorySnapshot(snapshot_date=snapshot_date, taken_at=now)
        snapshot.items = [
            InventorySnapshotItem(
                item_type=InventorySnapshotItemType.PART.value,
                item_id=p.id,
                name=p.name,
                sku=p.sku,
                group=p.group,
                colors=p.colors,
                stock=p.stock,
                reserved=p.reserved,
                unit_cost=p.unit_cost,
            )
            for p in parts
        ] + [
            InventorySnapshotItem(
                item_type=InventorySnapshotItemType.ASSEMBLY.value,
                item_id=a.id,
                name=a.name,
                sku=a.sku,
                group=a.group,
                stock=a.stock,
                reserved=a.reserved,
                unit_cost=assembly_costs.get(a.id, 0),
            )
            for a in assemblies
        ]
        self._session.add(snapshot)
        await self._session.commit()
        return snapshot

    async def send_reminder_if_due(self, now: datetime) -> bool:
        """月末の前に、在庫を実物に合わせるようお知らせを送る。

        送信先が1つも無い間は送信済みにしない(後から通知をONにした場合に届くようにするため)。
        """
        setting_service = AppSettingService(self._session)
        days_before = parse_reminder_days(await setting_service.get_value(REMINDER_DAYS_KEY, DEFAULT_REMINDER_DAYS))
        target = due_reminder_target(now, await self._get_months(), days_before)
        if target is None:
            return False
        if await setting_service.get_value(REMINDER_LAST_SENT_KEY, "") == target.isoformat():
            return False

        # 在庫は全ショップ共有なので、有効な全ショップの設定に従って送る(check_reorder_thresholdと同じ)
        shops = await ShopService(self._session).list_shops(active_only=True)
        shop_ids: list[int | None] = [s.id for s in shops] or [None]
        if not await has_destination(self._session, REMINDER_CATEGORY, shop_ids):
            return False

        await notify(self._session, REMINDER_CATEGORY, await self._build_reminder_message(target), shop_ids=shop_ids)
        await setting_service.set(REMINDER_LAST_SENT_KEY, target.isoformat())
        return True

    async def _build_reminder_message(self, target: date) -> str:
        parts = await self._list_parts()
        assemblies = await self._list_assemblies()
        negative = [f"{_item_label(i)}: 在庫 {i.stock}" for i in [*parts, *assemblies] if i.stock < 0]
        missing_cost = [_item_label(p) for p in parts if p.unit_cost is None]

        sections = [
            f"{target.month}/{target.day}までに在庫を実物に合わせてください\n"
            f"{target.month}/{target.day}の終わりの在庫を、月末在庫として自動で保存します。"
        ]
        if negative:
            sections.append(_format_section("在庫がマイナスの部品・中間品", negative))
        if missing_cost:
            sections.append(_format_section("単価が未入力の部品(金額は0円になります)", missing_cost))
        return "\n\n".join(sections)

    async def list_snapshots(self) -> list[InventorySnapshotRead]:
        item = InventorySnapshotItem
        is_part = item.item_type == InventorySnapshotItemType.PART.value

        def count_if(condition):
            return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)

        result = await self._session.execute(
            select(
                InventorySnapshot.id,
                InventorySnapshot.snapshot_date,
                InventorySnapshot.taken_at,
                count_if(is_part).label("part_count"),
                count_if(item.item_type == InventorySnapshotItemType.ASSEMBLY.value).label("assembly_count"),
                func.coalesce(func.sum(item.stock * func.coalesce(item.unit_cost, 0)), 0).label("total_amount"),
                count_if(item.stock < 0).label("negative_stock_count"),
                count_if(is_part & item.unit_cost.is_(None)).label("missing_cost_count"),
            )
            .outerjoin(item, item.snapshot_id == InventorySnapshot.id)
            .group_by(InventorySnapshot.id)
            .order_by(InventorySnapshot.snapshot_date.desc())
        )
        return [InventorySnapshotRead.model_validate(dict(row)) for row in result.mappings()]

    async def get_snapshot(self, snapshot_id: int) -> InventorySnapshotDetail:
        snapshot = await self._session.get(
            InventorySnapshot, snapshot_id, options=[selectinload(InventorySnapshot.items)]
        )
        if snapshot is None:
            raise InventorySnapshotNotFoundError(f"inventory snapshot {snapshot_id} not found")
        return InventorySnapshotDetail.model_validate(snapshot)

    async def export_csv(self, snapshot_id: int) -> tuple[date, str]:
        snapshot = await self.get_snapshot(snapshot_id)

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(CSV_COLUMNS)
        for i in snapshot.items:
            writer.writerow(
                [
                    _ITEM_TYPE_LABEL[i.item_type],
                    i.item_id,
                    i.name,
                    i.sku or "",
                    i.group or "",
                    ";".join(i.colors) if i.colors else "",
                    i.stock,
                    i.reserved,
                    i.unit_cost if i.unit_cost is not None else "",
                    i.amount if i.amount is not None else "",
                ]
            )
        return snapshot.snapshot_date, output.getvalue()

    async def _get_months(self) -> set[int]:
        return parse_months(await AppSettingService(self._session).get_value(MONTHS_KEY, DEFAULT_MONTHS))

    async def _list_parts(self) -> list[Part]:
        return list((await self._session.execute(select(Part).order_by(Part.name, Part.id))).scalars())

    async def _list_assemblies(self) -> list[Assembly]:
        return list((await self._session.execute(select(Assembly).order_by(Assembly.name, Assembly.id))).scalars())
