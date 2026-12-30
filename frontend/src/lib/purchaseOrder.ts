import type { PurchaseType } from "../types/purchase_order";

function localDateString(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function todayDateString(): string {
  return localDateString(new Date());
}

export function daysElapsed(orderedAt: string): number {
  // APIの日時はUTCのため、先頭10文字を切り出すと日本時間の朝9時前の発注が前日扱いになる
  const orderedDateString = localDateString(new Date(orderedAt));
  const diffMs = new Date(todayDateString()).getTime() - new Date(orderedDateString).getTime();
  return Math.max(0, Math.round(diffMs / (1000 * 60 * 60 * 24)));
}

// expected_delivery_date・ordered_atはどちらも「日付のみ」の文字列比較で判定する。
// Dateオブジェクトの日付のみ文字列("YYYY-MM-DD")はUTC 0時としてパースされるため、
// ブラウザのローカルタイムゾーンがUTCより遅れている場合、ローカルの「今日」の午前0時が
// UTC 0時より後になり、"今日が納期"のケースを誤って「納期超過」と判定してしまう
// (実機で確認済みの不具合)。日付文字列同士の比較ならこの食い違いが起きない。
export function isOverdue(expectedDeliveryDate: string | null): boolean {
  if (!expectedDeliveryDate) return false;
  return expectedDeliveryDate.slice(0, 10) < todayDateString();
}

export const PURCHASE_TYPE_LABEL: Record<PurchaseType, string> = {
  stock: "仕入",
  prototype: "試作",
};

export const PURCHASE_TYPE_HINT =
  "発注したときに自動で決まります。BOMに入っている部品(中間品の材料を含む)は「仕入」、それ以外は「試作」です。後から変更できます";
